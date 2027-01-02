"""Verify the agent uses the same persisted settings as the web UI."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

from public.llm import (
    ModelType, ask_default_model, available_models, describe_image, discover_models,
    generate_image, generate_text, resolve_model,
)
from public.config.model_config import WorkspaceConfig
from public.storage.config import load_config, save_config


class AgentWorkspaceTests(unittest.IsolatedAsyncioTestCase):
    async def test_saved_model_and_key_reach_provider(self) -> None:
        """Verify routing, token usage and updated defaults without external calls."""
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / 'lighttrace.db'
            with patch('public.llm.resolver.load_config', side_effect=lambda: load_config(database=db)), patch('public.llm.default_chat.get_secret', return_value='sample-key') as vault:
                with self.assertRaisesRegex(ValueError, 'default assistant'):
                    await ask_default_model('hello')
                for protocol in ('openai', 'anthropic', 'gemini'):
                    provider = 'custom-' + protocol
                    config = WorkspaceConfig.model_validate({
                        'initialized': True, 'defaultModel': provider + '/org/model',
                        'providers': [{'id': provider, 'name': provider, 'protocol': protocol,
                                       'host': 'https://example.org', 'enabled': True,
                                       'models': [{'id': 'org/model'}]}],
                    })
                    save_config(config, database=db)

                    def reply(request: httpx.Request) -> httpx.Response:
                        self.assertEqual(request.url.host, 'example.org')
                        self.assertIn(b'hello', request.content)
                        self.assertIn(b'org/model', request.content + request.url.path.encode())
                        self.assertTrue(any('sample-key' in value for value in request.headers.values()))
                        payload = {'openai': {'choices': [{'message': {'content': 'OK'}}]},
                                   'anthropic': {'content': [{'type': 'text', 'text': 'OK'}]},
                                   'gemini': {'candidates': [{'content': {'parts': [{'text': 'OK'}]}}]}}
                        return httpx.Response(200, json=payload[protocol])

                    with patch('public.llm.client.httpx.AsyncHTTPTransport', return_value=httpx.MockTransport(reply)):
                        self.assertEqual(await ask_default_model('hello'), 'OK')
                    vault.assert_called_with(config.providers[0])
                    with (
                        patch('public.llm.text_to_text.get_secret', return_value='sample-key'),
                        patch('public.llm.model_registry.get_secret', return_value='sample-key'),
                        patch('public.llm.client.httpx.HTTPTransport', return_value=httpx.MockTransport(reply)),
                    ):
                        self.assertEqual(generate_text(provider, 'org/model', 'hello'), 'OK')
                        listing = {'data': [{'id': 'org/model', 'capabilities': {'vision': True}},
                                            {'id': 'embed', 'capabilities': {'embedding': True}}]}
                        transport = httpx.MockTransport(lambda request: httpx.Response(200, json=listing))
                        with patch('public.llm.client.httpx.HTTPTransport', return_value=transport):
                            discovered = discover_models(provider)
                        local = available_models(provider)
                        self.assertEqual([item.model_id for item in local], ["org/model"])
                        self.assertEqual(local[0].types, (ModelType.TEXT_TO_TEXT,))
                        self.assertEqual(discovered[0].types, (ModelType.EMBEDDING,))
                        self.assertEqual(discovered[1].types, (ModelType.TEXT_TO_TEXT, ModelType.MULTIMODAL, ModelType.IMAGE_TO_TEXT))

    def test_available_models_are_local_and_typed(self) -> None:
        """Advertise only configured models and never fetch credentials or a catalog."""
        config = WorkspaceConfig.model_validate({
            "initialized": True, "defaultModel": "test/org/chat", "embeddingModel": "test/org/vec",
            "providers": [
                {"id": "test", "name": "Test", "host": "https://example.org", "enabled": True, "models": [
                    {"id": "org/chat", "capabilities": {"vision": False}},
                    {"id": "org/vision", "capabilities": {"vision": True}},
                    {"id": "org/vec", "kind": "embedding"},
                    {"id": "org/image", "kind": "image"},
                ]},
                {"id": "off", "name": "Off", "host": "https://example.org", "models": [{"id": "chat"}]},
            ],
        })
        with (
            patch("public.llm.resolver.load_config", return_value=config),
            patch("public.llm.model_registry.get_secret") as secret,
            patch("public.llm.model_registry.request_provider_sync") as request,
        ):
            models = {item.model_id: item.types for item in available_models("test")}
            self.assertEqual(models, {
                "org/chat": (ModelType.TEXT_TO_TEXT,),
                "org/vision": (ModelType.TEXT_TO_TEXT, ModelType.MULTIMODAL, ModelType.IMAGE_TO_TEXT),
                "org/vec": (ModelType.EMBEDDING,),
                "org/image": (ModelType.TEXT_TO_IMAGE,),
            })
            self.assertEqual(resolve_model()[1].id, "org/chat")
            self.assertEqual(resolve_model(kind="embedding")[1].id, "org/vec")
            self.assertEqual(resolve_model("test/org/image", kind="image")[1].id, "org/image")
            with self.assertRaisesRegex(ValueError, "Enable provider"):
                available_models("off")
            secret.assert_not_called()
            request.assert_not_called()

    def test_agent_calls_reject_wrong_models_before_transport(self) -> None:
        """Refuse unselected models, wrong types and unsupported images before sending."""
        config = WorkspaceConfig.model_validate({"providers": [
            {"id": "test", "name": "Test", "host": "https://example.org", "enabled": True, "models": [
                {"id": "org/text", "capabilities": {"vision": False}},
                {"id": "org/image", "kind": "image"}, {"id": "org/vec", "kind": "embedding"},
            ]},
        ]})
        with (
            tempfile.TemporaryDirectory() as folder,
            patch("public.llm.resolver.load_config", return_value=config),
            patch("public.llm.client.httpx.HTTPTransport") as transport,
        ):
            for model in ("org/missing", "org/image", "org/vec"):
                with self.assertRaisesRegex(ValueError, "Unknown chat model"):
                    generate_text("test", model, "hello")
            with self.assertRaisesRegex(ValueError, "Unknown image model"):
                generate_image("test", "org/text", "lattice")
            image = Path(folder) / "image.png"
            image.write_bytes(b"\x89PNG\r\n\x1a\n")
            with self.assertRaisesRegex(ValueError, "cannot view images"):
                describe_image("test", "org/text", image, "look")
            transport.assert_not_called()
