import io

from PIL import Image
from src.link_preview import THUMBNAIL_WIDTH, _shrink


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
