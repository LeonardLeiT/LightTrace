"""Web search and page reading offered to every chat."""

from pydantic import BaseModel, ConfigDict, Field

from public.contracts.tools import ToolContext, ToolResult
from public.tools.registry import Tool
from public.web.fetch import fetch
from public.web.search import search

MAX_RESULTS = 5
MAX_CALLS = 2
FETCH_CALLS = 1


class SearchArgs(BaseModel):
    """Arguments of web_search."""

    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=2, max_length=500, description="A focused search query")


class FetchArgs(BaseModel):
    """Arguments of web_fetch."""

    model_config = ConfigDict(extra="forbid")

    url: str = Field(min_length=8, max_length=2000, description="Absolute http or https address of the page")


SEARCH_DESCRIPTION = (
    "Search the web. Use it only when the user asks for information from the web, or when "
    "the answer depends on facts that change over time such as recent events, current data, "
    "prices or new releases. Do not use it for stable scientific facts, explanations, "
    "calculations or writing. Returns titles, URLs and short summaries."
)
FETCH_DESCRIPTION = (
    "Read the main text of one web page when the user asks about that page or when a search "
    "summary is not enough. The returned text is limited in length."
)


def run_search(
    args: SearchArgs,
    context: ToolContext,
) -> ToolResult:
    """Search the web and format the results for the model.

    Args:
        args (SearchArgs): The search query.
        context (ToolContext): Unused call context.

    Returns:
        ToolResult: Numbered results and their URLs as sources.
    """
    hits = search(args.query, max_results=MAX_RESULTS)
    lines = [f"Web search results for: {args.query!r}"]
    for number, hit in enumerate(hits, 1):
        lines.append(f"{number}. {hit.title or 'No title'}\nURL: {hit.url}\nSummary: {hit.snippet or 'No summary'}")
    return ToolResult("\n\n".join(lines), sources=tuple((hit.url, hit.title) for hit in hits))


def run_fetch(
    args: FetchArgs,
    context: ToolContext,
) -> ToolResult:
    """Read a page and format its text for the model.

    Args:
        args (FetchArgs): The page address.
        context (ToolContext): Unused call context.

    Returns:
        ToolResult: Page text, with a note when it was cut short, and the page as source.
    """
    page = fetch(args.url)
    note = "\n\n(The page text was cut because it is longer than the supported size.)" if page.truncated else ""
    output = f"[Web page: {page.title or page.url}]\nURL: {page.url}\n\n{page.text}{note}"
    return ToolResult(output, sources=((page.url, page.title or page.url),))


WEB_SEARCH = Tool("web_search", SEARCH_DESCRIPTION, SearchArgs, run_search, max_calls=MAX_CALLS)
WEB_FETCH = Tool("web_fetch", FETCH_DESCRIPTION, FetchArgs, run_fetch, max_calls=FETCH_CALLS)
