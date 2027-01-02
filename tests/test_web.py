"""Verify web search dispatch, page reading and the web tools without network access."""

import os
import unittest
from unittest.mock import patch

import httpx

from public.contracts.tools import ToolCall, ToolContext
from public.tools import platform_tools
from public.tools.web import run_fetch, run_search, FetchArgs, SearchArgs
from public.web import search as web_search
from public.web.fetch import FetchError, fetch

PUBLIC = ["93.184.216.34"]
ARTICLE = b"""<html><head><title>Quartz - Wikipedia</title></head><body><nav>Menu Home Search</nav>
<article><h1>Quartz</h1><p>Quartz is a mineral composed of silicon and oxygen atoms.</p>
<p>It is the second most abundant mineral in Earth's continental crust.</p></article>
<footer>Privacy policy Contact</footer></body></html>"""


def public_resolver(host):
    """Resolve names to a public address and IP literals to themselves.

    Args:
        host (str): Host name or IP address literal.

    Returns:
        list[str]: The address to use.
    """
    return [host] if host.replace(".", "").isdigit() else PUBLIC


def failing_resolver(host):
    """Simulate a name that does not resolve.

    Args:
        host (str): Unused host name.

    Raises:
        OSError: Always.
    """
    raise OSError("name resolution failed")


def page(url: str, body: bytes = ARTICLE, status: int = 200, content_type: str = "text/html; charset=utf-8") -> httpx.Response:
    """Build a page response.

    Args:
        url (str): Request URL, needed by httpx for error reporting.
        body (bytes): Response body.
        status (int): HTTP status.
        content_type (str): Content type header.

    Returns:
        httpx.Response: The response.
    """
    return httpx.Response(status, content=body, headers={"content-type": content_type}, request=httpx.Request("GET", url))


class Engine:
    """A fake search engine."""

    def __init__(self, name, outcome):
        """Store the name and what the engine returns or raises.

        Args:
            name (str): Engine name.
            outcome: List of hits or an exception to raise.
        """
        self.name = name
        self.outcome = outcome
        self.calls = 0

    def search(self, query, max_results):
        """Return the configured outcome.

        Args:
            query (str): Unused.
            max_results (int): Unused.

        Returns:
            list: The configured hits.
        """
        self.calls += 1
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


class SearchTests(unittest.TestCase):
    def test_falls_back_to_the_next_engine(self) -> None:
        """Retry a failing engine, then move on until one returns results."""
        broken = Engine("broken", httpx.ConnectError("down"))
        empty = Engine("empty", [])
        good = Engine("good", [web_search.SearchHit("Quartz", "https://e.org/quartz", "A mineral")])
        hits = web_search.search("quartz", candidates=[broken, empty, good])
        self.assertEqual([(hit.title, hit.url) for hit in hits], [("Quartz", "https://e.org/quartz")])
        self.assertEqual((broken.calls, empty.calls, good.calls), (web_search.RETRIES, 1, 1))
        with self.assertRaisesRegex(web_search.SearchError, "No search engine could answer"):
            web_search.search("quartz", candidates=[broken, empty])
        with patch.dict(os.environ, {web_search.SERPAPI_KEY_VARIABLE: "key-123"}):
            self.assertEqual([engine.name for engine in web_search.engines()], ["duckduckgo", "google"])
        self.assertEqual([engine.name for engine in web_search.engines()], ["duckduckgo"])

    def test_backends(self) -> None:
        """Read results from the DuckDuckGo library and from SerpAPI's REST endpoint."""

        class FakeDDGS:
            """Stand-in for the DuckDuckGo client."""

            def __enter__(self):
                """Return the client."""
                return self

            def __exit__(self, *args):
                """Accept any exception."""
                return False

            def text(self, query, max_results):
                """Return one result and one unusable row.

                Args:
                    query (str): Unused.
                    max_results (int): Unused.
                """
                return [{"title": "Quartz", "href": "https://e.org/quartz", "body": "A mineral"}, {"title": "No link"}]

        with patch("ddgs.DDGS", FakeDDGS):
            hits = web_search.DuckDuckGo().search("quartz", 5)
        self.assertEqual([(hit.title, hit.url, hit.snippet) for hit in hits], [("Quartz", "https://e.org/quartz", "A mineral")])
        seen = {}

        def respond(url, params=None, **kwargs):
            """Answer the SerpAPI request and record its parameters.

            Args:
                url (str): Unused endpoint.
                params (dict | None): Query parameters.
            """
            seen.update(params)
            return httpx.Response(200, json={"organic_results": [
                {"title": "Quartz", "link": "https://g.org/quartz", "snippet": "SiO2"}, {"title": "No link"}]},
                request=httpx.Request("GET", url))

        with patch.object(web_search.httpx, "get", side_effect=respond):
            hits = web_search.Google("key-123").search("quartz", 3)
        self.assertEqual([(hit.url, hit.snippet) for hit in hits], [("https://g.org/quartz", "SiO2")])
        self.assertEqual((seen["q"], seen["num"], seen["api_key"], seen["engine"]), ("quartz", 3, "key-123", "google"))


class FetchTests(unittest.TestCase):
    def read(self, handler, **kwargs):
        """Fetch a page through a mock transport and a public resolver.

        Args:
            handler: Response builder.
            **kwargs: Extra arguments for fetch().

        Returns:
            PageText: The extracted page.
        """
        return fetch("https://example.org/quartz", transport=httpx.MockTransport(handler), resolver=public_resolver, **kwargs)

    def test_extracts_the_main_text(self) -> None:
        """Keep the article and title, drop navigation and footer."""
        result = self.read(lambda request: page(str(request.url)))
        self.assertEqual(result.title, "Quartz")
        self.assertIn("silicon and oxygen", result.text)
        self.assertNotIn("Privacy policy", result.text)
        self.assertFalse(result.truncated)
        cut = self.read(lambda request: page(str(request.url)), max_chars=60)
        self.assertEqual((len(cut.text), cut.truncated), (60, True))

    def test_follows_redirects_after_checking_them(self) -> None:
        """Follow a redirect to a public host and refuse one to a private host."""
        def moved(request):
            """Redirect once, then serve the article."""
            if request.url.path == "/quartz":
                return httpx.Response(302, headers={"location": "https://example.org/wiki/Quartz"}, request=request)
            return page(str(request.url))

        self.assertEqual(self.read(moved).url, "https://example.org/wiki/Quartz")

        def inside(request):
            """Redirect to a private address."""
            return httpx.Response(302, headers={"location": "http://127.0.0.1/admin"}, request=request)

        with self.assertRaisesRegex(FetchError, "local network"):
            self.read(inside)

    def test_refuses_unsafe_and_unusable_pages(self) -> None:
        """Reject local addresses, other schemes, binary content, errors and huge pages."""
        cases = {
            "https://127.0.0.1/": "local network",
            "file:///etc/passwd": "http and https",
            "https://user:pw@example.org/": "credentials",
            "ftp://example.org/": "http and https",
        }
        for url, message in cases.items():
            with self.assertRaisesRegex(FetchError, message):
                fetch(url, transport=httpx.MockTransport(lambda r: page(str(r.url))), resolver=lambda host: ["127.0.0.1"])
        with self.assertRaisesRegex(FetchError, "Unknown host"):
            fetch("https://example.org/", transport=httpx.MockTransport(lambda r: page(str(r.url))), resolver=failing_resolver)
        with self.assertRaisesRegex(FetchError, "content type"):
            self.read(lambda request: page(str(request.url), content_type="application/pdf"))
        with self.assertRaisesRegex(FetchError, "HTTP 404"):
            self.read(lambda request: page(str(request.url), status=404))
        with self.assertRaisesRegex(FetchError, "larger than"):
            self.read(lambda request: page(str(request.url), body=b"<html><body>" + b"x" * (2 * 1024 * 1024 + 10)))
        with self.assertRaisesRegex(FetchError, "no readable text"):
            self.read(lambda request: page(str(request.url), body=b"<html><body></body></html>"))

    def test_skips_script_challenges(self) -> None:
        """Treat a page that only holds a script challenge as unreadable."""
        challenge = b"<html><head><title>Site</title></head><body><script>var CFG = window.__CHALLENGE_CONFIG__;</script><div></div></body></html>"
        with self.assertRaisesRegex(FetchError, "no readable text"):
            self.read(lambda request: page(str(request.url), body=challenge))
        navigation = b"<html><body><script>track()</script><nav>Home Search</nav><p>Useful sentence about quartz that is long enough to keep.</p></body></html>"
        self.assertIn("Useful sentence", self.read(lambda request: page(str(request.url), body=navigation)).text)

    def test_plain_text_pages(self) -> None:
        """Return text pages as they are."""
        result = self.read(lambda request: page(str(request.url), body="纯文本内容".encode("gb18030"), content_type="text/plain"))
        self.assertEqual(result.text, "纯文本内容")


class WebToolTests(unittest.TestCase):
    def test_tools_format_results_and_sources(self) -> None:
        """Offer both tools with schemas and turn their results into model text."""
        registry = platform_tools()
        self.assertEqual([spec.name for spec in registry.specs()][-2:], ["web_search", "web_fetch"])
        self.assertEqual(registry.specs()[-2].parameters["required"], ["query"])
        hits = [web_search.SearchHit("Quartz", "https://e.org/quartz", "A mineral"), web_search.SearchHit("", "https://e.org/2", "")]
        with patch("public.tools.web.search", return_value=hits) as finder:
            execution = registry.execute(ToolCall("c1", "web_search", {"query": "quartz mineral"}), ToolContext("chat"))
        self.assertEqual(finder.call_args.kwargs, {"max_results": 5})
        self.assertIn("1. Quartz\nURL: https://e.org/quartz\nSummary: A mineral", execution.output)
        self.assertEqual([(source.url, source.title) for source in execution.entry.sources], [("https://e.org/quartz", "Quartz"), ("https://e.org/2", "")])
        with patch("public.tools.web.fetch", return_value=type("Page", (), {"url": "https://e.org/quartz", "title": "Quartz", "text": "Silicon dioxide.", "truncated": True})()) as reader:
            execution = registry.execute(ToolCall("c2", "web_fetch", {"url": "https://e.org/quartz"}), ToolContext("chat"))
        reader.assert_called_once_with("https://e.org/quartz")
        self.assertIn("[Web page: Quartz]\nURL: https://e.org/quartz\n\nSilicon dioxide.\n\n(The page text was cut", execution.output)
        refused = registry.execute(ToolCall("c3", "web_fetch", {"url": "http://127.0.0.1/"}), ToolContext("chat"))
        with self.assertRaises(FetchError):
            run_fetch(FetchArgs(url="http://127.0.0.1/"), ToolContext("chat"))
        with patch("public.tools.web.search", side_effect=web_search.SearchError("No search engine could answer: all down")):
            failed = registry.execute(ToolCall("c4", "web_search", {"query": "quartz"}), ToolContext("chat"))
        self.assertEqual(failed.entry.status, "error")
        self.assertIn("all down", failed.output)
        self.assertEqual(registry.execute(ToolCall("c5", "web_search", {"query": "q"}), ToolContext("chat")).entry.status, "error")


class WebSettingsApiTests(unittest.TestCase):
    """Settings routes for the SerpAPI key, with a fake credential vault."""

    def setUp(self) -> None:
        """Serve the API with an in-memory vault."""
        from fastapi.testclient import TestClient
        from public.api import app as module
        self.vault = {}
        for patcher in (patch("public.config.secrets.keyring.get_password", side_effect=lambda service, name: self.vault.get(name)),
                        patch("public.config.secrets.keyring.set_password", side_effect=lambda service, name, value: self.vault.update({name: value})),
                        patch("public.config.secrets.keyring.delete_password", side_effect=lambda service, name: self.vault.pop(name, None))):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.client = TestClient(module.app)

    def test_key_lifecycle(self) -> None:
        """Store only a key that SerpAPI accepts, then remove it."""
        self.assertEqual(self.client.get("/api/web-search").json(), {"engines": ["duckduckgo"], "google": {"hasKey": False, "keyPreview": ""}})
        denied = httpx.Response(401, request=httpx.Request("GET", "https://serpapi.com/search.json"))
        with patch("public.web.search.Google.search", side_effect=httpx.HTTPStatusError("bad", request=denied.request, response=denied)):
            self.assertEqual(self.client.put("/api/web-search/google/key", json={"secret": "short-key-123"}).status_code, 422)
        self.assertEqual(self.vault, {})
        with patch("public.web.search.Google.search", side_effect=httpx.ConnectError("offline")):
            self.assertEqual(self.client.put("/api/web-search/google/key", json={"secret": "short-key-123"}).status_code, 502)
        with patch("public.web.search.Google.search", return_value=[web_search.SearchHit("L", "https://e.org", "")]):
            saved = self.client.put("/api/web-search/google/key", json={"secret": "short-key-123"})
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(saved.json()["engines"], ["duckduckgo", "google"])
        self.assertTrue(saved.json()["google"]["hasKey"])
        self.assertNotIn("short-key-123", saved.text)
        self.assertEqual(self.vault, {"service:serpapi": "short-key-123"})
        with patch("public.web.search.DuckDuckGo.search", side_effect=RuntimeError("blocked")), \
             patch("public.web.search.Google.search", return_value=[web_search.SearchHit("L", "https://e.org", "")] * 2):
            report = self.client.post("/api/web-search/test").json()
        self.assertEqual([(item["name"], item["ok"], item["count"]) for item in report["results"]], [("duckduckgo", False, 0), ("google", True, 2)])
        self.assertTrue(report["available"])
        self.assertEqual(self.client.delete("/api/web-search/google/key").status_code, 204)
        self.assertEqual(self.client.get("/api/web-search").json()["engines"], ["duckduckgo"])


if __name__ == "__main__":
    unittest.main()
