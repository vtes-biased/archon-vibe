import pytest
from aiohttp import ClientSession, web
from src.link_preview import probe


@pytest.mark.asyncio
async def test_only_a_definitive_answer_is_gone():
    """404, 410 and a redirect to one are gone, a 5xx may be passing, and
    anything else — a login wall's 403 among them — counts as answering."""

    async def answer(request: web.Request) -> web.Response:
        status = int(request.match_info["status"])
        if status == 302:
            raise web.HTTPFound("/410")
        return web.Response(status=status)

    app = web.Application()
    app.router.add_get("/{status}", answer)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = runner.addresses[0][1]
    try:
        async with ClientSession() as session:
            verdicts = {
                status: await probe(session, f"http://localhost:{port}/{status}")
                for status in (200, 302, 403, 404, 410, 429, 503)
            }
    finally:
        await runner.cleanup()
    assert verdicts == {
        200: False,
        302: True,
        403: False,
        404: True,
        410: True,
        429: False,
        503: None,
    }
