"""Verify image requests for each protocol without external calls."""

import base64
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

from public.config.model_config import ProviderConfig, WorkspaceConfig
from public.llm import describe_image, generate_image
from public.llm.client import parse_response

PNG = b"\x89PNG\r\n\x1a\nfake-image"
ENCODED = base64.b64encode(PNG).decode("ascii")
PROMPT = "What is this?"
REPLIES = {
    "openai": {"choices": [{"message": {"content": "OK"}}]},
    "anthropic": {"content": [{"type": "text", "text": "OK"}]},
    "gemini": {"candidates": [{"content": {"parts": [{"text": "OK"}]}}]},
}
CONTENT = {
    "openai": [
        {"type": "text", "text": PROMPT},
        {"type": "image_url", "image_url": {"url": "data:image/png;base64," + ENCODED}},
    ],
    "anthropic": [
        {"type": "text", "text": PROMPT},
        {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": ENCODED}},
    ],
    "gemini": [
        {"text": PROMPT},
        {"inline_data": {"mime_type": "image/png", "data": ENCODED}},
    ],
}
REQUESTS = {
    "openai": ("/chat/completions", "authorization"),
    "anthropic": ("/v1/messages", "x-api-key"),
    "gemini": ("/v1beta/models/org/model:generateContent", "x-goog-api-key"),
}


def settings(
    protocol: str,
) -> WorkspaceConfig:
    """Build a configuration with one enabled custom provider.

    Args:
        protocol (str): Provider protocol.

    Returns:
        WorkspaceConfig: Configuration for the protocol.
    """
    return WorkspaceConfig.model_validate({"providers": [
        {"id": "custom-" + protocol, "name": protocol.title(), "protocol": protocol,
         "host": "https://example.org", "enabled": True,
         "models": [{"id": "org/model", "capabilities": {"vision": True}}, {"id": "flux", "kind": "image"}]},
    ]})


class ImageTaskTests(unittest.TestCase):
    def test_describe_image_encodes_for_each_protocol(self) -> None:
        """Attach the image in the format each protocol expects and return the text."""
        with tempfile.TemporaryDirectory() as folder:
            image = Path(folder) / "sample.png"
            image.write_bytes(PNG)
            for protocol in REPLIES:
                def reply(request: httpx.Request, protocol: str = protocol) -> httpx.Response:
                    """Check the request shape and answer with a minimal valid reply."""
                    path, header = REQUESTS[protocol]
                    body = json.loads(request.content)
                    self.assertEqual(request.url.path, path)
                    self.assertIn("sample-key", request.headers[header])
                    self.assertEqual(request.method, "POST")
                    if protocol == "gemini":
                        self.assertEqual(body["contents"][0]["parts"], CONTENT[protocol])
                    else:
                        self.assertEqual(body["messages"][0]["content"], CONTENT[protocol])
                    return httpx.Response(200, json=REPLIES[protocol])

                with (
                    patch("public.llm.resolver.load_config", return_value=settings(protocol)),
                    patch("public.llm.image_to_text.get_secret", return_value="sample-key"),
                    patch("public.llm.client.httpx.HTTPTransport", return_value=httpx.MockTransport(reply)),
                ):
                    self.assertEqual(describe_image("custom-" + protocol, "org/model", image, PROMPT), "OK")

    def test_describe_image_rejects_unsupported_files(self) -> None:
        """Refuse missing files and non-image formats before contacting a provider."""
        with tempfile.TemporaryDirectory() as folder:
            notes = Path(folder) / "notes.txt"
            notes.write_text("notes", encoding="utf-8")
            with self.assertRaises(FileNotFoundError):
                describe_image("custom-openai", "org/model", Path(folder) / "missing.png", PROMPT)
            with self.assertRaisesRegex(ValueError, "JPEG, PNG, GIF, or WebP"):
                describe_image("custom-openai", "org/model", notes, PROMPT)

    def test_generate_image_uses_images_endpoint(self) -> None:
        """Send only the model and prompt to the OpenAI Images API."""
        def reply(request: httpx.Request) -> httpx.Response:
            """Return one image URL."""
            self.assertEqual(request.url.path, "/images/generations")
            self.assertEqual(request.headers["authorization"], "Bearer sample-key")
            self.assertEqual(json.loads(request.content), {"model": "flux", "prompt": "a lattice"})
            return httpx.Response(200, json={"created": 1, "data": [{"url": "https://example.org/lattice.png"}]})

        with (
            patch("public.llm.resolver.load_config", return_value=settings("openai")),
            patch("public.llm.text_to_image.get_secret", return_value="sample-key"),
            patch("public.llm.client.httpx.HTTPTransport", return_value=httpx.MockTransport(reply)),
        ):
            result = generate_image("custom-openai", "flux", "a lattice")
        self.assertEqual(result["data"][0]["url"], "https://example.org/lattice.png")

    def test_generate_image_rejects_other_protocols_and_empty_replies(self) -> None:
        """Refuse protocols without image generation and providers that return no image."""
        for protocol in ("anthropic", "gemini"):
            with (
                patch("public.llm.resolver.load_config", return_value=settings(protocol)),
                patch("public.llm.text_to_image.get_secret", return_value="sample-key"),
                self.assertRaisesRegex(ValueError, "OpenAI-compatible"),
            ):
                generate_image("custom-" + protocol, "flux", "a lattice")
        request = httpx.Request("POST", "https://example.org/images/generations")
        with self.assertRaisesRegex(ValueError, "no image"):
            parse_response(httpx.Response(200, json={"created": 1, "data": []}, request=request),
                           ProviderConfig(id="custom-openai", name="Openai", host="https://example.org"), "flux", "image")


if __name__ == "__main__":
    unittest.main()
