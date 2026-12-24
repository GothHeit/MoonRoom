"""python -m app.library ingest <folder> --out <library> [--mal-id N] [--dry-run]
python -m app.library scan <tree> --out <library> [--dry-run]
python -m app.library film <title or id> --out <library> [--poster F] [--backdrop F] [--details F]
python -m app.library lighter <film> --out <library> [--mbps N] [--speed N] [--dry-run]

Converts a folder of episodes (ingest), or every folder with a moonroom.toml under a tree
(scan), for the `local` video source, sets the pictures and texts of a converted film (film),
and gives a film there a lighter copy (lighter).
See deploy/README.md."""

import argparse
import os
from pathlib import Path

from app.library import EPISODE_META, read_json, title_dir
from app.library.film_details import film_folder, set_film
from app.library.ingest import (
    IngestError,
    Options,
    bandwidth,
    find_episodes,
    ingest,
    load_manifest,
)
from app.library.lighter import LighterOptions, add_lighter, find_film
from app.library.scan import scan, write_log


def _out(cmd: argparse.ArgumentParser) -> None:
    cmd.add_argument(
        "--out",
        type=Path,
        default=os.environ.get("LOCAL_LIBRARY_DIR") or None,
        help="library folder to write to (default: $LOCAL_LIBRARY_DIR)",
    )


def _encoding(cmd: argparse.ArgumentParser) -> None:
    cmd.add_argument("--force", action="store_true", help="convert again even if done")
    cmd.add_argument(
        "--preset",
        default=Options.preset,
        help=f"x264 preset for the H.264 copy (default {Options.preset}; slower is smaller)",
    )
    cmd.add_argument(
        "--crf",
        type=int,
        default=Options.crf,
        help=f"x264 quality, lower is better (default {Options.crf})",
    )


def _lighter_flags(cmd: argparse.ArgumentParser) -> None:
    cmd.add_argument(
        "--mbps", type=float, default=LighterOptions.mbps,
        help=f"bitrate of a film's lighter copy (default {LighterOptions.mbps:g})",
    )  # fmt: skip
    cmd.add_argument(
        "--speed", type=float, default=LighterOptions.speed,
        help="make the lighter copy at most this many times faster than playback, to keep the "
        "machine quiet (default: as fast as it goes)",
    )  # fmt: skip
    cmd.add_argument(
        "--encoder", choices=["gpu", "cpu"], default=LighterOptions.encoder,
        help="what makes the lighter copy: an NVIDIA card (default) or the processor",
    )  # fmt: skip


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.library")
    commands = parser.add_subparsers(dest="command", required=True)
    cmd = commands.add_parser("ingest", help="convert a folder of episodes")
    cmd.add_argument("folder", type=Path, help="folder with the episode files (read only)")
    _out(cmd)
    cmd.add_argument("--manifest", type=Path, help="default: <folder>/moonroom.toml")
    cmd.add_argument("--mal-id", type=int)
    cmd.add_argument(
        "--film", action="store_true", default=None,
        help="a film that isn't on MAL: one file, repackaged without re-encoding",
    )  # fmt: skip
    cmd.add_argument("--year", type=int)
    cmd.add_argument("--synopsis")
    cmd.add_argument("--lang", choices=["sub", "dub"])
    cmd.add_argument("--title")
    cmd.add_argument("--default-subtitle", help='subtitle track title to start with, e.g. "Emmid"')
    cmd.add_argument("--episodes", help="only these episode numbers, e.g. 1,2,5")
    _encoding(cmd)
    cmd.add_argument("--dry-run", action="store_true", help="only show the episode mapping")
    cmd.add_argument(
        "--lighter", action="store_true",
        help="also give a film a lighter copy for slow connections",
    )  # fmt: skip
    _lighter_flags(cmd)
    light = commands.add_parser("lighter", help="give a film in the library a lighter copy")
    light.add_argument("film", help="its title or id")
    _out(light)
    _lighter_flags(light)
    light.add_argument("--force", action="store_true", help="make the copy again")
    light.add_argument("--dry-run", action="store_true", help="only show the film's bitrate")
    walk = commands.add_parser("scan", help="convert every folder with a moonroom.toml in a tree")
    walk.add_argument("tree", type=Path, help="top folder of the originals (read only)")
    _out(walk)
    _encoding(walk)
    walk.add_argument("--dry-run", action="store_true", help="only list what would be converted")
    film = commands.add_parser("film", help="set the pictures and texts of a converted film")
    film.add_argument("film", help="the film's title or its id in the library")
    _out(film)
    film.add_argument("--poster", type=Path, help="the poster, taller than wide")
    film.add_argument("--backdrop", type=Path, help="a wide picture for its page and cards")
    film.add_argument("--details", type=Path, help="film.json: synopsis, genres and names")
    film.add_argument("--new-still", action="store_true", help="take a new frame from the video")
    args = parser.parse_args()

    try:
        if args.command == "scan":
            _scan(args)
        elif args.command == "film":
            _film(args)
        elif args.command == "lighter":
            _lighter(args)
        else:
            _ingest(args)
    except IngestError as e:
        raise SystemExit(f"error: {e}") from e


def _scan(args: argparse.Namespace) -> None:
    if args.out is None and not args.dry_run:
        raise IngestError("Pass --out or set LOCAL_LIBRARY_DIR")
    options = Options(force=args.force, preset=args.preset, crf=args.crf)
    report = scan(args.tree, args.out, options, dry_run=args.dry_run)
    if args.dry_run:
        return
    log = write_log(args.out, args.tree, report)
    print(
        f"Done: {report.converted} converted, {report.skipped} already done, "
        f"{len(report.failed)} failed (see {log})"
    )
    if report.failed:
        raise SystemExit(1)


def _film(args: argparse.Namespace) -> None:
    if args.out is None:
        raise IngestError("Pass --out or set LOCAL_LIBRARY_DIR")
    if not (args.poster or args.backdrop or args.details or args.new_still):
        raise IngestError("Nothing to set: pass --poster, --backdrop, --details or --new-still")
    folder = film_folder(args.out, args.film)
    set_film(folder, args.details, args.poster, args.backdrop, args.new_still)
    print(f"Done: {folder}")


def _lighter_options(args: argparse.Namespace) -> LighterOptions:
    return LighterOptions(mbps=args.mbps, encoder=args.encoder, speed=args.speed, force=args.force)


def _lighter(args: argparse.Namespace) -> None:
    if args.out is None:
        raise IngestError("Pass --out or set LOCAL_LIBRARY_DIR")
    episode = find_film(args.out, args.film)
    if args.dry_run:
        for variant in (read_json(episode / EPISODE_META) or {}).get("variants", []):
            peak, average = bandwidth(episode / variant)
            print(f"{variant}: {average / 1e6:.1f} Mbps on average, {peak / 1e6:.1f} at its peak")
        return
    added = add_lighter(episode, _lighter_options(args))
    print("Done: lighter copy added" if added else "It already has a lighter copy")


def _ingest(args: argparse.Namespace) -> None:
    manifest = load_manifest(
        args.folder,
        args.manifest,
        {
            "mal_id": args.mal_id,
            "lang": args.lang,
            "title": args.title,
            "film": args.film,
            "year": args.year,
            "synopsis": args.synopsis,
            "default_subtitle": args.default_subtitle,
        },
    )
    if args.dry_run:
        kind = "film" if manifest.film else "MAL"
        name = manifest.title or args.folder.name
        print(f"{kind} {manifest.mal_id} ({manifest.lang}) {name!r}")
        for number, path in sorted(find_episodes(args.folder, manifest).items()):
            print(f"  {number:>4}  {path.name}")
        return
    if args.out is None:
        raise IngestError("Pass --out or set LOCAL_LIBRARY_DIR")
    only = {int(n) for n in args.episodes.split(",")} if args.episodes else None
    options = Options(force=args.force, preset=args.preset, crf=args.crf)
    if args.lighter and not manifest.film:
        raise IngestError("--lighter is for films")
    result = ingest(args.folder, args.out, manifest, options, only)
    print(f"Done: {result.converted} episode(s) converted")
    if args.lighter:
        add_lighter(title_dir(args.out, manifest.mal_id, "sub") / "1", _lighter_options(args))


if __name__ == "__main__":
    main()
