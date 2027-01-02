"""Verify local reference facts, scholarly lookups, the web policy and the runtime's tool offering."""

import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import httpx

from public.contracts.workspace import MessageEntry, Usage
from public.files.attachments import save_attachment
from public.llm.streaming import TEXT, StreamEvent
from public.lookup import papers
from public.lookup import live
from public.lookup.reference import ReferenceError, constant, element, holiday, now
from public.llm import resolver
from public.runtime import reply as runtime_reply
from public.storage import chats, projects
from public.storage.jsonio import utc_now
from public.tools import WEB_TOOL_NAMES, platform_tools
from public.contracts.tools import ToolCall, ToolContext
from public.web.policy import ALLOWED, OFF, REQUIRED, allow_web


def respond(body: str, url: str = "https://api.example.org/") -> httpx.Response:
    """Build a JSON or XML response for a mocked index.

    Args:
        body (str): Response text.
        url (str): Request URL.

    Returns:
        httpx.Response: The response.
    """
    return httpx.Response(200, text=body, request=httpx.Request("GET", url))


CROSSREF = {"message": {"items": [
    {"title": ["Quartz under pressure"], "author": [{"given": "A.", "family": "Smith"}], "container-title": ["Nature"],
     "issued": {"date-parts": [[2024, 5]]}, "DOI": "10.1000/q", "URL": "https://doi.org/10.1000/q"},
    {"title": [], "DOI": "10.1000/empty"},
]}}
OPENALEX = {"results": [
    {"display_name": "Deep potentials", "authorships": [{"author": {"display_name": "B. Lee"}}],
     "primary_location": {"source": {"display_name": "Science"}, "landing_page_url": "https://s.org/1"},
     "publication_year": 2025, "doi": "https://doi.org/10.2000/d"},
]}
ARXIV = """<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
<entry><title>Machine
learning  potentials</title><author><name>C. Wu</name></author><published>2026-01-02T00:00:00Z</published>
<id>http://arxiv.org/abs/2601.00001v1</id><arxiv:doi>10.3000/a</arxiv:doi><arxiv:journal_ref>Phys. Rev. B</arxiv:journal_ref></entry></feed>"""


class ReferenceTests(unittest.TestCase):
    def test_local_facts(self) -> None:
        """Look up elements by symbol, name and number, and constants by name or symbol."""
        self.assertEqual(element("Si")["number"], 14)
        self.assertEqual(element("silicon")["symbol"], "Si")
        self.assertEqual(element("26")["symbol"], "Fe")
        self.assertAlmostEqual(element("O")["mass"], 15.999)
        with self.assertRaises(ReferenceError):
            element("unobtainium")
        self.assertEqual(constant("k")["name"], "boltzmann constant")
        self.assertEqual(constant("N_A")["value"], 6.02214076e23)
        self.assertEqual(constant("speed of light")["unit"], "m/s")
        with self.assertRaises(ReferenceError):
            constant("force of will")
        self.assertIn("UTC", now())


class PaperTests(unittest.TestCase):
    def test_each_index_is_parsed(self) -> None:
        """Read records from Crossref, OpenAlex and arXiv responses."""
        with patch.object(papers.httpx, "get", return_value=respond(CROSSREF and str(CROSSREF).replace("'", '"'))):
            found = papers.crossref("quartz", 2)
        self.assertEqual([(p.title, p.authors, p.venue, p.year, p.doi) for p in found], [("Quartz under pressure", "A. Smith", "Nature", "2024", "10.1000/q")])
        with patch.object(papers.httpx, "get", return_value=respond(str(OPENALEX).replace("'", '"'))):
            found = papers.openalex("potentials", 5)
        self.assertEqual((found[0].title, found[0].authors, found[0].year, found[0].doi, found[0].url), ("Deep potentials", "B. Lee", "2025", "10.2000/d", "https://s.org/1"))
        with patch.object(papers.httpx, "get", return_value=respond(ARXIV)):
            found = papers.arxiv("potentials", 5)
        self.assertEqual((found[0].title, found[0].authors, found[0].venue, found[0].year, found[0].doi), ("Machine learning potentials", "C. Wu", "Phys. Rev. B", "2026", "10.3000/a"))

    def test_find_falls_back_in_order(self) -> None:
        """Try the next index when one fails or returns nothing."""
        calls = []

        def failing(query, max_results):
            """Record the call and fail."""
            calls.append("failing")
            raise httpx.ConnectError("down")

        def empty(query, max_results):
            """Record the call and return nothing."""
            calls.append("empty")
            return []

        def good(query, max_results):
            """Record the call and return one record."""
            calls.append("good")
            return [papers.Paper("T", "A", "V", "2026", "10.1000/t", "")]

        found = papers.find("topic", sources=(failing, empty, good))
        self.assertEqual((calls, found[0].doi), (["failing", "empty", "good"], "10.1000/t"))
        with self.assertRaisesRegex(LookupError, "No scholarly index answered"):
            papers.find("topic", sources=(failing, empty))

    def test_resolve_doi(self) -> None:
        """Extract a DOI from pasted text and resolve it through Crossref, then OpenAlex."""
        record = {"message": {"title": ["Quartz"], "author": [{"given": "A.", "family": "Smith"}], "container-title": ["Nature"],
                              "issued": {"date-parts": [[2024, 3]]}, "DOI": "10.1000/q", "URL": "https://doi.org/10.1000/q"}}
        with patch.object(papers.httpx, "get", return_value=respond(str(record).replace("'", '"'))):
            paper = papers.resolve("See https://doi.org/10.1000/q.")
        self.assertEqual((paper.title, paper.doi, paper.year), ("Quartz", "10.1000/q", "2024"))
        with self.assertRaisesRegex(ValueError, "No DOI"):
            papers.resolve("no identifier here")
        with patch.object(papers.httpx, "get", side_effect=[httpx.HTTPStatusError("404", request=httpx.Request("GET", "https://api.crossref.org/works/x"), response=httpx.Response(404)), respond(str(OPENALEX["results"][0]).replace("'", '"'))]):
            paper = papers.resolve("10.2000/d")
        self.assertEqual(paper.title, "Deep potentials")


class PolicyTests(unittest.TestCase):
    def test_classification(self) -> None:
        """Require the web when asked, allow it for time-sensitive questions, otherwise keep it off."""
        self.assertEqual(allow_web("联网查一下最新的模型"), REQUIRED)
        self.assertEqual(allow_web("search for the quartz space group"), REQUIRED)
        self.assertEqual(allow_web("这篇文章 https://e.org/x 讲了什么"), REQUIRED)
        self.assertEqual(allow_web("最新发布的 Python 版本是多少"), ALLOWED)
        self.assertEqual(allow_web("2026 年有哪些新论文"), ALLOWED)
        self.assertEqual(allow_web("石英的晶系是什么"), OFF)
        self.assertEqual(allow_web("最新价格是多少", has_attachments=True), OFF)
        self.assertEqual(allow_web("那这个呢", recent_web=True), ALLOWED)
        self.assertEqual(allow_web("那这个呢"), OFF)


class RuntimePolicyTests(unittest.TestCase):
    def setUp(self) -> None:
        """Use temporary storage, a fixed configuration and a recording model."""
        from public.config.model_config import WorkspaceConfig
        folder = __import__("tempfile").TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        for patcher in (patch.object(chats, "CHATS", root / "chats"), patch.object(projects, "PROJECTS", root / "projects")):
            patcher.start()
            self.addCleanup(patcher.stop)
        settings = WorkspaceConfig.model_validate({"initialized": True, "defaultModel": "custom-test/chat-model", "providers": [
            {"id": "custom-test", "name": "Test", "host": "https://example.org", "enabled": True, "models": [{"id": "chat-model"}]},
        ]})
        self.seen = []

        def streams(*args, **kwargs):
            """Record the offered tools and system prompt, then answer."""
            self.seen.append(([spec.name for spec in kwargs.get("tools") or []], args[3][0].parts[0].text))
            yield StreamEvent(TEXT, text="Answer.")

        for patcher in (patch.object(resolver, "load_config", return_value=settings),
                        patch.object(runtime_reply, "get_secret", return_value="k"),
                        patch.object(runtime_reply, "stream_complete", side_effect=streams)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def chat(self, content: str, with_file: bool = False):
        """Create a chat with one user message.

        Args:
            content (str): Message text.
            with_file (bool): Attach a stored text file.

        Returns:
            Chat: The stored chat.
        """
        chat = chats.create_chat()
        attachments = [save_attachment(b"x", "a.txt", chats.attachment_dir(chat.id))] if with_file else []
        entry = MessageEntry(id=str(uuid4()), role="user", content=content, at=utc_now(), attachments=attachments)
        return chats.append_entries(chat.id, [entry])

    def test_tools_follow_the_policy(self) -> None:
        """Offer cheap lookups always and web tools only when the message needs them."""
        registry = platform_tools()
        self.assertEqual([spec.name for spec in registry.specs()][-2:], ["web_search", "web_fetch"])
        self.assertEqual(registry.specs()[-2].max_calls, 2)
        list(runtime_reply.reply_events(self.chat("石英的晶系是什么"), registry=registry))
        offered, instructions = self.seen[-1]
        self.assertNotIn("web_search", offered)
        self.assertIn("Answer without web search.", instructions)
        list(runtime_reply.reply_events(self.chat("联网查一下今天有什么新闻"), registry=registry))
        offered, instructions = self.seen[-1]
        self.assertIn("web_search", offered)
        self.assertIn("use the web_search tool", instructions)
        list(runtime_reply.reply_events(self.chat("最新版本是多少", with_file=True), registry=registry))
        self.assertNotIn("web_search", self.seen[-1][0])
        offered_without_web = [spec.name for spec in registry.specs(exclude=WEB_TOOL_NAMES)]
        self.assertEqual(offered_without_web, ["lookup_reference", "find_papers", "resolve_doi", "get_weather", "get_location", "get_exchange_rates", "get_news"])


class LiveTests(unittest.TestCase):
    """Live facts from mocked services, including fallbacks and caching."""

    def setUp(self) -> None:
        """Start every test with an empty cache."""
        live._cache.clear()
        self.calls = []
        self.requests = []

        def get(url, params=None, headers=None, timeout=8):
            """Answer from a fixed table of responses and record the calls.

            Args:
                url (str): Endpoint.
                params (dict | None): Query parameters.
                headers (dict | None): Unused.
            """
            self.calls.append(url)
            self.requests.append((url, params))
            if url == live.GEOCODING:
                return {"results": [{"name": "Beijing", "country": "China", "latitude": 39.9, "longitude": 116.4, "timezone": "Asia/Shanghai"}]}
            if url == live.FORECAST:
                return {"current": {"time": "2026-12-29T14:00", "temperature_2m": 2.5, "relative_humidity_2m": 30, "apparent_temperature": -1.0,
                                    "weather_code": 0, "wind_speed_10m": 12},
                        "daily": {"time": ["2026-12-29", "2026-12-30"], "weather_code": [0, 3], "temperature_2m_max": [5.0, 6.0],
                                  "temperature_2m_min": [-4.0, -3.0], "precipitation_probability_max": [0, 10]}}
            if url.startswith(live.WTTR):
                return {"current_condition": [{"weatherDesc": [{"value": "Sunny"}], "temp_C": "3", "FeelsLikeC": "0", "humidity": "35", "windspeedKmph": "10"}],
                        "weather": [{"date": "2026-12-29", "mintempC": "-4", "maxtempC": "5"}]}
            if url == live.IP_API:
                return {"status": "success", "city": "深圳", "regionName": "广东", "country": "中国", "lat": 22.5, "lon": 114.0, "timezone": "Asia/Shanghai"}
            if url == live.IP_WHO:
                return {"city": "Shenzhen", "region": "Guangdong", "country": "China", "latitude": 22.5, "longitude": 114.0, "timezone": {"id": "Asia/Shanghai"}}
            if url.startswith(live.RATES_CDN):
                return {"date": "2026-12-29", "cny": {"usd": 0.14, "eur": 0.13, "jpy": 21.0, "gbp": 0.11, "hkd": 1.1}}
            if url.startswith(live.RATES):
                return {"result": "success", "rates": {"USD": 0.14, "EUR": 0.13, "CNY": 1.0, "JPY": 21.0}, "time_last_update_utc": "Mon, 29 Dec 2026 00:00:00 +0000"}
            if url == live.NEWS:
                return {"hits": [{"title": "A story", "points": 100, "url": "https://e.org/a"}, {"title": "No link", "points": 5}]}
            raise httpx.ConnectError("unexpected " + url)

        patcher = patch.object(live, "_get", side_effect=get)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.answer = get

    def test_weather_geocoding_and_cache(self) -> None:
        """Resolve a place once, format the forecast and reuse both on the next call."""
        report = live.weather("Beijing")
        self.assertIn("Now: clear sky , 2.5°C", report)
        self.assertIn("2026-12-30: overcast, -3.0 to 6.0°C", report)
        self.assertEqual(self.calls.count(live.GEOCODING), 1)
        live.weather("Beijing")
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(live.geocode("Beijing").timezone, "Asia/Shanghai")
        self.assertEqual(len(self.calls), 2)

    def test_chinese_place_names(self) -> None:
        """Ask the geocoder in Chinese for Chinese place names and in English otherwise."""
        self.calls.clear()
        live._cache.clear()
        live.geocode("深圳")
        live.geocode("Shenzhen")
        languages = [params["language"] for url, params in [(url, params) for url, params in self.requests if url == live.GEOCODING]]
        self.assertEqual(languages, ["zh", "en"])

    def test_fallbacks(self) -> None:
        """Use the secondary service when the primary one fails."""
        def down(url, params=None, headers=None, timeout=8):
            """Fail the primary service and answer everything else from the fixtures.

            Args:
                url (str): Endpoint.
                params (dict | None): Query parameters.
                headers (dict | None): Unused.
            """
            if url == live.FORECAST:
                raise httpx.ConnectError("down")
            return self.answer(url)

        with patch.object(live, "_get", side_effect=down):
            self.assertIn("(wttr.in)", live.weather("Beijing"))

        def down_ip(url, params=None, headers=None, timeout=8):
            """Fail ip-api.com and answer everything else from the fixtures.

            Args:
                url (str): Endpoint.
                params (dict | None): Query parameters.
                headers (dict | None): Unused.
            """
            if url == live.IP_API:
                raise httpx.ConnectError("down")
            return self.answer(url)

        live._cache.clear()
        with patch.object(live, "_get", side_effect=down_ip):
            self.assertIn("Shenzhen, Guangdong", live.location())
        live._cache.clear()
        with patch.object(live, "_get", side_effect=httpx.ConnectError("down")):
            with self.assertRaisesRegex(live.LiveError, "and"):
                live.location()

    def test_rates_news_time(self) -> None:
        """Validate the currency code, format rates and headlines, and compute time zones."""
        self.assertIn("1 CNY = 0.1400 USD, 0.1300 EUR, 21.0000 JPY", live.exchange_rates("cny"))
        self.assertIn("daily rates", live.exchange_rates("CNY"))
        self.assertIn("2026-12-29", live.exchange_rates("CNY"))
        live._cache.clear()

        def no_cdn(url, params=None, headers=None, timeout=8):
            """Fail the CDN and answer from ExchangeRate-API.

            Args:
                url (str): Endpoint.
                params (dict | None): Query parameters.
                headers (dict | None): Unused.
                timeout (float): Unused.
            """
            if url.startswith(live.RATES_CDN):
                raise httpx.ConnectError("down")
            return self.answer(url)

        with patch.object(live, "_get", side_effect=no_cdn):
            self.assertIn("0.1400 USD", live.exchange_rates("CNY"))
        with self.assertRaisesRegex(live.LiveError, "three-letter"):
            live.exchange_rates("yuan")
        news = live.headlines(8)
        self.assertIn("1. A story (100 points) https://e.org/a", news)
        self.assertIn("2. No link (5 points)", news)
        self.assertIn("Asia/Shanghai", live.time_in("Asia/Shanghai"))
        with self.assertRaisesRegex(live.LiveError, "Unknown time zone"):
            live.time_in("Mars/Olympus")
        self.assertIn("UTC", now("Asia/Shanghai"))
        with self.assertRaises(ReferenceError):
            now("Mars/Olympus")

    def test_holidays(self) -> None:
        """Recognize a public holiday and an ordinary working day."""
        self.assertEqual(holiday("2026-10-01", "CN")["name"], "国庆节")
        day = holiday("2026-12-30", "CN")
        self.assertEqual((day["name"], day["weekend"], day["weekday"]), ("", False, "Wednesday"))
        self.assertTrue(holiday("2027-01-02")["weekend"])
        year = holiday("2026", "CN")
        self.assertEqual((year["year"], len(year["holidays"])), (2026, 22))
        self.assertIn(("2026-10-01", "国庆节"), year["holidays"])
        with self.assertRaisesRegex(ReferenceError, "YYYY-MM-DD"):
            holiday("tomorrow")
        with self.assertRaisesRegex(ReferenceError, "YYYY-MM-DD"):
            holiday("2026-13-45")
        with self.assertRaisesRegex(ReferenceError, "No holiday calendar"):
            holiday("2026-10-01", "ZZ")

    def test_tools_use_live_sources(self) -> None:
        """Run the live tools through the registry."""
        registry = platform_tools()
        self.assertEqual([spec.name for spec in registry.specs()][:7], ["lookup_reference", "find_papers", "resolve_doi", "get_weather", "get_location", "get_exchange_rates", "get_news"])
        context = ToolContext(chat_id="chat")
        self.assertIn("clear sky", registry.execute(ToolCall("c1", "get_weather", {"place": "Beijing"}), context).output)
        self.assertIn("深圳", registry.execute(ToolCall("c2", "get_location", {}), context).output)
        self.assertIn("0.1400 USD", registry.execute(ToolCall("c3", "get_exchange_rates", {}), context).output)
        news = registry.execute(ToolCall("c4", "get_news", {"count": 2}), context)
        self.assertEqual(news.entry.sources[0].url, "https://e.org/a")
        self.assertIn("Asia/Shanghai", registry.execute(ToolCall("c5", "lookup_reference", {"kind": "time", "key": "Beijing"}), context).output)
        self.assertIn("国庆节", registry.execute(ToolCall("c6", "lookup_reference", {"kind": "holiday", "date": "2026-10-01"}), context).output)
        year = registry.execute(ToolCall("c8", "lookup_reference", {"kind": "holiday", "date": "2026"}), context).output
        self.assertIn("2026-10-01 国庆节", year)
        self.assertIn("Make-up working days", year)
        self.assertIn("Current date and time", registry.execute(ToolCall("c7", "lookup_reference", {"kind": "time"}), context).output)


if __name__ == "__main__":
    unittest.main()
