"""Which languages an episode plays in, for the player's Language menu.

The menu lists four choices, Portuguese and English, each subtitled or dubbed, and plays the best
working version of the one picked whatever source has it. To know which choices work, every
enabled source is asked for its subbed and dubbed copy of the episode and each copy is checked
the way playing it would: the master playlist must load, and the first piece of the picture must
come back (a host that lists a file but refuses its segments fails here, not in the player).

What each source offers doesn't depend on who asks, so the offers are kept in the shared cache,
one entry per source: half an hour when it answered fully, two minutes when it failed or its video
couldn't be checked, seconds while its pt-BR subtitles are still being looked up. A slow source is
asked again on its own, without the others. Only one check of an episode runs at a time, and each
source gets at most a couple of requests at once from these checks, so opening a title doesn't
fire a burst at every site.

Which offer wins a choice does depend on the viewer (soft subtitles first, a quality limit), so
that is worked out per request from the cached offers with the same ranking as playback.
"""

import asyncio
import logging
from collections import defaultdict
from dataclasses import dataclass, replace
from typing import Literal

from app.choose import probe_offer
from app.extsubs import noting_pending
from app.probes import StreamProbes
from app.ranking import ORIGINAL, Lang, Offer, Prefs, rank
from app.sharedcache import SharedCache
from app.singleflight import SingleFlight
from app.sources.base import VideoSource

log = logging.getLogger(__name__)

Language = Literal["pt", "en"]
State = Literal["ready", "unverified", "none"]

# The menu, in the order it shows them.
CHOICES: tuple[tuple[Language, Lang], ...] = (
    ("pt", "sub"),
    ("pt", "dub"),
    ("en", "sub"),
    ("en", "dub"),
)
# How long a source's complete answer is kept, one that failed or couldn't be checked, and one
# still missing the pt-BR subtitles being looked up.
OFFERS_TTL = 1800
PARTIAL_TTL = 120
LOOKING_TTL = 15
# The longest a check waits for slow sources; what hasn't answered by then counts as failed.
CHECK_DEADLINE = 12.0
# Requests at once to one source from these checks.
PER_SOURCE = 2
# Versioned: a change to what is stored gets a new name, so old entries are never misread.
NAMESPACE = "episode-offers-v3"


@dataclass(frozen=True)
class Choice:
    language: Language
    kind: Lang
    state: State
    # The version that plays it, when there is one.
    source: str | None = None
    lang: Lang | None = None
    resolution: int | None = None


@dataclass(frozen=True)
class Menu:
    choices: list[Choice]
    # Some source hadn't fully answered, so asking again soon may find more.
    partial: bool


def _encode(offer: Offer) -> dict:
    return {
        "source": offer.source,
        "lang": offer.lang,
        "audio": sorted(offer.audio),
        "original_audio": offer.original_audio,
        "soft_subs": sorted(offer.soft_subs),
        "hard_sub": offer.hard_sub,
        "resolution": offer.resolution,
        "verified": offer.verified,
        "machine_translated": offer.machine_translated,
    }


def _decode(data: dict, order: int) -> Offer:
    return Offer(
        source=data["source"],
        lang=data["lang"],
        order=order,
        audio=frozenset(data["audio"]),
        original_audio=data["original_audio"],
        soft_subs=frozenset(data["soft_subs"]),
        hard_sub=data["hard_sub"],
        resolution=data["resolution"],
        verified=data["verified"],
        machine_translated=data["machine_translated"],
    )


def fits(offer: Offer, language: str, kind: Lang) -> bool:
    """Whether this version is the choice: a dub speaks the language; a subtitled copy keeps the
    original audio and shows that language, switchable or burned in. Among those that fit, the
    ranking puts a switchable track first whatever its quality, then the sharper picture."""
    # Machine-translated subtitles are never offered (kafka turned them down).
    if offer.machine_translated and kind == "sub":
        return False
    if kind == "dub":
        return language in offer.audio
    return offer.original_audio and (language in offer.soft_subs or offer.hard_sub == language)


def choose(offers: list[Offer], prefs: Prefs) -> list[Choice]:
    """The best version of every menu choice for this viewer."""
    found: list[Choice] = []
    for language, kind in CHOICES:
        wants = (
            replace(prefs, audio=language, subtitle="off")
            if kind == "dub"
            else replace(prefs, audio=ORIGINAL, subtitle=language)
        )
        ranked = rank([o for o in offers if fits(o, language, kind)], wants)
        if not ranked:
            found.append(Choice(language, kind, "none"))
            continue
        best = ranked[0]
        state: State = "ready" if best.verified else "unverified"
        found.append(Choice(language, kind, state, best.source, best.lang, best.resolution))
    return found


class LanguageChecks:
    def __init__(self, cache: SharedCache) -> None:
        self._cache = cache
        self._gates: defaultdict[str, asyncio.Semaphore] = defaultdict(
            lambda: asyncio.Semaphore(PER_SOURCE)
        )
        self._flights: SingleFlight[tuple[int, int], dict[str, dict]] = SingleFlight()

    async def menu(
        self,
        sources: dict[str, VideoSource],
        probes: StreamProbes,
        anime: dict,
        episode: int,
        prefs: Prefs,
    ) -> Menu:
        """The best version of every choice for this viewer. A source disabled since it was
        cached is left out; the rest take their current order."""
        key = (int(anime["id"]), episode)
        answers = await self._flights.run(
            key, lambda: self._answers(sources, probes, anime, episode)
        )
        known = [(order, answers[name]) for order, name in enumerate(sources) if name in answers]
        offers = [_decode(o, order) for order, answer in known for o in answer["offers"]]
        return Menu(choose(offers, prefs), any(answer["partial"] for _, answer in known))

    async def _answers(
        self, sources: dict[str, VideoSource], probes: StreamProbes, anime: dict, episode: int
    ) -> dict[str, dict]:
        """What each source offers, asking only those with no answer in the cache."""
        names = list(sources)
        keys = {name: [int(anime["id"]), episode, name] for name in names}
        cached = await asyncio.gather(*(self._cache.get(NAMESPACE, keys[n]) for n in names))
        answers = {name: hit for name, hit in zip(names, cached, strict=True) if hit is not None}
        missing = {name: src for name, src in sources.items() if name not in answers}
        if missing:
            checked = await self._check(missing, probes, anime, episode)
            await asyncio.gather(
                *(
                    self._cache.set(NAMESPACE, keys[name], answer, ttl)
                    for name, (answer, ttl) in checked.items()
                )
            )
            answers |= {name: answer for name, (answer, _) in checked.items()}
        return answers

    async def _check(
        self, sources: dict[str, VideoSource], probes: StreamProbes, anime: dict, episode: int
    ) -> dict[str, tuple[dict, float]]:
        """Asks these sources, and says how long to keep each answer."""
        # Sources whose answer may be different in a minute.
        unsure: set[str] = set()

        async def one(name: str, order: int, lang: Lang) -> Offer | None:
            async with self._gates[name]:
                try:
                    found = await probe_offer(
                        sources[name], name, order, lang, anime, episode, probes
                    )
                except Exception as exc:
                    log.info(
                        "Language check: %s failed for MAL %s ep %s: %r",
                        name,
                        anime.get("id"),
                        episode,
                        exc,
                    )
                    unsure.add(name)
                    return None
                if found is None:
                    return None
                plays = await probes.plays(found.stream)
            if plays is False:
                log.info(
                    "Language check: %s %s for MAL %s ep %s doesn't play",
                    name,
                    lang,
                    anime.get("id"),
                    episode,
                )
                return None
            if plays is None:
                # The host couldn't tell (slow or erroring): offered, but not as one that works.
                unsure.add(name)
                return replace(found.offer, verified=False)
            return found.offer

        # Sources whose pt-BR subtitle lookup is still running: the track may be there on the
        # next check.
        with noting_pending() as looking:
            tasks = {
                asyncio.create_task(one(name, order, lang)): name
                for order, name in enumerate(sources)
                for lang in ("sub", "dub")
            }
        done, late = await asyncio.wait(tasks, timeout=CHECK_DEADLINE)
        for task in late:
            task.cancel()
            unsure.add(tasks[task])
        if late:
            await asyncio.gather(*late, return_exceptions=True)
        offers: dict[str, list[dict]] = {name: [] for name in sources}
        for task, name in tasks.items():
            if task in done and (offer := task.result()) is not None:
                offers[name].append(_encode(offer))
        kept: dict[str, tuple[dict, float]] = {}
        for name in sources:
            # Looking first: it is the one likely to change within seconds.
            ttl = LOOKING_TTL if name in looking else PARTIAL_TTL if name in unsure else OFFERS_TTL
            kept[name] = ({"offers": offers[name], "partial": ttl != OFFERS_TTL}, ttl)
        return kept
