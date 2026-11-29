"""Command-line automation sharing the desktop processing pipeline."""

import argparse
from pathlib import Path
import sys

from . import __version__
from .batch import run_batch
from .files import discover
from .settings import FORMATS, Settings, load_preset


def parser():
    result = argparse.ArgumentParser(prog="image-tools", description="Local all-in-one image toolkit. Run without arguments to open the desktop app.")
    result.add_argument("--version", action="version", version=f"Image Tools {__version__}")
    commands = result.add_subparsers(dest="command")
    commands.add_parser("gui", help="Open the desktop application")
    batch = commands.add_parser("batch", help="Process images or folders")
    batch.add_argument("inputs", nargs="+", type=Path)
    batch.add_argument("-o", "--output", required=True, type=Path)
    batch.add_argument("--recursive", action="store_true", help="Search subfolders")
    batch.add_argument("--preset", type=Path, help="Load a JSON preset saved from the app")
    batch.add_argument("--format", choices=FORMATS)
    batch.add_argument("--quality", type=int)
    batch.add_argument("--resize", choices=("original", "percent", "width", "height", "contain", "cover", "stretch"))
    batch.add_argument("--width", type=int)
    batch.add_argument("--height", type=int)
    batch.add_argument("--percent", type=float)
    batch.add_argument("--upscale", action=argparse.BooleanOptionalAction, default=None)
    batch.add_argument("--crop-ratio", help="Centered aspect ratio, e.g. 1:1 or 16:9")
    batch.add_argument("--rotate", type=int, choices=(0, 90, 180, 270))
    batch.add_argument("--effect", choices=("none", "grayscale", "sepia", "invert", "autocontrast"))
    batch.add_argument("--watermark", help="Add a text watermark")
    batch.add_argument("--rename", help="Name pattern: {name}, {num:03d}, {date}")
    batch.add_argument("--preserve-metadata", action=argparse.BooleanOptionalAction, default=None)
    batch.add_argument("--first-frame", action=argparse.BooleanOptionalAction, default=None)
    batch.add_argument("--lossless-webp", action=argparse.BooleanOptionalAction, default=None)
    batch.add_argument("--export", choices=("individual", "pdf", "collage", "gif"), dest="export_mode")
    batch.add_argument("--name", help="Collection output name")
    batch.add_argument("--columns", type=int, help="Collage columns")
    batch.add_argument("--duration", type=int, help="GIF frame time in milliseconds")
    batch.add_argument("--report", type=Path, help="Save a JSON processing report")
    return result


def _settings(args):
    settings = load_preset(args.preset) if args.preset else Settings()
    for name in ("format", "quality", "rename", "preserve_metadata", "first_frame", "lossless_webp"):
        if getattr(args, name) is not None:
            setattr(settings.output, name, getattr(args, name))
    for name in ("width", "height", "percent", "upscale"):
        if getattr(args, name) is not None:
            setattr(settings.resize, name, getattr(args, name))
    if args.resize:
        settings.resize.mode = args.resize
    elif args.width is not None and args.height is not None:
        settings.resize.mode = "contain"
    elif args.width is not None:
        settings.resize.mode = "width"
    elif args.height is not None:
        settings.resize.mode = "height"
    elif args.percent is not None:
        settings.resize.mode = "percent"
    if args.crop_ratio:
        parts = args.crop_ratio.split(":")
        if len(parts) != 2:
            raise ValueError("Crop ratio must look like 1:1 or 16:9.")
        settings.crop.ratio_width, settings.crop.ratio_height = map(float, parts)
        settings.crop.mode = "ratio"
    if args.rotate is not None:
        settings.adjust.rotate = args.rotate
    if args.effect is not None:
        settings.adjust.effect = args.effect
    if args.watermark is not None:
        settings.watermark.enabled = True
        settings.watermark.kind = "text"
        settings.watermark.text = args.watermark
    for source, target in (("export_mode", "mode"), ("name", "name"), ("columns", "columns"), ("duration", "duration")):
        if getattr(args, source) is not None:
            setattr(settings.collection, target, getattr(args, source))
    return settings.validate()


def main(argv=None):
    command_parser = parser()
    args = command_parser.parse_args(argv)
    if args.command in (None, "gui"):
        from .ui.app import launch
        launch()
        return 0
    try:
        settings = _settings(args)
        for path in args.inputs:
            if not path.exists():
                raise ValueError(f"Input does not exist: {path}")
        paths = list(discover(args.inputs, args.recursive))
        report = run_batch(paths, args.output, settings,
                           progress=lambda done, total, item: print(f"[{done}/{total}] {Path(item.source).name}: {item.status}"))
        if args.report:
            report.save(args.report)
        for item in report.results:
            if item.error:
                print(f"ERROR {Path(item.source).name}: {item.error}", file=sys.stderr)
        if report.error:
            print(report.error, file=sys.stderr)
        for path in report.outputs:
            print(f"Saved: {path}")
        print(f"{report.successful} completed, {report.failed} errors, {report.elapsed}s")
        return 1 if report.error or report.failed or report.cancelled else 0
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nCancelled.", file=sys.stderr)
        return 130
