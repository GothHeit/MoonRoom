import asyncio
import gzip
import random
from typing import Any

import httpx
import pytest
import respx

from app import extsubs
from app.extsubs import (
    Cue,
    OpenSubtitles,
    PortugueseSubtitles,
    apply,
    fit,
    lines_lost,
    parse_ass,
    parse_timed,
    to_vtt,
    usable,
    with_portuguese_subtitles,
    without_adverts,
)
from app.main import app as fastapi_app
from app.mal.client import API_BASE
from app.ranking import Prefs
from app.sharedcache import SharedCache
from app.sources.base import EpisodeList, Stream, Subtitle, Traits
from tests.conftest import make_user

ANIME = {
    "id": 31859,
    "title": "Hai to Gensou no Grimgar",
    "alternative_titles": {"en": "Grimgar of Fantasy and Ash", "synonyms": []},
}
ENGLISH_URL = "https://subs.example/ep1-en.vtt"
DOWNLOAD = "https://dl.opensubtitles.org/en/download/src-api/vrf-1/filead/111.gz"


def ts(t: float) -> str:
    ms = round(t * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def times(n: int = 200, seed: int = 1) -> list[float]:
    """Line start times of an episode: irregular gaps, like real dialogue."""
    rng = random.Random(seed)
    t, found = 5.0, []
    for _ in range(n):
        t += rng.uniform(1.2, 9.0)
        found.append(round(t, 3))
    return found


def cues(starts: list[float]) -> list[Cue]:
    return [Cue(s, s + 1.5, f"line {i}") for i, s in enumerate(starts)]


def srt(starts: list[float], extra: str = "") -> str:
    blocks = [f"{i + 1}\n{ts(s)} --> {ts(s + 1.5)}\nFala {i}\n" for i, s in enumerate(starts)]
    return extra + "\n".join(blocks)


def row(**changes) -> dict:
    found = {
        "IDSubtitleFile": "111",
        "MovieName": '"Grimgar, Ashes and Illusions" Whisper, Chant, Prayer, Awaken',
        "SubLanguageID": "pob",
        "SeriesSeason": "1",
        "SeriesEpisode": "1",
        "SubFormat": "srt",
        "SubEncoding": "UTF-8",
        "SubDownloadLink": DOWNLOAD,
        "SubAutoTranslation": "0",
        "SubForeignPartsOnly": "0",
        "SubFromTrusted": "1",
        "SubHearingImpaired": "0",
        "SubSumCD": "1",
        "SubDownloadsCnt": "401",
        "SubTranslator": "AnimaKai",
        "SubAuthorComment": "",
    }
    found.update(changes)
    return found


# --- Reading ---


def test_srt_and_webvtt_cues_lose_markup_and_adverts() -> None:
    text = (
        "1\n00:00:01,000 --> 00:00:02,500\n{\\an8}<font color=red>Olá</font> <i>mundo</i>\n\n"
        "2\n00:00:03.000 --> 00:00:04.000\nTorne-se VIP member em www.OpenSubtitles.org\n\n"
        "3\n01:02.5 --> 01:03.000\nDois\nlinhas\n"
    )
    found = without_adverts(parse_timed(text))
    assert found == [
        Cue(1.0, 2.5, "Olá <i>mundo</i>"),
        Cue(62.5, 63.0, "Dois\nlinhas"),
    ]


def test_dialogue_that_reads_like_a_web_address_is_kept() -> None:
    # Steins;Gate ep 5: "...com a" (Portuguese "with") after an ellipsis looked like ".com".
    text = (
        "1\n00:00:01,000 --> 00:00:02,500\n...com a possibilidade de transferência\n\n"
        "2\n00:00:03,000 --> 00:00:04,000\n-=[ ai.OpenSubtitles.com ]=-\n\n"
        "3\n00:00:05,000 --> 00:00:06,000\nVeja em osdb.link/lm\n\n"
        "4\n00:00:07,000 --> 00:00:08,000\nsite.net\n"
    )
    assert [c.text for c in without_adverts(parse_timed(text))] == [
        "...com a possibilidade de transferência"
    ]


def test_ass_keeps_dialogue_and_drops_songs_signs_and_karaoke() -> None:
    script = """[Script Info]

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:01.50,0:00:03.25,Default,,0,0,0,,{\\i1}Peguei!{\\i0}\\Nsegunda
Dialogue: 0,0:00:02.00,0:00:04.00,OP Romaji,,0,0,0,,{\\k20}ka{\\k30}ze
Dialogue: 0,0:00:02.00,0:00:04.00,Default,,0,0,0,,{\\pos(10,20)}Guilda
Dialogue: 0,0:00:05.00,0:00:06.00,Sign,,0,0,0,,Placa
Dialogue: 0,0:00:07.00,0:00:08.00,EDJP,,0,0,0,,letra
Dialogue: 0,0:00:09.00,0:00:10.00,Default - Top,,0,0,0,,Em cima
"""
    assert parse_ass(script) == [
        Cue(1.5, 3.25, "<i>Peguei!</i>\nsegunda"),
        Cue(9.0, 10.0, "Em cima"),
    ]


def test_webvtt_output_escapes_text_but_keeps_italics() -> None:
    assert to_vtt([Cue(3661.5, 3662.0, "<i>a</i> & <b>b</b> < c")]) == (
        "WEBVTT\n\n01:01:01.500 --> 01:01:02.000\n<i>a</i> &amp; <b>b</b> &lt; c\n"
    )


# --- Fitting ---


def test_a_file_made_for_another_broadcast_is_shifted_onto_the_copy() -> None:
    rng = random.Random(7)
    own = times()
    # The file runs 9 s late, its lines start a little off, and it has some lines of its own.
    theirs = [s + 9.03 + rng.uniform(-0.08, 0.08) for s in own[:180]] + [33.3, 401.7, 802.2]
    placed = fit(cues(theirs), cues(own))
    assert placed is not None
    assert placed.shift == pytest.approx(-9.03, abs=0.05)
    assert len(placed.pieces) == 1
    assert placed.ratio > 0.9
    moved = apply(cues(theirs), placed)
    assert moved[0].start == pytest.approx(own[0], abs=0.1)


def test_a_cut_in_the_middle_is_fitted_in_two_pieces() -> None:
    own = times()
    # The file's copy has 30 s more before line 120 (a recap the copy we play doesn't have).
    theirs = [s - 4.0 for s in own[:120]] + [s + 26.0 for s in own[120:]]
    placed = fit(cues(theirs), cues(own))
    assert placed is not None
    assert [round(shift, 1) for _, shift in placed.pieces] == [4.0, -26.0]
    assert placed.ratio > 0.95
    moved = apply(cues(theirs), placed)
    assert [round(c.start, 2) for c in moved] == [round(s, 2) for s in own]


def test_a_short_cold_open_cut_differently_gets_its_own_piece() -> None:
    # Grimgar ep 3: the 15 lines before the opening sit 0.8 s late, everything after 9.2 s
    # early. A single shift left the cold open 10 s early.
    own = times()
    theirs = [s - 0.8 for s in own[:15]] + [s + 9.17 for s in own[15:]]
    placed = fit(cues(theirs), cues(own))
    assert placed is not None
    assert [round(shift, 1) for _, shift in placed.pieces] == [0.8, -9.2]
    assert placed.ratio == pytest.approx(1.0)
    moved = apply(cues(theirs), placed)
    assert [c.start for c in moved] == pytest.approx(own, abs=0.02)


def test_a_stretch_that_meets_nothing_is_still_shown() -> None:
    own = times()
    # Ten sung lines with no counterpart on the copy's track, in the middle of the file.
    sung = [own[100] + 3.0 + 0.6 * i for i in range(10)]
    theirs = sorted([s + 2.0 for s in own] + sung)
    placed = fit(cues(theirs), cues(own))
    assert placed is not None
    moved = apply(cues(theirs), placed)
    assert len(moved) == len(theirs)
    assert sorted(c.start for c in moved)[100:111] == pytest.approx(
        sorted(theirs)[100:111], abs=2.5
    )


def test_lines_split_differently_are_placed_together_and_kept() -> None:
    # The fan file cuts every third line of the copy's track in three pieces; the later pieces
    # start mid-line and meet no start on the copy's track.
    own = times()
    theirs: list[float] = []
    for i, s in enumerate(own):
        theirs.append(s + 1.0)
        if i % 3 == 0:
            theirs += [s + 1.0 + 0.5, s + 1.0 + 1.0]
    placed = fit(cues(theirs), cues(own))
    assert placed is not None
    assert len(placed.pieces) == 1
    moved = apply(cues(theirs), placed)
    assert len(moved) == len(theirs)
    assert [c.start for c in moved if c.text.startswith("line")] == pytest.approx(
        sorted(t - 1.0 for t in theirs), abs=0.01
    )


def test_one_line_the_copy_splits_in_pieces_still_fits() -> None:
    # The reverse: the copy's track has extra mid-line starts, the file has one line for them.
    own = times()
    extra = sorted(own + [s + 0.9 for s in own[::2]])
    theirs = [s + 1.0 for s in own]
    placed = fit(cues(theirs), cues(extra))
    assert placed is not None
    assert len(apply(cues(theirs), placed)) == len(theirs)


def test_a_line_that_drifts_is_guessed_between_its_neighbours() -> None:
    own = times()
    theirs = [s + 1.0 for s in own]
    # A line timed 4 s late meets nothing: shown at its piece's shift, not left out.
    theirs[50] += 4.0
    placed = fit(cues(theirs), cues(own))
    assert placed is not None
    moved = apply(cues(theirs), placed)
    assert len(moved) == len(theirs)
    assert moved[50].start == pytest.approx(own[50], abs=0.5) or placed.adjust


def test_a_line_that_would_start_before_the_video_is_kept() -> None:
    placed = fit(cues([s + 3.0 for s in times()]), cues(times()))
    assert placed is not None
    first = [Cue(1.0, 2.0, "a"), *cues([s + 3.0 for s in times()])]
    moved = apply(first, placed)
    assert len(moved) == len(first)
    assert min(c.start for c in moved) >= 0


def test_sentences_trailing_into_com_are_not_adverts() -> None:
    kept = [Cue(1, 2, "Vem...com a gente"), Cue(3, 4, "Ela fala.com a mãe depois")]
    assert without_adverts(kept) == kept
    adverts = [Cue(1, 2, "visite site.com"), Cue(3, 4, "Support us www.x.org"), Cue(5, 6, "ok")]
    assert without_adverts(adverts) == [Cue(5, 6, "ok")]


def test_lines_lost_counts_what_is_missing() -> None:
    assert lines_lost(100, 4, 96) == 0
    assert lines_lost(100, 4, 90) == 6
    assert lines_lost(100, 4, 97) == 0


def test_a_scene_timed_a_little_apart_is_kept() -> None:
    # Steins;Gate ep 2: the fan file starts a whole scene's lines 0.25 s ahead of AniZone's.
    # Those lines were left out, and with them the dialogue.
    own = times()
    theirs = (
        [s + 1.0 for s in own[:40]] + [s + 0.72 for s in own[40:50]] + [s + 1.0 for s in own[50:]]
    )
    placed = fit(cues(theirs), cues(own))
    assert placed is not None
    assert len(placed.pieces) == 1
    assert placed.adjust == {} or len(placed.adjust) < 5
    assert len(apply(cues(theirs), placed)) == len(own)


def test_a_file_timed_a_little_apart_throughout_still_fits() -> None:
    # Steins;Gate ep 1 on UniqueStream: whole stretches start 0.3-0.45 s off the copy's track,
    # so too few lines met it closely and the file was cut into wrong pieces or turned down.
    rng = random.Random(5)
    own = times()
    theirs = [
        s + 1.4 + (0.38 if (i // 25) % 2 else 0.0) + rng.uniform(-0.06, 0.06)
        for i, s in enumerate(own)
    ]
    placed = fit(cues(theirs), cues(own))
    assert placed is not None
    assert len(placed.pieces) == 1
    assert placed.adjust == {} or len(placed.adjust) < 5
    assert len(apply(cues(theirs), placed)) == len(own)


def test_a_file_for_another_episode_is_not_offered() -> None:
    assert fit(cues(times(seed=2)), cues(times(seed=3))) is None


def test_a_long_file_for_another_episode_is_not_offered() -> None:
    # A file with many more lines than the copy's track places plenty of them loosely by chance.
    def dense(n: int, gap: tuple[float, float], seed: int) -> list[float]:
        rng = random.Random(seed)
        t, found = 5.0, []
        for _ in range(n):
            t += rng.uniform(*gap)
            found.append(round(t, 3))
        return found

    for seed in range(20):
        theirs = dense(700, (0.3, 3.0), seed)
        own = dense(400, (0.5, 5.25), seed + 100)
        assert fit(cues(theirs), cues(own)) is None


def test_too_few_lines_never_fit() -> None:
    own = times(10)
    assert fit(cues(own), cues(own)) is None


# --- Which files ---


def test_usable_files() -> None:
    assert usable(row(), ANIME, 1)
    assert not usable(row(SeriesEpisode="2"), ANIME, 1)
    assert not usable(row(SubLanguageID="por"), ANIME, 1)
    assert not usable(row(SubFormat="sub"), ANIME, 1)
    assert not usable(row(SubSumCD="2"), ANIME, 1)
    assert not usable(row(MovieName='"Steins;Gate" Turning Point'), ANIME, 1)
    assert not usable(row(SubDownloadLink="https://evil.example/x.gz"), ANIME, 1)
    assert not usable(row(SubDownloadLink="http://dl.opensubtitles.org/x.gz"), ANIME, 1)


@pytest.mark.parametrize(
    "changes",
    [
        {"SubAutoTranslation": "1"},
        {"SubAuthorComment": "Traduzido com Google Tradutor"},
        {"SubAuthorComment": "tradução automática"},
        {"SubTranslator": "DeepL"},
        {"SubAuthorComment": "Legenda feita por IA"},
        {"SubAuthorComment": "ChatGPT translation"},
    ],
)
def test_machine_translations_are_never_used(changes: dict) -> None:
    assert not usable(row(**changes), ANIME, 1)


def test_the_portuguese_word_ia_is_not_a_machine() -> None:
    assert usable(row(SubAuthorComment="eu ia sincronizar com o BD"), ANIME, 1)


# --- End to end ---


class Sharp:
    """A source whose copy has English subtitles only."""

    name = "sharp"
    traits = Traits()

    def __init__(self, subtitles: tuple[Subtitle, ...] | None = None) -> None:
        self.subtitles = (
            subtitles if subtitles is not None else (Subtitle("en", "English", ENGLISH_URL),)
        )

    async def episodes(self, anime, lang):
        return EpisodeList(episodes=[1], source_title="Grimgar")

    async def stream(self, anime, episode, lang):
        return Stream(
            url="https://video.example/ep1.mp4",
            kind="mp4",
            resolution=1080,
            upstream_headers={"Referer": "https://source.example/"},
            subtitles=self.subtitles,
        )


class Burned(Sharp):
    traits = Traits(hard_sub_lang="pt-BR")


def mock_site(own: list[float], theirs: list[float]) -> respx.Route:
    respx.get(url__regex=r"https://rest\.opensubtitles\.org/search/.*").mock(
        return_value=httpx.Response(200, json=[row()])
    )
    english = "WEBVTT\n\n" + "\n".join(f"{ts(s)} --> {ts(s + 1)}\nLine\n" for s in own)
    respx.get(ENGLISH_URL).mock(return_value=httpx.Response(200, text=english.replace(",", ".")))
    return respx.get(DOWNLOAD).mock(
        return_value=httpx.Response(200, content=gzip.compress(srt(theirs).encode()))
    )


def subtitles(http: httpx.AsyncClient) -> PortugueseSubtitles:
    cache = SharedCache("")
    return PortugueseSubtitles(http, cache, OpenSubtitles(http, cache, "TestAgent"))


@respx.mock
async def test_a_sharp_copy_gains_a_fitted_portuguese_track() -> None:
    own = times()
    download = mock_site(own, [s + 9.0 for s in own])
    async with httpx.AsyncClient() as http:
        pt = subtitles(http)
        sources = with_portuguese_subtitles({"sharp": Sharp(), "burned": Burned()}, pt)
        with extsubs.waiting(60):
            stream = await sources["sharp"].stream(ANIME, 1, "sub")
        assert stream is not None
        assert [(s.lang, s.label) for s in stream.subtitles] == [
            ("en", "English"),
            ("pt-BR", "Português (Brasil) · OpenSubtitles"),
        ]
        vtt = await pt.vtt(stream.subtitles[1].url)
        assert vtt is not None and vtt.startswith("WEBVTT")
        first = parse_timed(vtt)[0]
        assert first.start == pytest.approx(own[0], abs=0.05)
        assert first.text == "Fala 0"

        # Cached: the next play neither searches nor downloads again.
        again = await sources["sharp"].stream(ANIME, 1, "sub")
        assert again is not None and len(again.subtitles) == 2
        assert download.call_count == 1

        # A dub, and a source with Portuguese burned in, are left as they are.
        dub = await sources["sharp"].stream(ANIME, 1, "dub")
        assert dub is not None and len(dub.subtitles) == 1
        burned = await sources["burned"].stream(ANIME, 1, "sub")
        assert burned is not None and len(burned.subtitles) == 1
        assert not isinstance(sources["burned"], extsubs.WithPortugueseSubtitles)


@respx.mock
async def test_copies_with_portuguese_or_without_any_track_are_left_alone() -> None:
    search = respx.get(url__regex=r"https://rest\.opensubtitles\.org/.*").mock(
        return_value=httpx.Response(200, json=[])
    )
    async with httpx.AsyncClient() as http:
        pt = subtitles(http)
        has_pt = (Subtitle("pt-BR", "Portuguese", "https://subs.example/pt.vtt"),)
        for tracks in (has_pt, ()):
            sources = with_portuguese_subtitles({"sharp": Sharp(tracks)}, pt)
            stream = await sources["sharp"].stream(ANIME, 1, "sub")
            assert stream is not None and stream.subtitles == tracks
    assert search.call_count == 0


@respx.mock
async def test_a_file_that_does_not_fit_is_not_offered() -> None:
    mock_site(times(seed=4), times(seed=5))
    async with httpx.AsyncClient() as http:
        sources = with_portuguese_subtitles({"sharp": Sharp()}, subtitles(http))
        with extsubs.waiting(60):
            stream = await sources["sharp"].stream(ANIME, 1, "sub")
    assert stream is not None and len(stream.subtitles) == 1


@respx.mock
async def test_an_outage_leaves_the_copy_playing_without_the_track() -> None:
    respx.get(url__regex=r"https://rest\.opensubtitles\.org/.*").mock(
        return_value=httpx.Response(503)
    )
    async with httpx.AsyncClient() as http:
        sources = with_portuguese_subtitles({"sharp": Sharp()}, subtitles(http))
        with extsubs.waiting(60):
            stream = await sources["sharp"].stream(ANIME, 1, "sub")
    assert stream is not None and len(stream.subtitles) == 1


@respx.mock
async def test_only_a_play_waits_and_others_start_the_lookup_in_the_background() -> None:
    own = times()
    mock_site(own, own)
    async with httpx.AsyncClient() as http:
        pt = subtitles(http)
        sources = with_portuguese_subtitles({"sharp": Sharp()}, pt)
        with extsubs.noting_pending() as pending:
            stream = await sources["sharp"].stream(ANIME, 1, "sub")
        assert stream is not None and len(stream.subtitles) == 1
        assert pending == ["sharp"]
        await asyncio.gather(*pt._tasks)
        later = await sources["sharp"].stream(ANIME, 1, "sub")
        assert later is not None and len(later.subtitles) == 2


@respx.mock
async def test_a_slow_site_holds_a_play_up_only_briefly() -> None:
    own = times()
    mock_site(own, own)

    async def slow(*args, **kwargs):
        await asyncio.sleep(5)
        return []

    async with httpx.AsyncClient() as http:
        pt = subtitles(http)
        pt._site.search = slow  # type: ignore[method-assign]
        sources = with_portuguese_subtitles({"sharp": Sharp()}, pt)
        loop = asyncio.get_running_loop()
        began = loop.time()
        with extsubs.waiting(0.05):
            stream = await sources["sharp"].stream(ANIME, 1, "sub")
        assert loop.time() - began < 1
        assert stream is not None and len(stream.subtitles) == 1
        for task in pt._tasks:
            task.cancel()


@respx.mock
async def test_after_a_site_failure_lookups_are_skipped_for_a_while() -> None:
    search = respx.get(url__regex=r"https://rest\.opensubtitles\.org/.*").mock(
        return_value=httpx.Response(503)
    )
    async with httpx.AsyncClient() as http:
        pt = subtitles(http)
        sources = with_portuguese_subtitles({"sharp": Sharp()}, pt)
        with extsubs.waiting(60):
            await sources["sharp"].stream(ANIME, 1, "sub")
            assert search.call_count == 1
            assert not pt._site.available
            # Another episode: no lookup starts, nothing waits, and a check counts it as
            # still looking so its answer is kept only briefly.
            with extsubs.noting_pending() as pending:
                stream = await sources["sharp"].stream(ANIME, 2, "sub")
        assert stream is not None and len(stream.subtitles) == 1
        assert search.call_count == 1 and not pt._tasks
        assert pending == ["sharp"]


@respx.mock
async def test_a_missing_file_does_not_stop_other_lookups() -> None:
    respx.get(url__regex=r"https://rest\.opensubtitles\.org/.*").mock(
        return_value=httpx.Response(404)
    )
    async with httpx.AsyncClient() as http:
        pt = subtitles(http)
        sources = with_portuguese_subtitles({"sharp": Sharp()}, pt)
        with extsubs.waiting(60):
            await sources["sharp"].stream(ANIME, 1, "sub")
        assert pt._site.available


def test_rows_without_an_id_or_link_are_skipped() -> None:
    assert not usable(row(IDSubtitleFile=None), ANIME, 1)
    assert not usable(row(SubDownloadLink=None), ANIME, 1)
    assert extsubs._slim(row(SubDownloadsCnt="lots"))["downloads"] == 0


def test_webvtt_output_keeps_each_cue_whole() -> None:
    assert to_vtt([Cue(1, 2, "a\n\nb --> c"), Cue(3, 4, "\n")]) == (
        "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\na\nb --&gt; c\n"
    )


@respx.mock
async def test_downloads_stay_on_the_site_and_small() -> None:
    async with httpx.AsyncClient() as http:
        site = OpenSubtitles(http, SharedCache(""), "TestAgent")
        respx.get(DOWNLOAD).mock(
            return_value=httpx.Response(302, headers={"location": "https://evil.example/x"})
        )
        evil = respx.get("https://evil.example/x").mock(return_value=httpx.Response(200))
        with pytest.raises(httpx.TransportError):
            await site.text({"id": "1", "link": DOWNLOAD, "encoding": ""})
        assert evil.call_count == 0
        assert not site.available  # sent elsewhere: the site is failing, not the file empty
        big = "https://dl.opensubtitles.org/big.gz"
        respx.get(big).mock(return_value=httpx.Response(200, content=b"x" * (2 * 1024 * 1024)))
        assert await site.text({"id": "2", "link": big, "encoding": ""}) is None


@respx.mock
async def test_the_player_gets_the_track_through_the_proxy(client, session) -> None:
    own = times()
    mock_site(own, [s - 3.0 for s in own])
    respx.get(f"{API_BASE}/anime/31859").mock(return_value=httpx.Response(200, json=ANIME))
    respx.route(url="https://video.example/ep1.mp4").mock(return_value=httpx.Response(200))
    _, headers = await make_user(session, "kafka")
    http = fastapi_app.state.http
    pt = subtitles(http)
    saved = getattr(fastapi_app.state, "pt_subtitles", None)
    fastapi_app.state.pt_subtitles = pt
    fastapi_app.state.sources = with_portuguese_subtitles({"sharp": Sharp()}, pt)
    try:
        play = await client.post("/watch/sharp/31859/episodes/1/play", headers=headers)
        assert play.status_code == 200
        tracks = play.json()["subtitles"]
        assert [t["lang"] for t in tracks] == ["en", "pt-BR"]
        served = await client.get(tracks[1]["url"])
        assert served.status_code == 200
        assert served.headers["content-type"].startswith("text/vtt")
        assert parse_timed(served.text)[0].start == pytest.approx(own[0], abs=0.05)

        # The link is signed: another key can't be asked for.
        forged = tracks[1]["url"].replace("31859", "31860")
        assert (await client.get(forged)).status_code == 403
    finally:
        fastapi_app.state.pt_subtitles = saved


async def test_episode_offers_are_kept_briefly_while_a_lookup_runs(monkeypatch) -> None:
    from app import languages
    from tests.test_languages import MASTER_720, Probes
    from tests.test_languages import Source as Plain

    saved: list[float] = []

    class Cache(SharedCache):
        async def set(self, namespace, key, value, ttl):
            if namespace == languages.NAMESPACE:
                saved.append(ttl)

    async def slow(*args, **kwargs):
        await asyncio.sleep(5)
        return []

    async with httpx.AsyncClient() as http:
        pt = subtitles(http)
        monkeypatch.setattr(pt._site, "search", slow)
        english = (Subtitle("en", "English", ENGLISH_URL),)
        sources = with_portuguese_subtitles({"zoko": Plain("zoko", subtitles=english)}, pt)
        checks = languages.LanguageChecks(Cache(""))
        anime = {**ANIME, "num_episodes": 2}
        probes: Any = Probes({"zoko": MASTER_720})
        found = await checks.menu(sources, probes, anime, 1, Prefs())
        for task in pt._tasks:
            task.cancel()
    assert saved == [languages.LOOKING_TTL]
    assert found.partial


def test_a_recap_the_copy_lacks_does_not_pile_up_at_the_start() -> None:
    own = times()
    # The fan file opens with a 90 s recap the copy doesn't have: 28 lines that meet nothing and
    # would all be shown at 0:00.
    recap = [5.0 + 2.0 * i for i in range(28)]
    theirs = recap + [s + 91.0 for s in own]
    placed = fit(cues(theirs), cues(own))
    assert placed is not None
    moved = apply(cues(theirs), placed)
    assert len(placed.dropped) >= 25
    # Every line of the episode itself stays, and no two shown lines sit on each other.
    assert len(moved) >= len(own)
    ordered = sorted(moved, key=lambda c: c.start)
    assert all(b.start >= a.end - 0.3 for a, b in zip(ordered, ordered[1:], strict=False))


def test_a_long_run_with_room_is_kept() -> None:
    own = [5.0 + 4.0 * i for i in range(60)] + [600.0 + 4.0 * i for i in range(60)]
    # 20 lines of the file fall in the copy's long silence (260-600 s): there is room.
    quiet = [255.0 + 3.0 * i + 0.7 for i in range(20)]
    theirs = sorted([s + 1.0 for s in own] + [s + 1.0 for s in quiet])
    placed = fit(cues(theirs), cues(own))
    assert placed is not None
    assert not placed.dropped
    assert len(apply(cues(theirs), placed)) == len(theirs)


def test_a_short_run_is_never_left_out() -> None:
    own = times()
    stray = [own[100] + 2.0 + 0.4 * i for i in range(5)]
    theirs = sorted([s + 1.0 for s in own] + stray)
    placed = fit(cues(theirs), cues(own))
    assert placed is not None
    assert not placed.dropped
    assert len(apply(cues(theirs), placed)) == len(theirs)


@respx.mock
async def test_a_block_page_counts_as_the_site_failing_not_as_an_empty_file() -> None:
    page = httpx.Response(200, content=b"<!DOCTYPE html><html>captcha</html>")
    for body in (page, httpx.Response(200, headers={"content-type": "text/html"}, content=b"x")):
        async with httpx.AsyncClient() as http:
            site = OpenSubtitles(http, SharedCache(""), "TestAgent")
            respx.get(DOWNLOAD).mock(return_value=body)
            with pytest.raises(httpx.TransportError):
                await site.text({"id": "1", "link": DOWNLOAD, "encoding": ""})
            assert not site.available


@respx.mock
async def test_a_captcha_page_for_a_search_opens_the_breaker() -> None:
    async with httpx.AsyncClient() as http:
        site = OpenSubtitles(http, SharedCache(""), "TestAgent")
        respx.route(host="rest.opensubtitles.org").mock(
            return_value=httpx.Response(200, content=b"<html>please verify</html>")
        )
        with pytest.raises(httpx.TransportError):
            await site.search(ANIME, 1)
        assert not site.available


@pytest.mark.parametrize("seed", [1, 2, 3, 4, 5])
@pytest.mark.parametrize("count,spread", [(30, 2.0), (15, 1.5)])
def test_mistimed_dialogue_is_never_left_out(seed: int, count: int, spread: float) -> None:
    rng = random.Random(seed)
    own = times()
    theirs = [s + 1.0 for s in own]
    for i in range(80, 80 + count):
        theirs[i] += rng.choice([-1, 1]) * rng.uniform(0.5, spread - 0.5 if spread > 1.5 else 1.5)
    placed = fit(cues(theirs), cues(own))
    assert placed is not None
    assert not placed.dropped
    assert len(apply(cues(theirs), placed)) == len(theirs)
