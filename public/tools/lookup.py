"""Local reference and scholarly lookup tools, plus live facts from free services."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from public.contracts.tools import ToolContext, ToolResult
from public.lookup.live import LiveError, exchange_rates, geocode, headlines, location, time_in, weather
from public.lookup.papers import Paper, find, resolve
from public.lookup.reference import ReferenceError, constants, constant, element, holiday, now
from public.tools.registry import Tool

MAX_PAPERS = 5


class ReferenceArgs(BaseModel):
    """Arguments of lookup_reference."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["time", "element", "constant", "holiday"] = Field(description="Which kind of fact to look up")
    key: str = Field(default="", max_length=60, description="Element symbol, name or atomic number; constant name or symbol; place name for time; empty for the local time")
    date: str = Field(default="", max_length=10, description="Date as YYYY-MM-DD to check one day, or a four-digit year to list that year's holidays")
    country: str = Field(default="CN", max_length=2, description="ISO country code for public holidays")


class PaperSearchArgs(BaseModel):
    """Arguments of find_papers."""

    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=3, max_length=300, description="Topic, title words or author to search for")


class DoiArgs(BaseModel):
    """Arguments of resolve_doi."""

    model_config = ConfigDict(extra="forbid")

    doi: str = Field(min_length=7, max_length=300, description="DOI, with or without a URL prefix")


class WeatherArgs(BaseModel):
    """Arguments of get_weather."""

    model_config = ConfigDict(extra="forbid")

    place: str = Field(min_length=1, max_length=100, description="City or town name")


class LocationArgs(BaseModel):
    """Arguments of get_location."""

    model_config = ConfigDict(extra="forbid")


class RatesArgs(BaseModel):
    """Arguments of get_exchange_rates."""

    model_config = ConfigDict(extra="forbid")

    base: str = Field(default="CNY", min_length=3, max_length=3, description="Three-letter currency code")


class NewsArgs(BaseModel):
    """Arguments of get_news."""

    model_config = ConfigDict(extra="forbid")

    count: int = Field(default=8, ge=1, le=20, description="Number of headlines")


REFERENCE_DESCRIPTION = (
    "Look up a fact without using a web search: the current date and time (optionally for a place), "
    "a chemical element (symbol, atomic number, name, standard atomic weight), a physical constant, "
    "or whether a date is a public holiday. Use it whenever the answer depends on today's date, a time zone, "
    "an exact constant or atomic weight, or a holiday calendar."
)
PAPER_DESCRIPTION = (
    "Search open scholarly indexes (Crossref, OpenAlex, arXiv) for publications on a topic. "
    "Use it to find papers, authors or venues, and to confirm publication details; it returns compact "
    "metadata with DOIs. Use it for literature questions instead of a web search."
)
DOI_DESCRIPTION = (
    "Resolve a DOI to its publication: title, authors, venue and year. Use it to verify or format a citation."
)
WEATHER_DESCRIPTION = (
    "Current weather and a two-day outlook for a place, from free weather services. "
    "Use it whenever the user asks about weather, temperature or precipitation."
)
LOCATION_DESCRIPTION = (
    "Approximate location of this computer, at city level, derived from its public IP address. "
    "Use it only when the user asks where they are or refers to local conditions without naming a place."
)
RATES_DESCRIPTION = (
    "Daily reference exchange rates for a base currency, such as CNY or USD. Use it for currency questions; "
    "the rates are reference rates, not real-time market quotes."
)
NEWS_DESCRIPTION = (
    "Current technology headlines from Hacker News. Use it when the user asks for tech news or what is being discussed."
)


def _papers(papers: list[Paper]) -> str:
    """Format paper records compactly.

    Args:
        papers (list[Paper]): Records to describe.

    Returns:
        str: Numbered lines with title, authors, venue, year and DOI.
    """
    lines = []
    for number, paper in enumerate(papers, 1):
        parts = [f"{number}. {paper.title}"]
        if paper.authors:
            parts.append(f"Authors: {paper.authors}")
        details = ", ".join(item for item in (paper.venue, paper.year) if item)
        if details:
            parts.append(f"Published: {details}")
        if paper.doi:
            parts.append(f"DOI: {paper.doi}")
        if paper.url:
            parts.append(f"URL: {paper.url}")
        lines.append("\n   ".join(parts))
    return "\n\n".join(lines)


def run_reference(
    args: ReferenceArgs,
    context: ToolContext,
) -> ToolResult:
    """Answer from local data, geocoding or a holiday calendar.

    Args:
        args (ReferenceArgs): Kind of fact and its key.
        context (ToolContext): Unused call context.

    Returns:
        ToolResult: The fact, or a list of available constants.

    Raises:
        ReferenceError: If the key matches nothing.
    """
    if args.kind == "time":
        if args.key.strip():
            return ToolResult(f"Current time in {args.key.strip()}: {time_in(geocode(args.key).timezone)}")
        return ToolResult(f"Current date and time: {now()}")
    if args.kind == "holiday":
        found = holiday(args.date, args.country)
        if "holidays" in found:
            names = "; ".join(f"{when} {name}" for when, name in found["holidays"])
            return ToolResult(f"Public holidays in {found['country']} {found['year']}: {names}. Make-up working days around them are not included.")
        state = found["name"] or ("weekend" if found["weekend"] else "working day")
        note = " Make-up working days around it are not included." if found["name"] else ""
        return ToolResult(f"{found['date']} is a {state} ({found['weekday']}) in {args.country.upper()}.{note}")
    if args.kind == "element":
        found = element(args.key)
        return ToolResult(f"{found['name']} ({found['symbol']}): atomic number {found['number']}, standard atomic weight {found['mass']} u")
    try:
        found = constant(args.key)
    except ReferenceError:
        return ToolResult(f"No constant named {args.key!r}. Known constants: {', '.join(constants())}")
    unit = f" {found['unit']}" if found["unit"] else ""
    return ToolResult(f"{found['name']} ({found['symbol']}): {found['value']:g}{unit}")


def run_papers(
    args: PaperSearchArgs,
    context: ToolContext,
) -> ToolResult:
    """Search the scholarly indexes.

    Args:
        args (PaperSearchArgs): The query.
        context (ToolContext): Unused call context.

    Returns:
        ToolResult: Up to five records and their URLs as sources.
    """
    papers = find(args.query, max_results=MAX_PAPERS)
    sources = []
    for paper in papers:
        url = f"https://doi.org/{paper.doi}" if paper.doi else paper.url
        if url and url not in sources:
            sources.append(url)
    return ToolResult(f"Papers matching {args.query!r}:\n\n{_papers(papers)}", sources=tuple((url, url) for url in sources))


def run_doi(
    args: DoiArgs,
    context: ToolContext,
) -> ToolResult:
    """Resolve a DOI.

    Args:
        args (DoiArgs): The DOI.
        context (ToolContext): Unused call context.

    Returns:
        ToolResult: One record and its DOI link as source.
    """
    paper = resolve(args.doi)
    url = f"https://doi.org/{paper.doi}"
    return ToolResult(_papers([paper]), sources=((url, paper.title),))


def run_weather(
    args: WeatherArgs,
    context: ToolContext,
) -> ToolResult:
    """Read the weather for a place.

    Args:
        args (WeatherArgs): The place.
        context (ToolContext): Unused call context.

    Returns:
        ToolResult: Weather summary.
    """
    return ToolResult(weather(args.place))


def run_location(
    args: LocationArgs,
    context: ToolContext,
) -> ToolResult:
    """Locate this computer.

    Args:
        args (LocationArgs): Unused; the location comes from the public IP.
        context (ToolContext): Unused call context.

    Returns:
        ToolResult: Location summary.
    """
    return ToolResult(location())


def run_rates(
    args: RatesArgs,
    context: ToolContext,
) -> ToolResult:
    """Read reference exchange rates.

    Args:
        args (RatesArgs): The base currency.
        context (ToolContext): Unused call context.

    Returns:
        ToolResult: Rates summary.
    """
    return ToolResult(exchange_rates(args.base))


def run_news(
    args: NewsArgs,
    context: ToolContext,
) -> ToolResult:
    """Read technology headlines.

    Args:
        args (NewsArgs): Number of headlines.
        context (ToolContext): Unused call context.

    Returns:
        ToolResult: Headlines with links as sources.
    """
    text = headlines(args.count)
    urls = tuple(line.rsplit(" ", 1)[-1] for line in text.splitlines() if line.startswith(tuple("123456789")) and "http" in line)
    return ToolResult(text, sources=tuple((url, url) for url in urls))


REFERENCE = Tool("lookup_reference", REFERENCE_DESCRIPTION, ReferenceArgs, run_reference, max_calls=5)
PAPER_SEARCH = Tool("find_papers", PAPER_DESCRIPTION, PaperSearchArgs, run_papers, max_calls=2)
DOI_LOOKUP = Tool("resolve_doi", DOI_DESCRIPTION, DoiArgs, run_doi, max_calls=3)
WEATHER = Tool("get_weather", WEATHER_DESCRIPTION, WeatherArgs, run_weather, max_calls=2)
LOCATION = Tool("get_location", LOCATION_DESCRIPTION, LocationArgs, run_location, max_calls=1)
RATES = Tool("get_exchange_rates", RATES_DESCRIPTION, RatesArgs, run_rates, max_calls=2)
NEWS = Tool("get_news", NEWS_DESCRIPTION, NewsArgs, run_news, max_calls=1)

__all__ = ["DOI_LOOKUP", "LOCATION", "NEWS", "PAPER_SEARCH", "RATES", "REFERENCE", "WEATHER", "LiveError"]
