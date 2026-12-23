import logging
from pathlib import Path

from app.config import get_settings
from app.library import is_film_id
from app.sources.base import VideoSource

log = logging.getLogger(__name__)

# Sources that no longer exist. Skipped with a warning so an old VIDEO_SOURCES still boots.
RETIRED = {"allanime"}


def load_sources(names: list[str]) -> dict[str, VideoSource]:
    """Build the enabled sources. Imports are lazy so a public deployment never loads
    (or needs installed) a private source."""
    sources: dict[str, VideoSource] = {}
    for name in names:
        if name in RETIRED:
            log.warning("Video source %r was removed; drop it from VIDEO_SOURCES", name)
        elif name == "zoko":
            from app.sources.zoko import ZokoSource

            sources[name] = ZokoSource()
        elif name == "animesdigital":
            from app.sources.animesdigital import AnimesDigitalSource

            sources[name] = AnimesDigitalSource()
        elif name == "animedrive":
            from app.sources.animedrive import AnimeDriveSource

            sources[name] = AnimeDriveSource()
        elif name == "animesonlinecc":
            from app.sources.animesonlinecc import AnimesOnlineCCSource

            sources[name] = AnimesOnlineCCSource()
        elif name == "animefire":
            from app.sources.animefire import AnimeFireSource

            sources[name] = AnimeFireSource()
        elif name == "kaa":
            from app.sources.kaa import KaaSource

            sources[name] = KaaSource()
        elif name == "anizone":
            from app.sources.anizone import AniZoneSource

            sources[name] = AniZoneSource()
        elif name == "uniquestream":
            from app.sources.uniquestream import UniqueStreamSource

            sources[name] = UniqueStreamSource()
        elif name == "freak":
            from app.sources.freak import FreakSource

            sources[name] = FreakSource()
        elif name == "animesbiz":
            from app.sources.animesbiz import AnimesBizSource

            sources[name] = AnimesBizSource()
        elif name == "local":
            from app.sources.local import LocalSource

            roots = get_settings().library_roots
            if not roots:
                raise ValueError("The local video source needs LOCAL_LIBRARY_DIRS")
            sources[name] = LocalSource([Path(r) for r in roots])
        else:
            raise ValueError(f"Unknown video source: {name}")
    return sources


def without_films(sources: dict[str, VideoSource]) -> dict[str, VideoSource]:
    """Films from the local library exist nowhere else: keep the other sources from searching
    for them."""
    return {n: src if n == "local" else SkipFilms(src) for n, src in sources.items()}


class SkipFilms:
    """Wraps a source that can't have a title that is only in the local library."""

    def __init__(self, source: VideoSource):
        self._source = source
        self.name = source.name

    def __getattr__(self, attr: str):
        return getattr(self._source, attr)

    async def episodes(self, anime: dict, lang):
        return None if is_film_id(anime["id"]) else await self._source.episodes(anime, lang)

    async def stream(self, anime: dict, episode: int, lang):
        return None if is_film_id(anime["id"]) else await self._source.stream(anime, episode, lang)
