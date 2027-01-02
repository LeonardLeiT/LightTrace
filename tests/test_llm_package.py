"""Verify lazy model package imports and provider resolution without external calls."""

import re
import subprocess
import sys
import unittest
from pathlib import Path

import public.llm
from public.llm import ModelType, generate_text
from public.llm.resolver import configured_provider
from public.config.model_config import WorkspaceConfig

ROOT = Path(__file__).resolve().parents[1]
SDK_IMPORT = re.compile(r"^\s*(?:from|import)\s+(?:langchain|openai)\b", re.MULTILINE)


class ModelPackageTests(unittest.TestCase):
    def test_public_never_imports_model_sdks(self) -> None:
        """Keep every platform module free of OpenAI SDK and LangChain imports."""
        for path in sorted((ROOT / "public").rglob("*.py")):
            self.assertIsNone(SDK_IMPORT.search(path.read_text(encoding="utf-8")), str(path))

    def test_api_and_transport_do_not_load_sdks(self) -> None:
        """Import the web API and the transport without loading the SDKs."""
        script = (
            "import sys, public.api.app, public.llm.client, public.llm.capabilities; "
            "sdk = ('langchain_core', 'langchain_openai', 'openai'); "
            "print(sorted(name for name in sys.modules if name.split('.')[0] in sdk))"
        )
        result = subprocess.run([sys.executable, "-c", script], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "[]")

    def test_exports_resolve_and_unknown_names_fail(self) -> None:
        """Resolve every exported name lazily and reject unknown attributes."""
        self.assertEqual(ModelType.TEXT_TO_TEXT, "text-to-text")
        self.assertTrue(callable(generate_text))
        for name in public.llm.__all__:
            self.assertTrue(hasattr(public.llm, name), name)
        with self.assertRaises(AttributeError):
            public.llm.missing

    def test_resolver_returns_enabled_providers_only(self) -> None:
        """Read providers from a supplied snapshot without touching storage."""
        config = WorkspaceConfig.model_validate({"providers": [
            {"id": "on", "name": "On", "host": "https://example.org", "enabled": True},
            {"id": "off", "name": "Off", "host": "https://example.org"},
        ]})
        self.assertEqual(configured_provider("on", config=config).id, "on")
        for provider in ("off", "missing"):
            with self.assertRaisesRegex(ValueError, "Enable provider"):
                configured_provider(provider, config=config)


if __name__ == "__main__":
    unittest.main()
