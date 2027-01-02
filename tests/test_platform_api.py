"""Exercise local API persistence and shared model transport without paid calls."""

import asyncio
import json
import sqlite3
from contextlib import closing
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from public.config.model_config import ProviderConfig, WorkspaceConfig
from public.config.providers import apply_provider_definitions
from public.llm.client import request_provider
from public.llm.capabilities import describe_model
from public.api import app as module, configuration, models
from public.storage.config import load_config, save_config


class PlatformTests(unittest.TestCase):
    def test_capability_metadata(self) -> None:
        """Preserve explicit flags and never infer capabilities from model names."""
        unknown = describe_model({"id": "vision-reasoning-web-model"})
        self.assertTrue(all(value is None for value in unknown["capabilities"].values()))
        self.assertEqual(unknown["capability_source"], "unknown")
        explicit = describe_model({"id": "model", "capabilities": {"vision": True, "web_search": False, "thinking": True}, "supported_parameters": ["tools"]})
        self.assertTrue(explicit["capabilities"]["vision"])
        self.assertTrue(explicit["capabilities"]["tools"])
        self.assertTrue(explicit["capabilities"]["reasoning"])
        self.assertFalse(explicit["capabilities"]["web"])
        embedding = describe_model({"name": "models/embed", "supportedGenerationMethods": ["embedContent"]})
        self.assertEqual(embedding["id"], "embed")
        self.assertTrue(embedding["capabilities"]["embedding"])

    def test_sync_before_provider_activation(self) -> None:
        """Sync can discover models during setup without adding them to the selected list."""
        settings = WorkspaceConfig.model_validate({"providers": [
            {"id": "test", "name": "Test", "host": "https://example.org", "enabled": False},
        ]})
        with (
            patch.object(models, "load_config", return_value=settings),
            patch.object(models, "get_secret", return_value="sample-key"),
            patch.object(models, "request_provider", return_value={"data": [{"id": "org/model"}]}) as request,
        ):
            response = TestClient(module.app).post("/api/models/test/sync")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["models"], ["org/model"])
        self.assertIsNone(request.call_args.kwargs["model_name"])
        self.assertEqual(settings.providers[0].models, [])

    def test_builtin_provider_storage(self) -> None:
        """Keep only user settings for built-ins, including custom endpoint overrides."""
        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "settings.db"
            config = WorkspaceConfig.model_validate({"providers": [
                {"id": "deepseek", "name": "Old name", "host": "https://example.org/v1",
                 "url": "https://example.org/keys", "enabled": True, "models": [{"id": "model"}]},
                {"id": "custom-test", "name": "Local", "host": "http://localhost:8080"},
            ]})
            apply_provider_definitions(config)
            save_config(config, database=database)
            with closing(sqlite3.connect(database)) as connection:
                data = json.loads(connection.execute("SELECT value FROM config").fetchone()[0])
            self.assertEqual(set(data["providers"][0]), {"id", "host", "enabled", "models"})
            with (
                patch.object(configuration, "load_config", side_effect=lambda: load_config(database=database)),
                patch.object(configuration, "get_secret", return_value=""),
            ):
                setup = TestClient(module.app).get("/api/setup").json()
            definition = next(item for item in setup["builtins"] if item["id"] == "deepseek")
            saved, custom = setup["providers"]
            self.assertEqual(saved["name"], definition["name"])
            self.assertEqual(saved["url"], definition["url"])
            self.assertEqual(saved["host"], "https://example.org/v1")
            self.assertEqual(saved["models"][0]["id"], "model")
            self.assertEqual(custom["name"], "Local")
            config.providers[0].host = definition["host"]
            save_config(config, database=database)
            with closing(sqlite3.connect(database)) as connection:
                data = json.loads(connection.execute("SELECT value FROM config").fetchone()[0])
            self.assertNotIn("host", data["providers"][0])
            self.assertEqual(load_config(database=database).providers[0].host, definition["host"])

    def test_configuration_lifecycle(self) -> None:
        """Verify setup persistence, defaults, credential isolation and API errors."""
        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "config.db"
            vault = {}
            with (
                patch.object(configuration, "load_config", side_effect=lambda: load_config(database=database)),
                patch.object(models, "load_config", side_effect=lambda: load_config(database=database)),
                patch.object(configuration, "save_config", side_effect=lambda config: save_config(config, database=database)),
                patch("public.config.secrets.keyring.get_password", side_effect=lambda service, name: vault.get(name)),
                patch("public.config.secrets.keyring.set_password", side_effect=lambda service, name, value: vault.update({name: value})),
            ):
                client = TestClient(module.app)
                self.assertEqual(client.get("/").status_code, 200)
                self.assertFalse(client.get("/api/setup").json()["initialized"])
                config = {"initialized": True, "defaultModel": "test/model", "providers": [{"id": "test", "name": "Test", "host": "https://example.com/v1", "enabled": True, "models": [{"id": "model"}]}]}
                self.assertEqual(client.put("/api/model-configs", json=config).status_code, 200)
                secret = {"host": "https://example.com/v1", "secret": "test-secret"}
                url = "/api/model-configs/test/secret"
                with patch.object(models, "request_provider", return_value={"data": [{"id": "model"}]}) as verify:
                    self.assertEqual(client.put(url, json=secret).status_code, 200)
                    self.assertEqual(verify.call_args.args[1], "test-secret")
                candidate = {**secret, "secret": "new-key", "include_models": True}
                denied = httpx.Response(401, request=httpx.Request("GET", "https://example.com/v1/models"))
                for failure in (httpx.HTTPStatusError("new-key", request=denied.request, response=denied),
                                httpx.ReadTimeout("new-key"), {"data": []}, {"data": [{"id": "new-key"}]}):
                    with patch.object(models, "request_provider", side_effect=[failure]):
                        rejected = client.put(url, json=candidate)
                        self.assertGreaterEqual(rejected.status_code, 400)
                        self.assertNotIn("new-key", rejected.text)
                        self.assertEqual(list(vault.values()), ["test-secret"])
                with patch.object(models, "request_provider", return_value={"data": [{"id": "model"}]}):
                    confirmed = client.put(url, json=candidate)
                    self.assertEqual(confirmed.json()["catalog"]["models"], ["model"])
                    self.assertEqual(list(vault.values()), ["new-key"])
                    self.assertNotIn("new-key", confirmed.text)
                result = client.get("/api/setup")
                self.assertTrue(result.json()["initialized"])
                self.assertTrue(result.json()["providers"][0]["hasKey"])
                self.assertNotIn("test-secret", result.text)
                self.assertNotIn(b"test-secret", database.read_bytes())
                self.assertTrue(load_config(database=database).initialized)
                config["providers"][0]["host"] = "https://new.example.org/v1"
                self.assertFalse(client.put("/api/model-configs", json=config).json()["hasKey"]["test"])
                self.assertFalse(client.get("/api/setup").json()["providers"][0]["hasKey"])
                self.assertEqual(client.put("/api/model-configs/test/secret", json=secret).status_code, 409)
                with patch.object(models, "request_provider", return_value={"data": [{"id": "models/example"}]}) as request:
                    result = client.post("/api/models/test/sync").json()
                    self.assertEqual(result["models"], ["models/example"])
                    self.assertEqual(result["details"][0]["id"], "models/example")
                    self.assertEqual(request.call_args.args[1], "")
                    config["providers"][0]["host"] = secret["host"]
                    self.assertTrue(client.put("/api/model-configs", json=config).json()["hasKey"]["test"])
                    client.post("/api/models/test/sync")
                    self.assertEqual(request.call_args.args[1], "new-key")
                config["defaultModel"] = "test/missing"
                self.assertEqual(client.put("/api/model-configs", json=config).status_code, 422)
                self.assertEqual(client.put("/api/model-configs", json=config, headers={"Origin": "https://other.example"}).status_code, 403)
                self.assertEqual(client.get("/api/setup", headers={"Host": "evil.example"}).status_code, 400)
                with patch.object(models, "request_provider", return_value={"data": [{"id": "model"}]}):
                    self.assertEqual(client.post("/api/models/test/sync").json()["models"], ["model"])
                with patch.object(models, "request_provider", side_effect=ValueError("test-secret")):
                    response = client.post("/api/models/test/check", json={"model_name": "model"})
                    self.assertEqual(response.status_code, 502)
                    self.assertNotIn("test-secret", response.text)

    def test_key_replacement_commit_and_rollback(self) -> None:
        """Keep the active key and models until a verified selection is committed."""
        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "config.db"
            vault = {}
            with (
                patch.object(configuration, "load_config", side_effect=lambda: load_config(database=database)),
                patch.object(configuration, "save_config", side_effect=lambda config: save_config(config, database=database)) as persist,
                patch("public.config.secrets.keyring.get_password", side_effect=lambda service, name: vault.get(name)),
                patch("public.config.secrets.keyring.set_password", side_effect=lambda service, name, value: vault.update({name: value})),
                patch.object(models, "request_provider", return_value={"data": [{"id": "model"}]}) as request,
                TestClient(module.app) as client,
            ):
                host = "https://example.org/v1"
                config = {"initialized": True, "defaultModel": "test/model", "providers": [
                    {"id": "test", "name": "Test", "host": host, "enabled": True, "models": [{"id": "model"}]},
                ]}
                self.assertEqual(client.put("/api/model-configs", json=config).status_code, 200)
                url = "/api/model-configs/test/secret"
                self.assertEqual(client.put(url, json={"host": host, "secret": "old-key"}).status_code, 200)
                candidate = {"host": host, "secret": "new-key", "replacement": True}
                token = client.put(url, json=candidate).json()["replacement"]
                headers = {"X-Model-Replacement": token}
                self.assertEqual(list(vault.values()), ["old-key"])
                self.assertEqual(client.put("/api/model-configs", json=config, headers=headers).status_code, 422)
                self.assertEqual(client.delete("/api/model-configs/replacement", headers=headers).status_code, 204)
                self.assertEqual(client.put("/api/model-configs", json=config, headers=headers).status_code, 409)
                token = client.put(url, json=candidate).json()["replacement"]
                headers = {"X-Model-Replacement": token}
                check = {"model_name": "model", "replacement": token}
                self.assertEqual(client.post("/api/models/test/check", json=check).status_code, 200)
                self.assertEqual(request.call_args.args[1], "new-key")
                self.assertEqual(list(vault.values()), ["old-key"])
                save = persist.side_effect
                persist.side_effect = OSError("Write failed")
                self.assertEqual(client.put("/api/model-configs", json=config, headers=headers).status_code, 503)
                self.assertEqual(list(vault.values()), ["old-key"])
                persist.side_effect = save
                self.assertEqual(client.put("/api/model-configs", json=config, headers=headers).status_code, 200)
                self.assertEqual(list(vault.values()), ["new-key"])
                self.assertEqual(client.put("/api/model-configs", json=config, headers=headers).status_code, 409)
                self.assertNotIn(b"new-key", database.read_bytes())
                config["defaultModel"] = ""
                config["providers"][0]["enabled"] = False
                self.assertEqual(client.put("/api/model-configs", json=config).status_code, 200)
                self.assertTrue(client.get("/api/setup").json()["initialized"])

    def test_provider_protocols(self) -> None:
        """Verify endpoint paths, credentials and chat payloads for each protocol."""
        original = httpx.AsyncClient
        for protocol, path, header in [("openai", "/chat/completions", "authorization"), ("anthropic", "/v1/messages", "x-api-key"), ("gemini", "/v1beta/models/model:generateContent", "x-goog-api-key")]:
            def handle(request: httpx.Request) -> httpx.Response:
                """Return a minimal valid provider response for transport verification."""
                self.assertEqual(request.url.path, path)
                self.assertIn("test-key", request.headers[header])
                self.assertEqual(request.method, "POST")
                return httpx.Response(200, json={"choices": [{"message": {"content": "OK"}}]})

            def client_factory(**kwargs) -> httpx.AsyncClient:
                """Inject an in-memory transport instead of contacting providers."""
                kwargs["transport"] = httpx.MockTransport(handle)
                return original(**kwargs)

            with patch("public.llm.client.httpx.AsyncClient", side_effect=client_factory):
                result = asyncio.run(request_provider(ProviderConfig(id="test", name="Test", host="https://example.com", protocol=protocol), "test-key", model_name="model"))
                self.assertIn("choices", result)


if __name__ == "__main__":
    unittest.main()
