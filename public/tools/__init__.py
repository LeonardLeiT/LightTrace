"""Tools that models can call through the shared runtime."""

from public.tools.lookup import DOI_LOOKUP, LOCATION, NEWS, PAPER_SEARCH, RATES, REFERENCE, WEATHER
from public.tools.registry import Registry
from public.tools.web import WEB_FETCH, WEB_SEARCH

WEB_TOOL_NAMES = ("web_search", "web_fetch")


def platform_tools() -> Registry:
    """List the tools offered to every chat.

    Returns:
        Registry: Reference facts, scholarly lookups and live facts from free
        services, which are cheap, plus web search and page reading, which the
        runtime offers only when a message needs them.
    """
    return Registry((REFERENCE, PAPER_SEARCH, DOI_LOOKUP, WEATHER, LOCATION, RATES, NEWS, WEB_SEARCH, WEB_FETCH))
