"""The converted local library: how `python -m app.library ingest` lays it out on disk, and
how the `local` video source reads it back.

    <root>/<mal id>/<sub|dub>/title.json            name, finished episodes, thumbnails
    <root>/<mal id>/<sub|dub>/fonts/                 fonts embedded in the original files
    <root>/<mal id>/<sub|dub>/fonts.json             font name (lower case) -> file in fonts/
    <root>/<mal id>/<sub|dub>/<episode>/master.m3u8  HLS master, one variant per folder
    <root>/<mal id>/<sub|dub>/<episode>/episode.json subtitles, skips; written last

An episode folder only counts once its episode.json exists, so a conversion that was cut off
never shows up as playable. title.json lists the finished episodes, rewritten after each one,
so listing a title is one small read even when the library sits on a network share. A library
can span several folders (see LOCAL_LIBRARY_DIRS); a title lives in one of them.
"""

import hashlib
import json
from pathlib import Path
from typing import Any

TITLE_META = "title.json"
EPISODE_META = "episode.json"
MASTER = "master.m3u8"
FONTS_DIR = "fonts"
FONT_INDEX = "fonts.json"
THUMBNAIL = "thumb.jpg"
# A film's own files, next to its title.json. All are optional: see app.library.film_details.
FILM_DETAILS = "film.json"  # synopsis, genres and other names, per language
FILM_POSTER = "cover.jpg"  # the real poster, 2:3
FILM_BACKDROP = "backdrop.jpg"  # a wide picture chosen for the film
FILM_STILL = "still.jpg"  # a frame of the film, the wide picture until there is a backdrop
OLD_FILM_STILL = "poster.jpg"  # the frame films converted before still.jpg have

# Films and other titles that aren't on MyAnimeList get ids from this range, which MAL never
# reaches and which still fits the database's int columns. They live in the library like any
# other title (<root>/<id>/sub), with a few details in title.json and the files above.
FILM_ID_BASE = 2_000_000_000
FILM_ID_SPAN = 100_000_000


def is_film_id(anime_id: int) -> bool:
    return FILM_ID_BASE <= anime_id < FILM_ID_BASE + FILM_ID_SPAN


def film_id(title: str) -> int:
    """A stable id for a film, from its title, so converting it again lands in the same folder."""
    digest = hashlib.sha1(title.strip().casefold().encode()).digest()
    return FILM_ID_BASE + int.from_bytes(digest[:4], "big") % FILM_ID_SPAN


def film_meta(manifest: Any) -> dict[str, Any]:
    if not manifest.film:
        return {}
    return {"film": True, "year": manifest.year or None, "synopsis": manifest.synopsis or None}


def title_dir(root: Path, mal_id: int, lang: str) -> Path:
    return root / str(mal_id) / lang


def read_json(path: Path) -> Any:
    """The parsed file, or None when it is missing or unreadable."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def finished_episodes(title: Path) -> tuple[list[int], list[int]]:
    """Walks a title folder: the episodes whose episode.json exists, and those of them that have
    a thumbnail. Costs a few metadata calls per episode, so the API only does this for titles
    converted before title.json held the list."""
    try:
        names = [p.name for p in title.iterdir() if p.name.isdigit()]
    except OSError:
        return [], []
    done = sorted(int(n) for n in names if (title / n / EPISODE_META).is_file())
    return done, [ep for ep in done if (title / str(ep) / THUMBNAIL).is_file()]


def write_title(title: Path, name: str, extra: dict[str, Any] | None = None) -> None:
    """(Re)writes title.json from what is on disk. Written under a temporary name and renamed,
    so a reader never sees half a file."""
    episodes, thumbnails = finished_episodes(title)
    partial = title / f".{TITLE_META}.partial"
    kept = read_json(title / TITLE_META) or {}
    details = {
        k: v
        for k, v in {
            **{k: kept.get(k) for k in ("film", "year", "synopsis")},
            **(extra or {}),
        }.items()
        if v
    }
    write_json(partial, {"title": name, "episodes": episodes, "thumbnails": thumbnails, **details})
    partial.replace(title / TITLE_META)
