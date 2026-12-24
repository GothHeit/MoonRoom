"""Gives a film in the library a second, lighter copy, which the player drops to when the
connection can't keep up with the original and leaves again once it can.

The copy is made from the film as stored, not from the original file, so it works for any film
already in the library and shares its exact timeline: the same timestamps and the same segment
boundaries, so changing copies mid-film neither jumps nor moves the subtitles. It keeps the
resolution and, for an HDR film, the HDR format; only the bitrate drops.

Encoding runs on the graphics card (NVENC) unless told otherwise. That is for films only: the
H.264 copies of episodes stay on x264 (see app.library.ingest).
"""

import json
import re
import shutil
import struct
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from fractions import Fraction
from itertools import pairwise
from pathlib import Path

from app.library import (
    EPISODE_META,
    MASTER,
    TITLE_META,
    is_film_id,
    read_json,
    title_dir,
    write_json,
)
from app.library.ingest import (
    IngestError,
    _hls_args,
    _pick_video,
    _variant_info,
    audio_codec_tag,
    bandwidth,
    master_playlist,
    probe,
    run,
)

SUFFIX = "-light"
# A copy has to be clearly lighter than the original to be worth its disk space.
WORTH_IT = 1.5
PREFIX_SEI = 39
MASTERING_DISPLAY = 137
CONTENT_LIGHT_LEVEL = 144
# The boxes that lead to the video track's decoder configuration, with the bytes each one
# holds before its first child.
CONTAINERS = {b"moov": 0, b"trak": 0, b"mdia": 0, b"minf": 0, b"stbl": 0, b"stsd": 8, b"hvc1": 78}


@dataclass(frozen=True)
class LighterOptions:
    mbps: float = 11
    encoder: str = "gpu"
    # At most this many times faster than playback; 0 is as fast as it goes. Slower is quieter.
    speed: float = 0
    force: bool = False


def find_film(root: Path, name: str) -> Path:
    """The episode folder of a film in the library, by its id or title."""
    wanted = name.strip().casefold()
    folders = [title_dir(root, int(p.name), "sub") for p in root.iterdir() if p.name.isdigit()]
    films = [f for f in sorted(folders) if is_film_id(int(f.parent.name))]
    titles = {f: str((read_json(f / TITLE_META) or {}).get("title", "")) for f in films}
    for folder, title in titles.items():
        if wanted in (folder.parent.name, title.casefold()):
            return folder / "1"
    known = ", ".join(repr(t) for t in titles.values() if t) or "none"
    raise IngestError(f"No film called {name!r} in {root} (films there: {known})")


def segment_starts(variant: Path) -> list[float]:
    """The timestamp of the keyframe each segment opens with. Read from the segments: the
    playlist's durations can be a frame off."""
    playlist = (variant / "index.m3u8").read_text(encoding="utf-8")
    names = [line for line in playlist.splitlines() if line and not line.startswith("#")]

    def start(name: str) -> float:
        out = run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0", "-read_intervals", "%+#1",
             "-show_entries", "packet=pts_time", "-of", "csv=p=0",
             f"concat:{variant / 'init.mp4'}|{variant / name}"]
        )  # fmt: skip
        return float(out.split()[0].strip(","))

    with ThreadPoolExecutor() as pool:
        return list(pool.map(start, names))


def hdr_metadata(variant: Path) -> list[dict]:
    """The first frame's side data: the mastering display and light levels of an HDR10 film."""
    out = run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-read_intervals", "%+#1",
         "-show_frames", "-print_format", "json",
         str(variant / "index.m3u8")]
    )  # fmt: skip
    frames = json.loads(out).get("frames") or [{}]
    return frames[0].get("side_data_list") or []


def hdr_sei(side_data: list[dict]) -> bytes:
    """The HDR10 metadata as an HEVC SEI unit, empty when there is none."""
    messages = b""
    for data in side_data:
        kind = data.get("side_data_type")
        if kind == "Mastering display metadata" and "red_x" in data and "max_luminance" in data:
            points = [f"{c}_{axis}" for c in ("green", "blue", "red") for axis in "xy"]
            points += ["white_point_x", "white_point_y"]
            body = b"".join(struct.pack(">H", round(Fraction(data[p]) * 50000)) for p in points)
            for level in ("max_luminance", "min_luminance"):
                body += struct.pack(">I", round(Fraction(data[level]) * 10000))
            messages += bytes([MASTERING_DISPLAY, len(body)]) + body
        elif kind == "Content light level metadata":
            body = struct.pack(">HH", int(data["max_content"]), int(data["max_average"]))
            messages += bytes([CONTENT_LIGHT_LEVEL, len(body)]) + body
    if not messages:
        return b""
    # Two zero bytes followed by anything up to 3 would read as a start code: 3 is slipped in.
    escaped = re.sub(rb"\x00\x00(?=[\x00-\x03])", b"\x00\x00\x03", messages + b"\x80")
    return bytes([PREFIX_SEI << 1, 1]) + escaped


def add_sei(init: bytes, sei: bytes) -> bytes:
    """An init segment with `sei` among the HEVC parameter sets, which players hand to the
    decoder at every keyframe. NVENC through ffmpeg 6 leaves the HDR10 metadata out."""

    def rebuild(data: bytes) -> bytes:
        out, at = b"", 0
        while at + 8 <= len(data):
            size, kind = struct.unpack(">I4s", data[at : at + 8])
            if size < 8:
                raise IngestError("Unexpected box size in the lighter copy's init segment")
            body = data[at + 8 : at + size]
            if kind in CONTAINERS:
                head = CONTAINERS[kind]
                body = body[:head] + rebuild(body[head:])
            elif kind == b"hvcC":
                arrays = body[22] + 1
                unit = struct.pack(">BHH", PREFIX_SEI, 1, len(sei)) + sei
                body = body[:22] + bytes([arrays]) + body[23:] + unit
            out += struct.pack(">I4s", len(body) + 8, kind) + body
            at += size
        return out + data[at:]

    # The audio track goes through the same boxes, but has no hvc1 entry to change.
    return rebuild(init)


def encode_args(
    source: Path, video: dict, starts: list[float], out: Path, options: LighterOptions
) -> list[str]:
    hevc = video.get("codec_name") == "hevc"
    gpu = options.encoder == "gpu"
    rate = f"{round(options.mbps * 1000)}k"
    frame = 1 / Fraction(video["avg_frame_rate"])
    # Half a frame early, so rounding never pushes a keyframe to the frame after.
    keyframes = ",".join(f"{max(0.0, s - float(frame) / 2):.4f}" for s in starts)
    # No keyframes of the encoder's own: a segment could end at one.
    longest = max((b - a for a, b in pairwise(starts)), default=0)
    args = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-stats", "-y"]
    if gpu:
        args += ["-hwaccel", "cuda", "-hwaccel_output_format", "cuda"]
    if options.speed:
        args += ["-readrate", f"{options.speed:g}"]
    # The film's own timestamps, untouched: no shift to zero and no rounding to whole frames.
    args += ["-copyts", "-i", str(source / "index.m3u8"), "-map", "0:v:0", "-map", "0:a:0"]
    args += ["-fps_mode", "passthrough", "-enc_time_base", "-1"]
    if gpu:
        # Constant bitrate: NVENC's variable mode goes well past the cap in busy scenes.
        args += ["-c:v", "hevc_nvenc" if hevc else "h264_nvenc", "-preset", "p4", "-tune", "hq"]
        args += ["-rc", "cbr", "-spatial-aq", "1", "-forced-idr", "1"]
        if hevc:
            args += ["-profile:v", "main10" if "10" in str(video.get("profile")) else "main"]
    else:
        args += ["-c:v", "libx265" if hevc else "libx264", "-preset", "medium"]
        args += ["-pix_fmt", str(video["pix_fmt"])]
        args += ["-x265-params", "log-level=error"] if hevc else []
    args += ["-b:v", rate, "-maxrate", rate, "-bufsize", rate]
    args += ["-g", str(int(longest / float(frame)) + 2), "-force_key_frames", keyframes]
    args += ["-tag:v", "hvc1"] if hevc else []
    for flag, key in (
        ("-color_primaries", "color_primaries"),
        ("-color_trc", "color_transfer"),
        ("-colorspace", "color_space"),
        ("-color_range", "color_range"),
    ):
        if video.get(key) and video[key] != "unknown":
            args += [flag, str(video[key])]
    return [*args, "-c:a", "copy", *_hls_args(out)]


def check_aligned(original: list[float], light: list[float], frame: float) -> None:
    """Refuses a copy whose segments start on other frames than the original's: switching to
    it would jump."""
    if len(original) != len(light):
        raise IngestError(f"The lighter copy has {len(light)} segments instead of {len(original)}")
    off = max(abs(a - b) for a, b in zip(original, light, strict=True))
    if off >= frame / 2:
        raise IngestError(f"The lighter copy is up to {off:.3f} s away from the original")


def add_lighter(episode: Path, options: LighterOptions, log: Callable[[str], None] = print) -> bool:
    """Makes the lighter copy of a converted film. False when it already has one. The film
    stays playable throughout: the copy only joins its playlist once it is complete."""
    meta = read_json(episode / EPISODE_META)
    if not isinstance(meta, dict) or not meta.get("variants"):
        raise IngestError(f"{episode} isn't a finished film")
    name = meta["variants"][0]
    light = name + SUFFIX
    if light in meta["variants"] and not options.force:
        return False
    source = episode / name
    peak, average = bandwidth(source)
    if average < options.mbps * 1_000_000 * WORTH_IT:
        raise IngestError(
            f"The film averages {average / 1e6:.1f} Mbps (peak {peak / 1e6:.1f}), too close to "
            f"{options.mbps:g} for a lighter copy to help"
        )
    streams = probe(source / "index.m3u8")["streams"]
    video = _pick_video(streams)
    audio = next(s for s in streams if s.get("codec_type") == "audio")

    log(f"Lighter copy: {average / 1e6:.1f} -> {options.mbps:g} Mbps")
    # Hidden, next to the finished copy, so it is never served and the last step is a rename.
    work = episode / f".{light}.partial"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir()
    try:
        starts = segment_starts(source)
        run(encode_args(source, video, starts, work, options), quiet=False)
        sei = hdr_sei(hdr_metadata(source)) if video.get("codec_name") == "hevc" else b""
        if sei:
            init = work / "init.mp4"
            init.write_bytes(add_sei(init.read_bytes(), sei))
        check_aligned(starts, segment_starts(work), float(1 / Fraction(video["avg_frame_rate"])))
        if options.force:
            shutil.rmtree(episode / light, ignore_errors=True)
        work.rename(episode / light)
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise

    variants = [name, light, *(v for v in meta["variants"][1:] if v != light)]
    details = [(v, _variant_info(episode / v)) for v in variants]
    partial = episode / f".{MASTER}.partial"
    partial.write_text(master_playlist(details, audio_codec_tag(audio)), encoding="utf-8")
    partial.replace(episode / MASTER)
    partial = episode / f".{EPISODE_META}.partial"
    write_json(partial, meta | {"variants": variants})
    partial.replace(episode / EPISODE_META)
    return True
