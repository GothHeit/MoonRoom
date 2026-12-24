"""The pictures and texts of a library film: what its card and page show besides the video.

They sit in the film's folder (see app.library) and can come from anywhere: this module only
checks them and puts them in place. Every part is optional. film.json looks like this:

    {
      "title": {"pt": "Lua"},
      "synopsis": {"en": "...", "pt": "..."},
      "genres": {"en": ["Drama"], "pt": ["Drama"]}
    }
"""

import subprocess
from dataclasses import dataclass
from pathlib import Path
from statistics import fmean, pstdev
from typing import Any

from app.library import (
    FILM_BACKDROP,
    FILM_DETAILS,
    FILM_POSTER,
    FILM_STILL,
    MASTER,
    TITLE_META,
    film_id,
    is_film_id,
    read_json,
    title_dir,
    write_json,
)
from app.library.ingest import IngestError, _pick_video, probe, run

LANGS = ("en", "pt")
# Where the still is looked for, as fractions of the film: past the titles, before the ending.
STILL_POINTS = (0.08, 0.14, 0.2, 0.26, 0.32, 0.4, 0.48, 0.56)
STILL_WIDTH = 1920
# Size of the grey copy a frame is judged by.
SAMPLE_W, SAMPLE_H = 320, 180
# A row or column this dark (0 to 255) belongs to a black bar.
BLACK = 20
HDR_TRANSFERS = {"smpte2084", "arib-std-b67"}
# An HDR frame saved as is comes out grey and nearly black: bring it to ordinary colours first.
TO_SDR = (
    "zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,"
    "tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p"
)


@dataclass(frozen=True)
class Bars:
    """Black bars around the picture, as fractions of the frame."""

    top: float
    bottom: float
    left: float
    right: float

    def crop(self) -> str:
        w, h = 1 - self.left - self.right, 1 - self.top - self.bottom
        return f"crop=iw*{w:.4f}:ih*{h:.4f}:iw*{self.left:.4f}:ih*{self.top:.4f}"


def _dark_edge(lines: list[bytes]) -> int:
    """How many lines from the start are black."""
    return next((i for i, line in enumerate(lines) if fmean(line) > BLACK), len(lines))


def find_bars(frame: bytes) -> Bars | None:
    """The bars of a grey SAMPLE_W x SAMPLE_H frame; None for a frame that is black all over."""
    rows = [frame[y * SAMPLE_W : (y + 1) * SAMPLE_W] for y in range(SAMPLE_H)]
    columns = [frame[x::SAMPLE_W] for x in range(SAMPLE_W)]
    top, left = _dark_edge(rows), _dark_edge(columns)
    if top == SAMPLE_H or left == SAMPLE_W:
        return None
    # One line further in than measured, so no sliver of a bar is left at this small size.
    inset = lambda n, size: (n + 1) / size if n else 0.0  # noqa: E731
    return Bars(
        inset(top, SAMPLE_H),
        inset(_dark_edge(rows[::-1]), SAMPLE_H),
        inset(left, SAMPLE_W),
        inset(_dark_edge(columns[::-1]), SAMPLE_W),
    )


def _grey(src: Path, at: float, to_sdr: str) -> bytes:
    done = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-ss", f"{at:.2f}", "-i", str(src),
         "-frames:v", "1", "-vf", f"{to_sdr}scale={SAMPLE_W}:{SAMPLE_H},format=gray",
         "-f", "rawvideo", "-"],
        capture_output=True, check=False,
    )  # fmt: skip
    return done.stdout if len(done.stdout) == SAMPLE_W * SAMPLE_H else b""


def still(src: Path, out: Path) -> None:
    """A wide frame for the film's card and page: of a few spread over the film, the one with
    the most contrast, without black bars. Reads a handful of frames and encodes no video."""
    info = probe(src)
    duration = float(info.get("format", {}).get("duration") or 0)
    video = _pick_video(info.get("streams", []))
    to_sdr = f"{TO_SDR}," if video.get("color_transfer") in HDR_TRANSFERS else ""
    frames = [(at, _grey(src, at, to_sdr)) for at in (duration * p for p in STILL_POINTS)]
    frames = [(at, frame) for at, frame in frames if frame]
    if not frames:
        raise IngestError(f"No frame could be read from {src}")
    found = [bars for _, frame in frames if (bars := find_bars(frame))]
    # A dark scene looks like a bigger bar, so the smallest one seen on each side is the real one.
    sides = ("top", "bottom", "left", "right")
    bars = Bars(*(min((getattr(b, side) for b in found), default=0.0) for side in sides))
    best = max(frames, key=lambda f: pstdev(f[1]))[0]
    run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{best:.2f}",
         "-i", str(src), "-frames:v", "1",
         "-vf", f"{to_sdr}{bars.crop()},scale='min({STILL_WIDTH},iw)':-2", "-q:v", "3", str(out)]
    )  # fmt: skip


def film_folder(library: Path, name: str) -> Path:
    """The folder of a film already in the library, by its id or its title."""
    anime_id = int(name) if name.isdigit() and is_film_id(int(name)) else film_id(name)
    folder = title_dir(library, anime_id, "sub")
    meta = read_json(folder / TITLE_META)
    if not isinstance(meta, dict) or not meta.get("film"):
        raise IngestError(f"No film {name!r} in {library}")
    return folder


def check_details(value: Any) -> dict[str, Any]:
    """The parts of a film.json the site uses. A mistake is an error here rather than a text
    that silently never shows."""
    if not isinstance(value, dict):
        raise IngestError("The details must be a JSON object")
    if unknown := set(value) - {"title", "synopsis", "genres"}:
        raise IngestError(f"Unknown details: {', '.join(sorted(unknown))}")
    for key, texts in value.items():
        if not isinstance(texts, dict) or set(texts) - set(LANGS):
            raise IngestError(f"{key} must map {' or '.join(LANGS)} to its text")
        for text in texts.values():
            names = text if key == "genres" and isinstance(text, list) else [text]
            if (key == "genres") != isinstance(text, list) or not all(
                isinstance(n, str) and n.strip() for n in names
            ):
                raise IngestError(
                    f"{key} must hold {'lists of names' if key == 'genres' else 'text'}"
                )
    return value


def _place(src: Path, out: Path, width: int, portrait: bool) -> None:
    """Saves a picture as a JPEG no wider than needed. It is written under another name first, so
    the site never serves half a file."""
    video: dict[str, Any] = next(
        (s for s in probe(src)["streams"] if s.get("codec_type") == "video"), {}
    )
    w, h = int(video.get("width") or 0), int(video.get("height") or 0)
    if not w or not h or (h > w) != portrait:
        shape = "taller than wide" if portrait else "wider than tall"
        raise IngestError(f"{src} must be a picture that is {shape}")
    partial = out.with_name(f".partial-{out.name}")
    run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(src), "-frames:v", "1",
         "-vf", f"scale='min({width},iw)':-2", "-q:v", "3", str(partial)]
    )  # fmt: skip
    partial.replace(out)


def set_film(
    folder: Path,
    details: Path | None = None,
    poster: Path | None = None,
    backdrop: Path | None = None,
    new_still: bool = False,
) -> None:
    """Adds or replaces what is given and leaves the rest of the film as it is."""
    if details is not None:
        checked = check_details(read_json(details))
        partial = folder / f".partial-{FILM_DETAILS}"
        write_json(partial, checked)
        partial.replace(folder / FILM_DETAILS)
    if poster is not None:
        _place(poster, folder / FILM_POSTER, 780, portrait=True)
    if backdrop is not None:
        _place(backdrop, folder / FILM_BACKDROP, 1920, portrait=False)
    if new_still:
        partial = folder / f".partial-{FILM_STILL}"
        still(folder / "1" / MASTER, partial)
        partial.replace(folder / FILM_STILL)
