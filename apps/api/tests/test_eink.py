"""Chapters packed for e-ink readers: greyscale pages fitted to the screen, in a CBZ."""

import asyncio
import io
import zipfile

import httpx
import pytest
import respx
from PIL import Image

from app.main import app as fastapi_app
from app.manga import eink
from tests.conftest import make_user
from tests.test_hls import public_dns  # noqa: F401
from tests.test_manga import FakeSource, mock_details

KINDLE = eink.Screen(600, 800)


def picture(size, mode="RGB", colour=(200, 40, 40), fmt="JPEG") -> bytes:
    out = io.BytesIO()
    Image.new(mode, size, colour).save(out, fmt)
    return out.getvalue()


def opened(data: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(data))
    image.load()
    return image


def test_a_page_becomes_a_grey_jpeg_that_fits_the_screen():
    page = opened(eink.eink_page(picture((1600, 2400)), KINDLE))
    assert page.format == "JPEG" and page.mode == "L"
    assert page.width <= 600 and page.height <= 800
    assert page.height == 800  # the tall side fills the screen


def test_a_spread_is_turned_to_fill_a_portrait_screen_unless_asked_not_to():
    spread = picture((2400, 1600))
    turned = opened(eink.eink_page(spread, KINDLE))
    assert turned.height > turned.width and turned.height == 800
    kept = opened(eink.eink_page(spread, eink.Screen(600, 800, rotate_spreads=False)))
    assert kept.width == 600 and kept.width > kept.height


def test_transparency_is_paper_and_small_scans_grow_only_so_far():
    clear = picture((100, 150), "RGBA", (0, 0, 0, 0), "PNG")
    page = opened(eink.eink_page(clear, KINDLE))
    corner = page.getpixel((50, 50))
    assert isinstance(corner, int) and corner > 240  # white, not black
    assert page.size == (200, 300)  # at most twice as big


def test_a_large_jpeg_is_decoded_small_and_a_huge_page_is_refused():
    page = opened(eink.eink_page(picture((3000, 4500)), KINDLE))
    assert page.size == (533, 800) and page.mode == "L"
    with pytest.raises(eink.BadPage):
        eink.eink_page(picture((5000, 5000), fmt="PNG"), KINDLE)


def test_what_is_not_a_picture_is_refused():
    with pytest.raises(eink.BadPage):
        eink.eink_page(b"<html>not found</html>", KINDLE)


def test_the_cbz_keeps_page_order_and_describes_the_chapter():
    info = eink.ChapterInfo("Tom & Jerry", "12.5", "<Fin>", "pt-br", 2, right_to_left=True)
    with zipfile.ZipFile(io.BytesIO(eink.pack_cbz([b"a", b"b"], info))) as archive:
        assert archive.namelist() == ["001.jpg", "002.jpg", "ComicInfo.xml"]
        assert archive.read("002.jpg") == b"b"
        xml = archive.read("ComicInfo.xml").decode()
    assert "<Series>Tom &amp; Jerry</Series>" in xml and "<Title>&lt;Fin&gt;</Title>" in xml
    assert "<LanguageISO>pt</LanguageISO>" in xml and "YesAndRightToLeft" in xml


@respx.mock
async def test_a_chapter_is_served_as_an_eink_cbz_to_its_reader(client, session, tmp_path):
    from app.routers.manga import new_page_cache

    fastapi_app.state.manga_sources = {"fake": FakeSource()}
    fastapi_app.state.page_cache = new_page_cache(str(tmp_path), 10)
    _, headers = await make_user(session, "kafka")
    mock_details(1)
    first = respx.get("https://pages.example/1.jpg").mock(
        return_value=httpx.Response(
            200, content=picture((1000, 1500)), headers={"content-type": "image/jpeg"}
        )
    )
    respx.get("https://pages.example/2.jpg").mock(
        return_value=httpx.Response(
            200, content=picture((1800, 1200), fmt="PNG"), headers={"content-type": "image/png"}
        )
    )
    url = "/manga/1/read/fake/c1/eink.cbz"

    r = await client.get(url, params={"lang": "en"}, headers=headers)
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/vnd.comicbook+zip"
    assert 'filename="1-1.cbz"' in r.headers["content-disposition"]
    with zipfile.ZipFile(io.BytesIO(r.content)) as archive:
        assert archive.namelist() == ["001.jpg", "002.jpg", "ComicInfo.xml"]
        one, two = (opened(archive.read(n)) for n in ("001.jpg", "002.jpg"))
        xml = archive.read("ComicInfo.xml").decode()
    assert one.mode == "L" and one.size == (533, 800)
    assert two.height > two.width  # the spread was turned
    assert "<Series>Book 1</Series>" in xml and "<Number>1</Number>" in xml
    assert "<Title>One</Title>" in xml and "YesAndRightToLeft" in xml

    # Another screen size; the pages come from the disk cache this time.
    r = await client.get(url, params={"width": 1072, "height": 1448}, headers=headers)
    assert r.status_code == 200 and first.call_count == 1
    with zipfile.ZipFile(io.BytesIO(r.content)) as archive:
        assert opened(archive.read("001.jpg")).height == 1448


@respx.mock
async def test_eink_chapters_need_a_reader_a_sane_screen_and_a_real_chapter(
    client, session, tmp_path
):
    from app.routers.manga import new_page_cache

    fastapi_app.state.manga_sources = {"fake": FakeSource()}
    fastapi_app.state.page_cache = new_page_cache(str(tmp_path), 10)
    _, headers = await make_user(session, "kafka")
    mock_details(1)
    mock_details(2)
    url = "/manga/1/read/fake/c1/eink.cbz"

    assert (await client.get(url)).status_code == 401
    assert (await client.get(url, params={"width": 10}, headers=headers)).status_code == 422
    assert (await client.get(url, params={"height": 9000}, headers=headers)).status_code == 422
    gone = "/manga/1/read/fake/gone/eink.cbz"
    assert (await client.get(gone, headers=headers)).status_code == 404
    # A chapter of another title is not served under this one.
    other = "/manga/2/read/fake/c1/eink.cbz"
    assert (await client.get(other, headers=headers)).status_code == 404
    assert (await client.get("/manga/1/read/nope/c1/eink.cbz", headers=headers)).status_code == 404
    # A host that sends a broken picture (or none) fails the chapter instead of packing junk.
    respx.get("https://pages.example/1.jpg").mock(
        return_value=httpx.Response(200, content=b"junk", headers={"content-type": "image/jpeg"})
    )
    respx.get("https://pages.example/2.jpg").mock(
        return_value=httpx.Response(200, content=b"<html>", headers={"content-type": "text/html"})
    )
    assert (await client.get(url, headers=headers)).status_code == 502


@respx.mock
async def test_only_a_few_chapters_are_packed_at_once(client, session, tmp_path, monkeypatch):
    from app.routers import manga as manga_router

    fastapi_app.state.manga_sources = {"fake": FakeSource()}
    fastapi_app.state.page_cache = manga_router.new_page_cache(str(tmp_path), 10)
    slots = fastapi_app.state.eink_slots = asyncio.Semaphore(1)
    monkeypatch.setattr(manga_router, "EINK_WAIT", 0.05)
    _, headers = await make_user(session, "kafka")
    mock_details(1)
    for n in (1, 2):
        respx.get(f"https://pages.example/{n}.jpg").mock(
            return_value=httpx.Response(
                200, content=picture((600, 800)), headers={"content-type": "image/jpeg"}
            )
        )
    url = "/manga/1/read/fake/c1/eink.cbz"
    try:
        await slots.acquire()  # another chapter is being packed
        r = await client.get(url, headers=headers)
        assert r.status_code == 503 and r.headers["retry-after"] == "30"
        slots.release()
        assert (await client.get(url, headers=headers)).status_code == 200
        assert (await client.get(url, headers=headers)).status_code == 200  # the slot came back
    finally:
        del fastapi_app.state.eink_slots
