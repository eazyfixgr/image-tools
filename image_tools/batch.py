"""Synchronous batch runner; UI and CLI choose how to run it in a worker."""

from dataclasses import asdict, dataclass, field
from datetime import datetime
import json
from pathlib import Path
import threading
import time

from PIL import Image

from .core import load_image, transform
from .exports import Cancelled, check_cancel, collection_size, write_collection
from .files import path_key
from .output import EXTENSIONS, atomic_output, resolve_format, save_image
from .settings import Settings, render_name


@dataclass
class FileResult:
    source: str
    status: str
    output: str = ""
    error: str = ""
    input_bytes: int = 0
    output_bytes: int = 0


@dataclass
class BatchReport:
    started: str
    mode: str
    results: list[FileResult] = field(default_factory=list)
    outputs: list[str] = field(default_factory=list)
    cancelled: bool = False
    error: str = ""
    elapsed: float = 0.0

    @property
    def successful(self):
        return sum(item.status == "done" for item in self.results)

    @property
    def failed(self):
        return sum(item.status == "error" for item in self.results)

    def save(self, path):
        Path(path).write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def run_batch(paths, directory, settings, cancel=None, progress=None):
    """Use an isolated settings snapshot; progress receives (done, total, result)."""
    settings = Settings.from_dict(settings.to_dict())
    paths = list(dict((path_key(path), Path(path).resolve()) for path in paths).values())
    if not paths:
        raise ValueError("Add at least one image.")
    if settings.collection.mode == "gif" and len(paths) < 2:
        raise ValueError("An animated GIF needs at least two images.")
    directory = Path(directory).expanduser().resolve()
    directory.mkdir(parents=True, exist_ok=True)
    cancel = cancel if cancel is not None else threading.Event()
    started = datetime.now()
    clock = time.monotonic()
    report = BatchReport(started.isoformat(timespec="seconds"), settings.collection.mode)
    images, names = [], []
    try:
        for index, path in enumerate(paths):
            check_cancel(cancel)
            result = FileResult(str(path), "error")
            try:
                result.input_bytes = path.stat().st_size
                image, metadata = load_image(path, settings.output.first_frame)
                check_cancel(cancel)
                image = transform(image, settings)
                check_cancel(cancel)
                if report.mode == "individual":
                    format = resolve_format(path, settings.output.format)
                    name = render_name(settings.output.rename, path.stem,
                                       settings.output.start_number + index, started.date().isoformat())
                    with atomic_output(directory, name, EXTENSIONS[format]) as (temporary, target):
                        save_image(image, temporary, format, settings.output, metadata)
                        check_cancel(cancel)
                    result.output = str(target)
                    result.output_bytes = target.stat().st_size
                    result.status = "done"
                    report.outputs.append(str(target))
                else:
                    collection_size([*images, image])
                    images.append(image)
                    names.append(path.name)
                    result.status = "prepared"
            except Cancelled:
                raise
            except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
                result.error = str(exc)
            report.results.append(result)
            if progress:
                progress(index + 1, len(paths), result)
        check_cancel(cancel)
        if report.mode != "individual":
            # Collections are all-or-nothing: a missing page/frame must be explicit.
            if report.failed:
                report.error = "Collection was not written because one or more inputs failed."
            else:
                target = write_collection(images, names, directory, settings, cancel)
                report.outputs.append(str(target))
                for result in report.results:
                    result.status = "done"
                    result.output = str(target)
    except Cancelled:
        report.cancelled = True
    except (OSError, ValueError, SyntaxError) as exc:
        report.error = str(exc)
    finally:
        if report.cancelled:
            recorded = {path_key(result.source) for result in report.results}
            report.results.extend(FileResult(str(path), "cancelled") for path in paths if path_key(path) not in recorded)
        if report.mode != "individual" and (report.cancelled or report.error):
            for result in report.results:
                if result.status == "prepared":
                    result.status = "cancelled" if report.cancelled else "not exported"
        images.clear()
        report.elapsed = round(time.monotonic() - clock, 2)
    return report
