"""Search the web through free engines, trying each one in turn."""

import os
from dataclasses import dataclass

import httpx

from public.config.secrets import get_service_secret

RETRIES = 2
TIMEOUT = 20
SERVICE = "serpapi"
SERPAPI_URL = "https://serpapi.com/search.json"
SERPAPI_KEY_VARIABLE = "SERPAPI_API_KEY"


class SearchError(Exception):
    """No search engine could answer a query."""


@dataclass(frozen=True)
class SearchHit:
    """One result of a web search."""

    title: str
    url: str
    snippet: str


class DuckDuckGo:
    """Free search that needs no key."""

    name = "duckduckgo"

    def search(
        self,
        query: str,
        max_results: int,
    ) -> list[SearchHit]:
        """Run a text search.

        Args:
            query (str): Search query.
            max_results (int): Number of results to request.

        Returns:
            list[SearchHit]: Results with a link.
        """
        from ddgs import DDGS

        with DDGS() as ddgs:
            rows = ddgs.text(query, max_results=max_results)
        return [SearchHit(row.get("title", ""), row["href"], row.get("body", ""))
                for row in rows if isinstance(row, dict) and row.get("href")]


class Google:
    """Google results through SerpAPI, which needs a key."""

    name = "google"

    def __init__(
        self,
        key: str,
    ) -> None:
        """Store the API key.

        Args:
            key (str): SerpAPI key.
        """
        self._key = key

    def search(
        self,
        query: str,
        max_results: int,
    ) -> list[SearchHit]:
        """Run a search through the REST endpoint.

        Args:
            query (str): Search query.
            max_results (int): Number of results to request.

        Returns:
            list[SearchHit]: Organic results with a link.

        Raises:
            httpx.HTTPError: If the request fails or the key is rejected.
        """
        response = httpx.get(
            SERPAPI_URL, params={"q": query, "num": max_results, "engine": "google", "api_key": self._key},
            timeout=TIMEOUT, follow_redirects=False,
        )
        response.raise_for_status()
        rows = response.json().get("organic_results") or []
        return [SearchHit(row.get("title", ""), row["link"], row.get("snippet", ""))
                for row in rows if isinstance(row, dict) and row.get("link")]


def stored_key() -> str:
    """Read the SerpAPI key from the credential vault or the environment.

    Returns:
        str: The key, or an empty string when none is set.
    """
    try:
        key = get_service_secret(SERVICE) or ""
    except Exception:
        key = ""
    return (key or os.environ.get(SERPAPI_KEY_VARIABLE, "")).strip()


def engines() -> list:
    """List the search engines in the order they are tried.

    Returns:
        list: DuckDuckGo, then Google when a SerpAPI key is stored in the
        credential vault or set in the environment variable SERPAPI_API_KEY.
    """
    found = [DuckDuckGo()]
    key = stored_key()
    if key:
        found.append(Google(key))
    return found


def search(
    query: str,
    *,
    max_results: int = 5,
    candidates: list | None = None,
) -> list[SearchHit]:
    """Search the web, falling back to the next engine when one fails.

    Args:
        query (str): Search query.
        max_results (int): Number of results to request from each engine.
        candidates (list | None): Engines to try; None uses engines().

    Returns:
        list[SearchHit]: Results of the first engine that answered.

    Raises:
        SearchError: If every engine failed or returned nothing.
    """
    problems = []
    for engine in candidates if candidates is not None else engines():
        for attempt in range(RETRIES):
            try:
                hits = engine.search(query, max_results)
            except Exception as error:
                problems.append(f"{engine.name}: {error}")
                continue
            if hits:
                return hits
            problems.append(f"{engine.name}: no results")
            break
    raise SearchError("No search engine could answer: " + "; ".join(problems))
