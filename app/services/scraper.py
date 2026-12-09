"""Fetch a lead's own website and return cleaned text for the LLM.

Only leads containing a URL (anywhere in the line) are fetched. trafilatura strips menus, footers, cookie banners and other
boilerplate; lines repeated across pages are dropped once. Returns None whenever there is nothing
usable (name-only lead, unreachable or blocked site, JS-only page) so the caller can fall back.
"""

import re
import socket
import asyncio
import ipaddress

from urllib.parse import urljoin, urlparse

import httpx
import httpcore
import trafilatura

from loguru import logger

MAX_PAGES = 4  # the homepage plus up to 3 internal pages
MAX_CHARS = 5000  # kept per page, so the prompt stays small
MAX_BYTES = 2_000_000  # body read per page; the rest is never downloaded
FETCH_TIMEOUT = 15  # seconds in total per page (httpx's own timeout is per read, so a slow drip never trips it)

# Internal pages most likely to say what the company sells and to whom, most useful first.
_KEY_PAGES = ('about', 'service', 'product', 'solution', 'pricing', 'industr', 'customer')
_HREF = re.compile(r'<a\s[^>]*href=["\']([^"\'#]+)', re.I)
_PATH = r'[A-Za-z0-9\-._~:/?#@!$&*+,;=%]'  # ASCII URL characters: stops at spaces, quotes, brackets
# A URL anywhere in the text: with a scheme or www, or a bare domain on a common TLD. The bare form
# skips e-mail addresses (joe@gmail.com) and look-alikes such as "St.Louis".
_URL = re.compile(
    rf'(?:https?://|www\.){_PATH}+'
    rf'|(?<![@\w.-])(?:[a-z0-9-]+\.)+(?:com|net|org|io|co|us|biz|info|ai|app|dev)\b(?:/{_PATH}*)?',
    re.I,
)
_HEADERS = {'User-Agent': 'Mozilla/5.0 (compatible; SalesIntelligenceBot/1.0)'}


def find_url(text: str) -> str | None:
    """The first URL anywhere in the text as an http(s) URL, or None if it has none."""
    # ponytail: first match wins; a social-media link ahead of the real site would win too.
    match = _URL.search(text)
    if match is None:
        return None
    url = match.group().rstrip('.,;:!?')  # sentence punctuation is not part of the URL
    return url if url.lower().startswith('http') else f'https://{url}'


class _PublicOnlyBackend(httpcore.AnyIOBackend):
    """Resolve once, refuse private/loopback/link-local addresses (SSRF), and connect to that
    exact IP, so DNS rebinding cannot swap the address after the check. Runs for every new
    connection, redirects included; TLS still uses the hostname for SNI and certificate checks.
    """

    async def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
        ips = [info[4][0] for info in infos]
        if not ips or not all(ipaddress.ip_address(ip).is_global for ip in ips):
            raise httpcore.ConnectError(f'blocked non-public address: {host}')
        for ip in ips[:-1]:  # try the next vetted address if one family (e.g. IPv6) is unreachable
            try:
                return await super().connect_tcp(ip, port, timeout, local_address, socket_options)
            except httpcore.ConnectError:
                pass
        return await super().connect_tcp(ips[-1], port, timeout, local_address, socket_options)


def _client() -> httpx.AsyncClient:
    transport = httpx.AsyncHTTPTransport()
    # ponytail: httpx has no public hook for the network backend, so this sets a private attribute
    # (httpx/httpcore are pinned in uv.lock; tests/test_scraper.py fails if an upgrade breaks it).
    transport._pool._network_backend = _PublicOnlyBackend()
    return httpx.AsyncClient(
        transport=transport, follow_redirects=True, max_redirects=5, timeout=10, headers=_HEADERS
    )


async def _get(client: httpx.AsyncClient, url: str) -> tuple[str, str] | None:
    """(final URL, HTML) of a page, or None. Bounded to MAX_BYTES of body and FETCH_TIMEOUT seconds."""

    async def fetch() -> tuple[str, str] | None:
        async with client.stream('GET', url) as r:
            if r.status_code != 200 or 'html' not in r.headers.get('content-type', ''):
                return None
            body = bytearray()
            async for chunk in r.aiter_bytes():  # already decompressed, so a zip bomb counts in full
                body += chunk
                if len(body) > MAX_BYTES:
                    break  # leaving the stream drops the connection; the rest is never downloaded
            html = bytes(body[:MAX_BYTES]).decode(r.encoding or 'utf-8', errors='replace')
            return str(r.url), html

    try:
        return await asyncio.wait_for(fetch(), FETCH_TIMEOUT)
    except Exception as e:  # DNS failure, timeout, TLS error, blocked address
        logger.warning(f'Could not fetch {url}: {e!r}')
        return None


def _host(url: str) -> str:
    return urlparse(url).netloc.lower().removeprefix('www.')


def _key_links(html: str, base: str) -> list[str]:
    """Same-site links whose path looks like an about/services/products page, best match first."""
    ranked: dict[str, int] = {}
    for href in _HREF.findall(html):
        url = urljoin(base, href.strip()).split('?')[0]
        path = urlparse(url).path.lower()
        if urlparse(url).scheme in ('http', 'https') and _host(url) == _host(base):
            for rank, key in enumerate(_KEY_PAGES):
                if key in path:
                    ranked.setdefault(url, rank)
                    break
    return sorted(ranked, key=ranked.get)[: MAX_PAGES - 1]


def _clean(html: str, seen: set[str]) -> str:
    text = trafilatura.extract(html, favor_recall=True, include_comments=False) or ''
    lines = [line.strip() for line in text.splitlines()]
    kept = [line for line in lines if line and line not in seen]  # drop cross-page repeats
    seen.update(kept)
    return '\n'.join(kept)[:MAX_CHARS]


async def fetch_site_text(lead: str) -> str | None:
    """Cleaned text of the lead's homepage and key internal pages, or None if unavailable."""
    url = find_url(lead)
    if url is None:
        return None
    async with _client() as client:
        home = await _get(client, url)
        if home is None:
            return None
        links = _key_links(home[1], home[0])
        others = await asyncio.gather(*(_get(client, link) for link in links))
    seen: set[str] = set()
    parts = []
    for page_url, html in filter(None, [home, *others]):
        if text := _clean(html, seen):
            parts.append(f'--- {page_url} ---\n{text}')
    logger.info(f'Fetched {len(parts)} page(s) for {lead!r}')
    return '\n\n'.join(parts) or None
