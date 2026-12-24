"""Films and other titles that are only in the local library (no MyAnimeList entry).

They look like any other title to the rest of the API: `details` answers with a payload shaped
like MAL's, built from the files in the film's library folder, and only the `local` source
serves them. Where those details come from is not decided here: `python -m app.library film`
writes them (see app.library.film_details).
"""

import asyncio
from pathlib import Path
from typing import Any

from cachetools import TTLCache

from app import hls
from app.config import get_settings
from app.errors import ApiError
from app.library import (
    EPISODE_META,
    FILM_BACKDROP,
    FILM_DETAILS,
    FILM_POSTER,
    FILM_STILL,
    OLD_FILM_STILL,
    TITLE_META,
    is_film_id,
    read_json,
    title_dir,
)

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
                found[anime_id] = film_node(anime_id, folder, meta)
    return sorted(found.values(), key=lambda n: n["title"].casefold())


def _texts(value: Any) -> dict[str, str]:
    """Language -> text, from a film.json written by hand: anything else in it is ignored."""
    if not isinstance(value, dict):
        return {}
    return {k: v.strip() for k, v in value.items() if isinstance(v, str) and v.strip()}


def _names(value: Any) -> dict[str, list[str]]:
    if not isinstance(value, dict):
        return {}
    return {
        k: [n.strip() for n in v if isinstance(n, str) and n.strip()]
        for k, v in value.items()
        if isinstance(v, list)
    }


def film_node(anime_id: int, folder: Path, meta: dict) -> dict[str, Any]:
    """A MAL-shaped payload for a film. Its pictures and the viewer's language are added per
    viewer by `for_viewer`, from what is kept under `film_files`."""
    year = meta.get("year")
    details = read_json(folder / FILM_DETAILS)
    details = details if isinstance(details, dict) else {}
    synopses = _texts(details.get("synopsis"))
    if "en" not in synopses and isinstance(meta.get("synopsis"), str):
        synopses["en"] = meta["synopsis"]
    names = _texts(details.get("title"))
    episode = read_json(folder / "1" / EPISODE_META)
    duration = episode.get("duration") if isinstance(episode, dict) else None
    node: dict[str, Any] = {
        "id": anime_id,
        "title": str(meta.get("title") or anime_id),
        "synopsis": synopses.get("en"),
        "media_type": "movie",
        "num_episodes": 1,
        "status": "finished_airing",
        "genres": [],
        "rating": "pg_13",
        "film": {"runtime_seconds": round(duration) if duration else None},
        "film_files": {
            "poster": _picture(folder, FILM_POSTER),
            "backdrop": _picture(folder, FILM_BACKDROP, FILM_STILL, OLD_FILM_STILL),
            "names": names,
            "synopses": synopses,
            "genres": _names(details.get("genres")),
        },
    }
    if year:
        node["start_season"] = {"year": int(year), "season": "winter"}
        node["start_date"] = f"{int(year)}-01-01"
    return node


def _picture(folder: Path, *names: str) -> str | None:
    """The first of these files the film has."""
    return next(((folder / n).as_uri() for n in names if (folder / n).is_file()), None)


async def films() -> list[dict]:
    if "all" not in _cache:
        _cache["all"] = await asyncio.to_thread(_read_films)
    return _cache["all"]


async def film_details(anime_id: int) -> dict:
    for node in await films():
        if node["id"] == anime_id:
            return node
    raise ApiError(404, "anime_not_found", "Anime not found")


def for_viewer(node: dict, viewer: hls.Viewer | None, lang: str = "en") -> dict:
    """The film as `viewer` sees it: pictures through links signed for them, and the synopsis,
    genres and local name in their language (English when there is no other). Titles from
    MyAnimeList pass through untouched."""
    files = node.get("film_files")
    if files is None:
        return node

    def link(uri: str | None) -> str | None:
        if uri is None or viewer is None:
            return None
        return f"/watch/{hls.signed_link(uri, '', viewer, 'img')}"

    poster = link(files["poster"])
    synopses, genres = files["synopses"], files["genres"]
    synopsis_lang = next((c for c in (lang, "en", "pt") if c in synopses), None)
    local_name = files["names"].get(lang)
    return {k: v for k, v in node.items() if k != "film_files"} | {
        "main_picture": {"medium": poster, "large": poster} if poster else None,
        "synopsis": synopses.get(synopsis_lang),
        "synopsis_lang": synopsis_lang,
        "film": node["film"]
        | {
            "backdrop": link(files["backdrop"]),
            "genres": genres.get(lang) or genres.get("en") or [],
            "local_title": local_name if local_name != node["title"] else None,
        },
    }


async def search_films(query: str) -> list[dict]:
    """Films whose name, in any language, contains the query."""
    q = query.strip().casefold()
    return [
        n
        for n in await films()
        if q
        and any(q in name.casefold() for name in (n["title"], *n["film_files"]["names"].values()))
    ]
