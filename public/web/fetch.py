"""Read the main text of a web page, within safe limits."""

import ipaddress
import re
import socket
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

import httpx
import trafilatura

from public.files.detect import decode_text

MAX_BYTES = 2 * 1024 * 1024
MAX_CHARS = 15_000
MAX_REDIRECTS = 3
TIMEOUT = 20
USER_AGENT = "Mozilla/5.0 (compatible; LightTrace/0.1; +local research assistant)"
TEXT_TYPES = {"text/html", "text/plain", "application/xhtml+xml", "text/markdown"}
TAGS = re.compile(r"<[^>]+>")
CODE_BLOCKS = re.compile(r"<(script|style|noscript)[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
COMMENTS = re.compile(r"<!--.*?-->", re.DOTALL)
SPACES = re.compile(r"\s+")
MIN_FALLBACK_CHARS = 30


class FetchError(Exception):
    """A page could not be read safely."""


@dataclass(frozen=True)
class PageText:
    """The main text of a page."""

    url: str
    title: str
    text: str
    truncated: bool


def resolve(
    host: str,
) -> list[str]:
    """Resolve a host name to its addresses.

    Args:
        host (str): Host name or IP address literal.

    Returns:
        list[str]: Addresses the host points to.
    """
    return list({item[4][0] for item in socket.getaddrinfo(host, None)})


def _check(
    url: str,
    resolver,
) -> None:
    """Refuse addresses that could reach the local network.

    Args:
        url (str): Absolute URL.
        resolver: Function that maps a host name to its addresses.

    Raises:
        FetchError: If the URL is not HTTP(S), carries credentials, or points
        at a private, loopback or link-local address.
    """
    parts = urlsplit(url)
    host = parts.hostname
    if parts.scheme not in {"http", "https"} or not host:
        raise FetchError("Only http and https URLs can be read")
    if parts.username or parts.password:
        raise FetchError("URLs with credentials are not accepted")
    try:
        addresses = resolver(host)
    except OSError as error:
        raise FetchError(f"Unknown host {host}: {error}") from None
    for address in addresses:
        try:
            ip = ipaddress.ip_address(address.split("%")[0])
        except ValueError:
            continue
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            raise FetchError("Addresses on the local network are not accepted")


def _read(
    client: httpx.Client,
    url: str,
    resolver,
) -> tuple[str, bytes, str]:
    """Download a page, following a few redirects after checking each target.

    Args:
        client (httpx.Client): Client without redirect following.
        url (str): Absolute URL.
        resolver: Function that maps a host name to its addresses.

    Returns:
        tuple[str, bytes, str]: Final URL, body bytes and content type.

    Raises:
        FetchError: If a target is unsafe, the page is too large or the server fails.
    """
    current = url
    for _ in range(MAX_REDIRECTS + 1):
        _check(current, resolver)
        try:
            with client.stream("GET", current) as response:
                if response.status_code in {301, 302, 303, 307, 308}:
                    target = response.headers.get("location", "")
                    if not target:
                        raise FetchError("The page redirected without a target")
                    current = urljoin(current, target)
                    continue
                if response.status_code != 200:
                    raise FetchError(f"The server returned HTTP {response.status_code}")
                content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
                if content_type not in TEXT_TYPES:
                    raise FetchError(f"Unsupported content type {content_type or 'unknown'}")
                body = bytearray()
                for chunk in response.iter_bytes():
                    body.extend(chunk)
                    if len(body) > MAX_BYTES:
                        raise FetchError("The page is larger than 2 MB")
                return current, bytes(body), content_type
        except httpx.HTTPError as error:
            raise FetchError(f"Could not read the page: {error}") from None
    raise FetchError("The page redirected too many times")


def _plain(
    html: str,
) -> str:
    """Strip tags when the main text cannot be extracted.

    Script, style and comment blocks are removed first, so a page that only
    carries a script challenge yields no text instead of program code.

    Args:
        html (str): HTML source.

    Returns:
        str: Visible text with collapsed whitespace.
    """
    cleaned = COMMENTS.sub(" ", CODE_BLOCKS.sub(" ", html))
    body = re.search(r"<body[^>]*>(.*)</body>", cleaned, re.IGNORECASE | re.DOTALL)
    return SPACES.sub(" ", TAGS.sub(" ", body.group(1) if body else cleaned)).strip()


def fetch(
    url: str,
    *,
    max_chars: int = MAX_CHARS,
    transport: httpx.BaseTransport | None = None,
    resolver=resolve,
) -> PageText:
    """Read the main text of a web page.

    Args:
        url (str): Absolute http or https URL.
        max_chars (int): Maximum characters of text to return.
        transport (httpx.BaseTransport | None): Optional transport, for tests.
        resolver: Function that maps a host name to its addresses.

    Returns:
        PageText: Final URL, title, text and whether it was cut short.

    Raises:
        FetchError: If the page is unsafe to read, too large or unreadable.
    """
    with httpx.Client(timeout=TIMEOUT, transport=transport, headers={"User-Agent": USER_AGENT}, follow_redirects=False) as client:
        final, body, content_type = _read(client, url, resolver)
    html = decode_text(body)
    title = ""
    from_fallback = False
    if content_type in {"text/html", "application/xhtml+xml"}:
        text = trafilatura.extract(html, url=final, output_format="markdown", include_comments=False, include_tables=True,
                                   include_images=False, include_links=False, favor_recall=True)
        metadata = trafilatura.extract_metadata(html)
        title = metadata.title if metadata and metadata.title else ""
        if not text or len(text) < MIN_FALLBACK_CHARS:
            text, from_fallback = _plain(html), True
    else:
        text = html
    text = text.strip()
    if not text or (from_fallback and len(text) < MIN_FALLBACK_CHARS):
        raise FetchError("The page contains no readable text")
    return PageText(final, title.strip(), text[:max_chars], len(text) > max_chars)
