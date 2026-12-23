"""Films and other titles that are only in the local library (no MyAnimeList entry).

They look like any other title to the rest of the API: `details` answers with a payload shaped
like MAL's, built from the library's title.json, and only the `local` source serves them.
"""

import asyncio
from pathlib import Path
from typing import Any

from cachetools import TTLCache

from app import hls
from app.config import get_settings
from app.errors import ApiError
from app.library import POSTER, TITLE_META, is_film_id, read_json, title_dir

CACHE_SECONDS = 60
_cache: TTLCache[str, list[dict]] = TTLCache(maxsize=1, ttl=CACHE_SECONDS)


def _roots() -> list[Path]:
    return [Path(r) for r in get_settings().library_roots]


def _read_films() -> list[dict]:
    found: dict[int, dict] = {}
    for root in _roots():
        try:
            names = [p.name for p in root.iterdir() if p.name.isdigit()]
        except OSError:
            continue
        for name in names:
            anime_id = int(name)
            if anime_id in found or not is_film_id(anime_id):
                continue
            folder = title_dir(root, anime_id, "sub")
            meta = read_json(folder / TITLE_META)
            if isinstance(meta, dict) and meta.get("film") and meta.get("episodes"):
                found[anime_id] = film_node(anime_id, meta)
    return sorted(found.values(), key=lambda n: n["title"].casefold())


def film_node(anime_id: int, meta: dict) -> dict[str, Any]:
    """A MAL-shaped payload for a film. The poster is added per viewer by `with_poster`."""
    year = meta.get("year")
    node: dict[str, Any] = {
        "id": anime_id,
        "title": str(meta.get("title") or anime_id),
        "synopsis": meta.get("synopsis"),
        "media_type": "movie",
        "num_episodes": 1,
        "status": "finished_airing",
        "genres": [],
        "rating": "pg_13",
    }
    if year:
        node["start_season"] = {"year": int(year), "season": "winter"}
        node["start_date"] = f"{int(year)}-01-01"
    return node


async def films() -> list[dict]:
    if "all" not in _cache:
        _cache["all"] = await asyncio.to_thread(_read_films)
    return _cache["all"]


async def film_details(anime_id: int) -> dict:
    for node in await films():
        if node["id"] == anime_id:
            return node
    raise ApiError(404, "anime_not_found", "Anime not found")


def with_poster(node: dict, viewer: hls.Viewer) -> dict:
    """The node with `main_picture` pointing at the poster, through a link signed for `viewer`."""
    for root in _roots():
        poster = title_dir(root, node["id"], "sub") / POSTER
        if poster.is_file():
            link = f"/watch/{hls.signed_link(poster.as_uri(), '', viewer, 'img')}"
            return node | {"main_picture": {"medium": link, "large": link}}
    return node


async def search_films(query: str) -> list[dict]:
    q = query.strip().casefold()
    return [n for n in await films() if q and q in n["title"].casefold()]


def with_poster_if_film(node: dict, viewer: hls.Viewer | None) -> dict:
    """`with_poster` for any title: MyAnimeList titles pass through untouched."""
    if viewer is None or not is_film_id(node["id"]):
        return node
    return with_poster(node, viewer)
