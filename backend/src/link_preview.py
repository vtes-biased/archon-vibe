"""Read a member-supplied URL's title and preview image, and whether it still
answers, for its community link.

The only place the server fetches an address a user typed, so every guard against
pointing it at our own network, and against the image it serves, lives here.
"""

import asyncio
import io
import ipaddress
import re
import socket
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import aiohttp
from aiohttp.abc import AbstractResolver, ResolveResult
from aiohttp.resolver import ThreadedResolver
from PIL import Image

MAX_REDIRECTS = 3
MAX_PAGE_BYTES = 2 * 1024 * 1024
TIMEOUT_S = 5.0
CHECK_TIMEOUT_S = 15.0
RETRY_AFTER_S = 10.0
MAX_TITLE = 200
MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_IMAGE_PIXELS = 25_000_000
THUMBNAIL_WIDTH = 480
IMAGE_FORMATS = ("JPEG", "PNG", "WEBP", "GIF")


class LinkPreviewError(Exception):
    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


_DISCORD_INVITE = re.compile(r"^join the (.+?) discord server!?$", re.IGNORECASE)
_SEPARATOR = re.compile(r"\s+[-|–—·]\s+")
_FILLER = {
    "discord",
    "facebook",
    "instagram",
    "youtube",
    "x",
    "twitter",
    "reddit",
    "twitch",
    "spotify",
    "telegram",
    "whatsapp",
    "bluesky",
    "linktree",
    "home",
    "homepage",
    "index page",
    "accueil",
    "inicio",
    "startseite",
    "zum boardindex",
    "group chat that’s all fun & games",
    "group chat that's all fun & games",
}


def tidy_title(title: str | None) -> str | None:
    if not title:
        return None
    if match := _DISCORD_INVITE.match(title.strip()):
        return match.group(1)
    kept = [p for p in _SEPARATOR.split(title.strip()) if p.casefold() not in _FILLER]
    return " – ".join(kept) or None


class _PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.og_title: str | None = None
        self.title: str | None = None
        self.og_image: str | None = None
        self.twitter_image: str | None = None
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "title":
            self._in_title = True
            return
        if tag != "meta":
            return
        a = {k.lower(): (v or "") for k, v in attrs}
        name = (a.get("property") or a.get("name") or "").lower()
        content = a.get("content", "").strip() or None
        if name == "og:title" and not self.og_title:
            self.og_title = content
        elif name in ("og:image", "og:image:url") and not self.og_image:
            self.og_image = content
        elif name == "twitter:image" and not self.twitter_image:
            self.twitter_image = content

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title and not self.title:
            self.title = data.strip() or None

    def best(self) -> str | None:
        return (self.og_title or self.title or "")[:MAX_TITLE] or None


def _refuse(address: str) -> None:
    ip = ipaddress.ip_address(address)
    if not ip.is_global or ip.is_multicast:
        raise LinkPreviewError("That address is not reachable from the internet")


def _checked_url(url: str) -> str:
    """Reject anything that is not an http(s) address; a literal IP must be
    public, a name is vetted by `_PublicResolver` at connect time."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise LinkPreviewError("Only http and https addresses can be read")
    try:
        _refuse(parsed.hostname)
    except ValueError:
        pass
    return url


class _PublicResolver(AbstractResolver):
    """The addresses aiohttp connects to are the ones vetted here, so a name
    cannot resolve public for a check and private for the connect."""

    def __init__(self) -> None:
        self._inner = ThreadedResolver()

    async def resolve(
        self, host: str, port: int = 0, family: socket.AddressFamily = socket.AF_INET
    ) -> list[ResolveResult]:
        results = await self._inner.resolve(host, port, family)
        for result in results:
            _refuse(result["host"])
        return results

    async def close(self) -> None:
        await self._inner.close()


def _session(timeout: float = TIMEOUT_S) -> aiohttp.ClientSession:
    return aiohttp.ClientSession(
        connector=aiohttp.TCPConnector(resolver=_PublicResolver(), use_dns_cache=False),
        cookie_jar=aiohttp.DummyCookieJar(),
        timeout=aiohttp.ClientTimeout(total=timeout),
        headers={"User-Agent": "ArchonBot/1.0 (+https://archon.vekn.net)"},
    )


@asynccontextmanager
async def _get(
    session: aiohttp.ClientSession, url: str
) -> AsyncIterator[tuple[aiohttp.ClientResponse, str]]:
    for _ in range(MAX_REDIRECTS + 1):
        async with session.get(_checked_url(url), allow_redirects=False) as r:
            if r.status in (301, 302, 303, 307, 308):
                location = r.headers.get("Location")
                if not location:
                    raise LinkPreviewError("Redirect without a destination")
                url = urljoin(url, location)
                continue
            if r.status >= 400:
                raise LinkPreviewError(f"The page answered {r.status}", r.status)
            yield r, url
            return
    raise LinkPreviewError("Too many redirects")


async def _read_page(response: aiohttp.ClientResponse) -> _PageParser:
    data = bytearray()
    async for chunk in response.content.iter_chunked(65536):
        data += chunk
        if len(data) >= MAX_PAGE_BYTES:
            break
    parser = _PageParser()
    # One feed: CPython 3.14 drops what follows a <script> split across feeds.
    parser.feed(data[:MAX_PAGE_BYTES].decode("utf-8", errors="replace"))
    return parser


async def fetch_link_title(url: str) -> str | None:
    """The page's title; ``None`` when it declares none."""
    try:
        async with _session() as session, _get(session, url) as (response, _):
            return (await _read_page(response)).best()
    except (aiohttp.ClientError, TimeoutError, UnicodeError, ValueError) as e:
        raise LinkPreviewError(f"Could not read that page: {e}") from e


_DISCORD_INVITE_URL = re.compile(
    r"^https?://(?:www\.)?(?:discord\.gg|discord(?:app)?\.com/invite)/([\w-]+)",
    re.IGNORECASE,
)
_NO_SUCH_NAME = (socket.EAI_NONAME, socket.EAI_NODATA)


async def probe(session: aiohttp.ClientSession, url: str) -> bool | None:
    """Whether the address is gone: ``None`` when the failure may be passing."""
    if match := _DISCORD_INVITE_URL.match(url):
        url = f"https://discord.com/api/v10/invites/{match.group(1)}"
    try:
        async with _get(session, url):
            return False
    except LinkPreviewError as e:
        if e.status in (404, 410):
            return True
        return None if e.status is not None and e.status >= 500 else False
    except aiohttp.ClientConnectorDNSError as e:
        return True if e.os_error.errno in _NO_SUCH_NAME else None
    except aiohttp.ClientSSLError:
        return False
    except (TimeoutError, aiohttp.ClientOSError, aiohttp.ServerDisconnectedError):
        return None
    except (aiohttp.ClientError, UnicodeError, ValueError):
        return False


async def link_is_gone(url: str) -> bool:
    async with _session(CHECK_TIMEOUT_S) as session:
        gone = await probe(session, url)
        if gone is None:
            await asyncio.sleep(RETRY_AFTER_S)
            gone = await probe(session, url)
    return gone is not False


async def fetch_link_image(url: str) -> bytes | None:
    """The page's preview image as a small WebP; ``None`` when it declares none
    or what it declares is not a usable image."""
    try:
        async with _session() as session:
            async with _get(session, url) as (response, final):
                page = await _read_page(response)
            source = page.og_image or page.twitter_image
            if not source:
                return None
            async with _get(session, urljoin(final, source)) as (response, _):
                if not response.content_type.startswith("image/"):
                    return None
                data = bytearray()
                async for chunk in response.content.iter_chunked(65536):
                    data += chunk
                    if len(data) > MAX_IMAGE_BYTES:
                        return None
    except (aiohttp.ClientError, TimeoutError, UnicodeError, ValueError) as e:
        raise LinkPreviewError(f"Could not read that page: {e}") from e
    return await asyncio.to_thread(_shrink, bytes(data))


def _shrink(data: bytes) -> bytes | None:
    """Decode a stranger's image only once its header passes the format and
    pixel caps, and re-encode it, dropping everything but the pixels."""
    try:
        with Image.open(io.BytesIO(data), formats=IMAGE_FORMATS) as image:
            width, height = image.size
            if width * height > MAX_IMAGE_PIXELS:
                return None
            image.thumbnail((THUMBNAIL_WIDTH, THUMBNAIL_WIDTH * 2))
            out = io.BytesIO()
            image.convert("RGBA" if "A" in image.getbands() else "RGB").save(
                out, "WEBP", quality=70
            )
            return out.getvalue()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return None
