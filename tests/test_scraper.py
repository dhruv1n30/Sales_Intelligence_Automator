"""Offline checks for app/services/scraper.py (no network, no Gemini).

Run: python -m tests.test_scraper
"""

import asyncio

import httpx

from app.services import scraper
from app.services.scraper import _get, _clean, _client, find_url, _key_links

PAGE = """<html><body>
<div id="cookie-banner">We use cookies. Accept all cookies to continue browsing.</div>
<nav><a href="/">Home</a> <a href="/about">About</a> <a href="/contact">Contact</a></nav>
<main><h1>Acme Cold Storage</h1>
<p>Acme Cold Storage runs temperature controlled warehouses for grocery distributors and food
manufacturers across the Midwest, with 24 hour monitoring and same day dock scheduling.</p>
<p>Our commercial customers rely on us for pallet storage, cross docking and regional delivery
of frozen and refrigerated goods, backed by a dedicated account manager for every client.</p></main>
<footer>Copyright 2025 Acme. All rights reserved. Privacy policy. Terms of use.</footer>
</body></html>"""


def test_find_url():
    # the whole line is a URL
    assert find_url('https://www.houstonroofingonline.com') == 'https://www.houstonroofingonline.com'
    assert find_url(' piedmontmoving.com ') == 'https://piedmontmoving.com'
    # the URL sits inside other text
    assert find_url('Acme Roofing - acmeroofing.com - Dallas TX') == 'https://acmeroofing.com'
    assert find_url('Joe Backyard Phoenix https://joesbackyard.com/about, call first') == (
        'https://joesbackyard.com/about'
    )
    assert find_url('Acme (www.acme.org).') == 'https://www.acme.org'
    assert find_url('Visit https://acme.com.') == 'https://acme.com'
    assert find_url('a.com and b.com') == 'https://a.com'  # first one wins
    # no URL: company names, e-mail addresses, look-alikes, bare IPs
    assert find_url('Acme Roofing & Construction — Dallas TX') is None
    assert find_url('Contact joe@gmail.com about Acme Roofing') is None
    assert find_url('Mr.Smith Roofing St.Louis MO') is None
    assert find_url('127.0.0.1') is None


def test_key_links():
    html = ''.join(
        f'<a href="{h}">x</a>'
        for h in [
            '/pricing',
            '/blog/post',
            '/contact',
            'https://other.com/about',  # different site
            '/services?utm=1',
            'mailto:a@b.com',
            '/about-us#team',
            '/services',  # duplicate once the query is dropped
        ]
    )
    # www vs bare domain is the same site; ranked about > services > pricing
    assert _key_links(html, 'https://www.x.com/') == [
        'https://www.x.com/about-us',
        'https://www.x.com/services',
        'https://www.x.com/pricing',
    ]


def test_clean():
    seen: set[str] = set()
    text = _clean(PAGE, seen)
    assert 'temperature controlled warehouses' in text
    for junk in ('cookies', 'Privacy policy', 'Contact'):
        assert junk not in text, junk
    assert _clean(PAGE, seen) == ''  # the same lines on a second page are not repeated


def test_ssrf_guard():
    """Goes through the real client, so it also proves the IP-pinning backend is wired in."""

    async def blocked(url: str) -> bool:
        async with _client() as client:
            try:
                await client.get(url)
            except httpx.ConnectError as e:
                return 'blocked non-public address' in str(e)  # ours, not "connection refused"
        return False

    # loopback and cloud-metadata IP literals, plus a *name* that resolves to loopback
    for bad in ('http://127.0.0.1:9/', 'http://169.254.169.254/', 'http://[::1]:9/', 'http://localhost:9/'):
        assert asyncio.run(blocked(bad)), f'{bad} was not blocked'


async def _endless():  # a body that never ends
    while True:
        yield b'x' * 65536


async def _drip():  # one byte at a time, never finishing: httpx's per-read timeout never fires
    while True:
        await asyncio.sleep(0.2)
        yield b'x'


def _fetch_mock(body) -> tuple[str, str] | None:
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, headers={'content-type': 'text/html'}, content=body())
    )

    async def run():
        async with httpx.AsyncClient(transport=transport) as client:
            return await asyncio.wait_for(_get(client, 'http://example.com/'), 5)  # 5 s: fail, don't hang

    return asyncio.run(run())


def test_get_is_bounded():
    url, html = _fetch_mock(_endless)
    assert url == 'http://example.com/' and len(html) == scraper.MAX_BYTES  # stops at the cap
    original, scraper.FETCH_TIMEOUT = scraper.FETCH_TIMEOUT, 0.5
    try:
        assert _fetch_mock(_drip) is None  # the slow drip hits the total deadline
    finally:
        scraper.FETCH_TIMEOUT = original


if __name__ == '__main__':
    test_find_url()
    test_key_links()
    test_clean()
    test_ssrf_guard()
    test_get_is_bounded()
    print('ok')
