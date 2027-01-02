"""Paper metadata from open scholarly indexes, in trial order."""

import re
from dataclasses import dataclass
from urllib.parse import quote
from xml.etree import ElementTree

import httpx

TIMEOUT = 10
MAILTO = "lighttrace@localhost"
CROSSREF = "https://api.crossref.org/works"
OPENALEX = "https://api.openalex.org/works"
ARXIV = "https://export.arxiv.org/api/query"
ATOM = "{http://www.w3.org/2005/Atom}"
ARXIV_NS = "{http://arxiv.org/schemas/atom}"
DOI_PATTERN = re.compile(r"10\.\d{4,9}/\S+", re.IGNORECASE)


@dataclass(frozen=True)
class Paper:
    """The bibliographic record of one publication."""

    title: str
    authors: str
    venue: str
    year: str
    doi: str
    url: str


def _clean(text) -> str:
    """Collapse whitespace in a title or name.

    Args:
        text: Raw string or None.

    Returns:
        str: Cleaned text.
    """
    return re.sub(r"\s+", " ", text or "").strip()


def _year(parts) -> str:
    """Read the first year in a Crossref date-parts list.

    Args:
        parts: List such as [[2024, 5]].

    Returns:
        str: Four-digit year, or empty.
    """
    for group in parts or []:
        if group and str(group[0]).isdigit():
            return str(group[0])
    return ""


def crossref(
    query: str,
    max_results: int,
) -> list[Paper]:
    """Search Crossref.

    Args:
        query (str): Free-text query.
        max_results (int): Number of records to request.

    Returns:
        list[Paper]: Records with a title.
    """
    response = httpx.get(CROSSREF, params={"query.bibliographic": query, "rows": max_results, "mailto": MAILTO}, timeout=TIMEOUT)
    response.raise_for_status()
    papers = []
    for item in response.json().get("message", {}).get("items", []):
        title = _clean((item.get("title") or [""])[0])
        doi = item.get("DOI", "")
        # Skip supplementary files, which rank high but carry no article.
        if not title or re.search(r"\.s\d+$|\.suppl\d*$", doi) or re.match(r"(supporting|supplementary) information", title, re.IGNORECASE):
            continue
        authors = ", ".join(_clean(f"{a.get('given', '')} {a.get('family', '')}") for a in item.get("author", [])[:6])
        papers.append(Paper(
            title, authors, _clean((item.get("container-title") or [""])[0]), _year(item.get("issued", {}).get("date-parts")),
            item.get("DOI", ""), item.get("URL", ""),
        ))
    return papers


def openalex(
    query: str,
    max_results: int,
) -> list[Paper]:
    """Search OpenAlex.

    Args:
        query (str): Free-text query.
        max_results (int): Number of records to request.

    Returns:
        list[Paper]: Records with a title.
    """
    response = httpx.get(OPENALEX, params={"search": query, "per_page": max_results, "mailto": MAILTO}, timeout=TIMEOUT)
    response.raise_for_status()
    papers = []
    for item in response.json().get("results", []):
        title = _clean(item.get("display_name"))
        if not title:
            continue
        location = item.get("primary_location") or {}
        source = location.get("source") or {}
        doi = (item.get("doi") or "").replace("https://doi.org/", "")
        papers.append(Paper(
            title, ", ".join(_clean(a.get("author", {}).get("display_name")) for a in item.get("authorships", [])[:6]),
            _clean(source.get("display_name")), str(item.get("publication_year") or ""), doi,
            location.get("landing_page_url") or item.get("id") or "",
        ))
    return papers


def arxiv(
    query: str,
    max_results: int,
) -> list[Paper]:
    """Search arXiv preprints.

    Args:
        query (str): Free-text query.
        max_results (int): Number of records to request.

    Returns:
        list[Paper]: Records with a title.
    """
    response = httpx.get(ARXIV, params={"search_query": f"all:{query}", "max_results": max_results}, timeout=TIMEOUT)
    response.raise_for_status()
    papers = []
    for entry in ElementTree.fromstring(response.text).iter(ATOM + "entry"):
        title = _clean(entry.findtext(ATOM + "title"))
        if not title:
            continue
        published = _clean(entry.findtext(ATOM + "published"))
        papers.append(Paper(
            title, ", ".join(_clean(a.findtext(ATOM + "name")) for a in entry.findall(ATOM + "author")[:6]),
            _clean(entry.findtext(ARXIV_NS + "journal_ref")), published[:4], _clean(entry.findtext(ARXIV_NS + "doi")),
            _clean(entry.findtext(ATOM + "id")),
        ))
    return papers


def find(
    query: str,
    *,
    max_results: int = 5,
    sources=None,
) -> list[Paper]:
    """Search the scholarly indexes in order until one answers.

    Args:
        query (str): Free-text query.
        max_results (int): Number of records to request.
        sources: Functions to try; None uses Crossref, OpenAlex and arXiv.

    Returns:
        list[Paper]: Records of the first source that answered.

    Raises:
        LookupError: If every source failed or returned nothing.
    """
    problems = []
    for source in sources if sources is not None else (crossref, openalex, arxiv):
        try:
            papers = source(query, max_results)
        except Exception as error:
            problems.append(f"{source.__name__}: {str(error)[:120]}")
            continue
        if papers:
            return papers
        problems.append(f"{source.__name__}: no results")
    raise LookupError("No scholarly index answered: " + "; ".join(problems))


def resolve(
    doi: str,
) -> Paper:
    """Resolve a DOI to its record through Crossref, then OpenAlex.

    Args:
        doi (str): DOI, with or without a URL prefix.

    Returns:
        Paper: The bibliographic record.

    Raises:
        ValueError: If the text holds no DOI.
        LookupError: If no index knows the DOI.
    """
    found = DOI_PATTERN.search(doi)
    if not found:
        raise ValueError("No DOI found in the text")
    identifier = found.group(0).rstrip(".,;)")
    try:
        return crossref_doi(identifier)
    except Exception as error:
        try:
            return openalex_doi(identifier)
        except Exception:
            raise LookupError(f"No scholarly index knows DOI {identifier}: {str(error)[:120]}") from None


def crossref_doi(
    doi: str,
) -> Paper:
    """Fetch one record from Crossref.

    Args:
        doi (str): DOI without a URL prefix.

    Returns:
        Paper: The bibliographic record.
    """
    response = httpx.get(f"{CROSSREF}/{quote(doi, safe='')}", params={"mailto": MAILTO}, timeout=TIMEOUT)
    response.raise_for_status()
    item = response.json().get("message", {})
    title = _clean((item.get("title") or [""])[0])
    if not title:
        raise LookupError("Crossref returned no title")
    authors = ", ".join(_clean(f"{a.get('given', '')} {a.get('family', '')}") for a in item.get("author", [])[:6])
    return Paper(title, authors, _clean((item.get("container-title") or [""])[0]), _year(item.get("issued", {}).get("date-parts")), doi, item.get("URL", ""))


def openalex_doi(
    doi: str,
) -> Paper:
    """Fetch one record from OpenAlex.

    Args:
        doi (str): DOI without a URL prefix.

    Returns:
        Paper: The bibliographic record.
    """
    response = httpx.get(f"{OPENALEX}/https://doi.org/{quote(doi, safe='')}", params={"mailto": MAILTO}, timeout=TIMEOUT)
    response.raise_for_status()
    item = response.json()
    location = item.get("primary_location") or {}
    source = location.get("source") or {}
    return Paper(_clean(item.get("display_name")),
                  ", ".join(_clean(a.get("author", {}).get("display_name")) for a in item.get("authorships", [])[:6]),
                  _clean(source.get("display_name")), str(item.get("publication_year") or ""), doi, location.get("landing_page_url") or "")
