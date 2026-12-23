"""Chapters packed for e-ink readers: greyscale pages sized to the screen, in one CBZ.

An old e-reader (a Kindle 4 has 600x800 pixels, 16 greys and little memory) is slow at
scaling and colour conversion and pays for every byte over Wi-Fi. So the work is done here,
once: each page is turned grey, rotated when it is a two-page spread, fitted to the screen
and sharpened a little, then packed with a ComicInfo.xml that readers such as KOReader
understand.
"""

import io
import zipfile
from dataclasses import dataclass
from xml.sax.saxutils import escape

from PIL import Image, ImageFilter, ImageOps

# Screens we size for. Below this nothing is legible; above it the reader can scale itself.
MIN_SIDE = 300
MAX_SIDE = 2000
# A page twice as wide as it is tall (with some slack) is a spread drawn across two pages.
SPREAD_RATIO = 1.1
# A page this many times taller than wide is a long strip (manhwa, manhua), not one page.
TALL_RATIO = 2.5
# Strip pieces share this fraction of the screen height, so no line of text is cut in two.
STRIP_OVERLAP = 0.08
# Narrower pictures (banners, spacers) are fitted whole like any page, and no strip may make more
# pieces than this: a bound on the memory one page can take.
MIN_STRIP_WIDTH = 200
MAX_STRIP_PIECES = 200
# Upscaling past this only blurs: small scans stay a little small.
MAX_UPSCALE = 2.0
JPEG_QUALITY = 85
# Decompression bombs: a page bigger than this many pixels is refused, not decoded.
MAX_PIXELS = 20_000_000


class BadPage(ValueError):
    """The source sent something that isn't a picture we can read."""


@dataclass(frozen=True)
class Screen:
    width: int
    height: int
    # Turn spreads sideways so they fill a portrait screen instead of shrinking to a strip.
    rotate_spreads: bool = True


def eink_page(data: bytes, screen: Screen) -> list[bytes]:
    """One source page as greyscale JPEGs that fit `screen`: one picture, or for a long vertical
    strip several screen-high pieces, fitted to the screen width, that overlap a little."""
    try:
        with Image.open(io.BytesIO(data)) as opened:
            if opened.width * opened.height > MAX_PIXELS:
                raise BadPage("page is too large")
            if opened.format == "JPEG":
                # Decode straight to grey at a fraction of the size: far less memory and time.
                side = max(screen.width, screen.height)
                opened.draft("L", (side, side))
            opened.load()
            image = ImageOps.exif_transpose(opened)
    except (OSError, Image.DecompressionBombError, SyntaxError) as exc:
        raise BadPage(str(exc)) from exc
    if image.mode in ("RGBA", "LA", "P"):
        # Transparent parts are paper, not black.
        rgba = image.convert("RGBA")
        paper = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        image = Image.alpha_composite(paper, rgba)
    grey = image.convert("L")
    portrait = screen.height >= screen.width
    if portrait and grey.width >= MIN_STRIP_WIDTH and grey.height > grey.width * TALL_RATIO:
        return [_jpeg(piece) for piece in _strip_pieces(grey, screen)]
    if screen.rotate_spreads and portrait and grey.width > grey.height * SPREAD_RATIO:
        # Manga reads right to left, so the right page comes out on top.
        grey = grey.rotate(90, expand=True)
    scale = min(screen.width / grey.width, screen.height / grey.height, MAX_UPSCALE)
    size = (max(1, round(grey.width * scale)), max(1, round(grey.height * scale)))
    if size != grey.size:
        grey = grey.resize(size, Image.Resampling.LANCZOS)
    if scale < 1:
        # Shrinking softens line art; e-ink softens it again.
        grey = grey.filter(ImageFilter.UnsharpMask(radius=1, percent=60, threshold=2))
    return [_jpeg(grey)]


def _jpeg(grey: Image.Image) -> bytes:
    out = io.BytesIO()
    grey.save(out, "JPEG", quality=JPEG_QUALITY, optimize=True)
    return out.getvalue()


def _strip_pieces(grey: Image.Image, screen: Screen) -> list[Image.Image]:
    """A tall strip fitted to the screen width and cut into screen-high pieces, top to bottom."""
    scale = min(screen.width / grey.width, MAX_UPSCALE)
    size = (max(1, round(grey.width * scale)), max(1, round(grey.height * scale)))
    if size[1] > MAX_STRIP_PIECES * screen.height:
        raise BadPage("strip is too long")
    if size != grey.size:
        grey = grey.resize(size, Image.Resampling.LANCZOS)
    if scale < 1:
        grey = grey.filter(ImageFilter.UnsharpMask(radius=1, percent=60, threshold=2))
    step = max(1, screen.height - round(screen.height * STRIP_OVERLAP))
    last = max(0, grey.height - screen.height)
    # The last piece is flush with the bottom, so it is always a full screen, never a sliver.
    tops = [*range(0, last, step), last]
    return [grey.crop((0, top, grey.width, min(top + screen.height, grey.height))) for top in tops]


@dataclass(frozen=True)
class ChapterInfo:
    series: str
    number: str
    title: str | None
    lang: str
    pages: int
    # Right-to-left manga (not manhwa or manhua, which read left to right or as a strip).
    right_to_left: bool


def comic_info(info: ChapterInfo) -> str:
    """ComicInfo.xml (the Anansi schema most comic readers read)."""
    fields = [
        ("Series", info.series),
        ("Number", info.number),
        ("Title", info.title or ""),
        ("LanguageISO", info.lang.split("-")[0]),
        ("PageCount", str(info.pages)),
        ("Manga", "YesAndRightToLeft" if info.right_to_left else "No"),
        ("BlackAndWhite", "Yes"),
    ]
    body = "".join(f"  <{k}>{escape(v)}</{k}>\n" for k, v in fields if v)
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<ComicInfo xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">\n'
        f"{body}</ComicInfo>\n"
    )


def pack_cbz(pages: list[bytes], info: ChapterInfo) -> bytes:
    """The pages in order, as 001.jpg, 002.jpg... JPEGs don't compress further: stored."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as archive:
        width = max(3, len(str(len(pages))))
        for n, page in enumerate(pages, 1):
            archive.writestr(f"{n:0{width}d}.jpg", page)
        archive.writestr("ComicInfo.xml", comic_info(info), zipfile.ZIP_DEFLATED)
    return out.getvalue()
