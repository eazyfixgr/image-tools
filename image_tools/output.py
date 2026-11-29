"""Format-aware encoders and collision-safe, atomic output files."""

from contextlib import contextmanager
from io import BytesIO
import os
from pathlib import Path
import tempfile

from PIL import Image

from .core import flatten
from .settings import validate_filename

PIL_FORMATS = {"jpg": "JPEG", "png": "PNG", "webp": "WEBP", "avif": "AVIF",
               "bmp": "BMP", "tiff": "TIFF", "gif": "GIF"}
EXTENSIONS = {"jpg": ".jpg", "png": ".png", "webp": ".webp", "avif": ".avif",
              "bmp": ".bmp", "tiff": ".tiff", "gif": ".gif"}


def resolve_format(path, requested):
    if requested == "same":
        requested = Path(path).suffix.lower().lstrip(".")
        requested = {"jpeg": "jpg", "jfif": "jpg", "tif": "tiff"}.get(requested, requested)
    if requested not in PIL_FORMATS:
        raise ValueError(f"Unsupported output format: {requested}")
    Image.init()
    if PIL_FORMATS[requested] not in Image.SAVE:
        raise ValueError(f"This Pillow installation cannot encode {requested.upper()}.")
    return requested


def _metadata_options(metadata, size, format):
    options = {}
    if metadata is None:
        return options
    if metadata.exif and format in ("jpg", "png", "webp", "avif", "tiff"):
        exif = Image.Exif()
        exif.load(metadata.exif)
        exif[274] = 1  # Pixels have already been oriented.
        exif[256], exif[257] = size
        if 34665 in exif:
            exif_ifd = exif.get_ifd(34665)
            exif_ifd[40962], exif_ifd[40963] = size
        options["exif"] = exif.tobytes()
    if metadata.icc_profile and format in ("jpg", "png", "webp", "avif", "tiff"):
        options["icc_profile"] = metadata.icc_profile
    if metadata.dpi and format in ("jpg", "png", "tiff"):
        options["dpi"] = metadata.dpi
    return options


def save_image(image, destination, format, output, metadata=None):
    options = _metadata_options(metadata if output.preserve_metadata else None, image.size, format)
    if format in ("jpg", "bmp"):
        image = flatten(image, output.background)
    else:
        image = image.copy()
    # Pillow can implicitly copy EXIF from image.info even without save kwargs.
    image.info.clear()
    if format == "jpg":
        options.update(quality=output.quality, optimize=True, progressive=True)
    elif format == "png":
        options.update(optimize=True, compress_level=9)
    elif format == "webp":
        options.update(quality=output.quality, lossless=output.lossless_webp, method=4)
    elif format == "avif":
        options.update(quality=output.quality, speed=6)
    elif format == "tiff":
        options.update(compression="tiff_deflate")
    image.save(destination, format=PIL_FORMATS[format], **options)


def encoded_image(image, format, output, metadata=None):
    stream = BytesIO()
    save_image(image, stream, format, output, metadata)
    return stream.getvalue()


@contextmanager
def atomic_output(directory, stem, extension):
    """Reserve an unused name exclusively; publish a complete file atomically.

    An existing file is never opened for writing, including source images.
    Both the temporary file and the reserved name are removed on failure.
    """
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    validate_filename(stem)
    target = directory / f"{stem}{extension}"
    counter = 0
    while True:
        try:
            descriptor = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.close(descriptor)
            break
        except FileExistsError:
            counter += 1
            target = directory / f"{stem}_{counter:03d}{extension}"
    temporary = None
    published = False
    try:
        with tempfile.NamedTemporaryFile(prefix=".image-tools-", suffix=extension, dir=directory, delete=False) as stream:
            temporary = Path(stream.name)
        yield temporary, target
        os.replace(temporary, target)
        published = True
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
        if not published:
            target.unlink(missing_ok=True)
