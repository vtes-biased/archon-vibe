"""Community-link preview images, fetched server-side and served from here."""

from litestar import Request, Response, Router, get
from litestar.exceptions import HTTPException
from litestar.params import FromPath

from ..db import get_link_thumbnail


@get("/{key:str}")
async def get_link_thumbnail_endpoint(key: FromPath[str], request: Request) -> Response:
    """A versioned (?v=) URL is immutable; an unversioned one gets a short TTL."""
    result = await get_link_thumbnail(key)
    if not result:
        raise HTTPException(status_code=404, detail="Thumbnail not found")
    data, content_type = result
    cache = (
        "public, max-age=31536000, immutable"
        if request.query_params.get("v")
        else "public, max-age=3600"
    )
    return Response(
        content=data,
        media_type=content_type,
        headers={"Cache-Control": cache, "Content-Length": str(len(data))},
    )


router = Router("/api/link-thumbnails", route_handlers=[get_link_thumbnail_endpoint])
