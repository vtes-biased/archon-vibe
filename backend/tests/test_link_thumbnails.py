import io

import pytest
from aiohttp import ClientSession, web
from PIL import Image
from src.link_preview import THUMBNAIL_WIDTH, _read_page, _shrink


def test_a_fetched_image_is_reencoded_small():
    source = io.BytesIO()
    Image.new("RGB", (1200, 630), "crimson").save(source, "PNG")
    out = _shrink(source.getvalue())
    assert out is not None
    with Image.open(io.BytesIO(out)) as image:
        assert image.format == "WEBP"
        assert image.width == THUMBNAIL_WIDTH


def test_what_is_not_an_image_is_dropped():
    assert _shrink(b"<svg xmlns='http://www.w3.org/2000/svg'/>") is None
    assert _shrink(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64) is None


@pytest.mark.asyncio
async def test_a_preview_declared_deep_in_a_long_page_is_found():
    html = (
        "<html><head><script>" + "x" * 900_000 + "</script>"
        "</head><body><title>VTES Official – YouTube</title>"
        '<meta property="og:image" content="/banner.png">'
    )

    async def page(_):
        return web.Response(text=html, content_type="text/html")

    app = web.Application()
    app.router.add_get("/", page)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = runner.addresses[0][1]
    try:
        async with ClientSession() as session:
            async with session.get(f"http://127.0.0.1:{port}/") as response:
                parsed = await _read_page(response)
    finally:
        await runner.cleanup()
    assert parsed.og_image == "/banner.png"
    assert parsed.best() == "VTES Official – YouTube"
