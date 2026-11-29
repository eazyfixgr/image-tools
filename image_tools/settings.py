"""Serializable processing settings and validation, independent of the GUI."""

from dataclasses import asdict, dataclass, field, fields
import json
import math
from pathlib import Path
import re
from string import Formatter

from PIL import ImageColor

MAX_PIXELS = 60_000_000
MAX_COLLECTION_PIXELS = 80_000_000
MAX_DIMENSION = 20_000
FORMATS = ("same", "jpg", "png", "webp", "avif", "bmp", "tiff", "gif")
POSITIONS = ("bottom-right", "bottom-left", "top-right", "top-left", "center")


@dataclass
class Resize:
    mode: str = "original"
    width: int = 1920
    height: int = 1080
    percent: float = 100.0
    upscale: bool = False


@dataclass
class Crop:
    mode: str = "none"
    ratio_width: float = 1.0
    ratio_height: float = 1.0
    x: int = 0
    y: int = 0
    width: int = 1000
    height: int = 1000


@dataclass
class Adjust:
    rotate: int = 0
    flip_horizontal: bool = False
    flip_vertical: bool = False
    brightness: float = 1.0
    contrast: float = 1.0
    saturation: float = 1.0
    sharpness: float = 1.0
    effect: str = "none"


@dataclass
class Watermark:
    enabled: bool = False
    kind: str = "text"
    text: str = "© Your name"
    image_path: str = ""
    font_path: str = ""
    font_size: int = 36
    color: str = "#ffffff"
    opacity: int = 65
    position: str = "bottom-right"
    margin: int = 24
    scale: float = 20.0


@dataclass
class Output:
    format: str = "same"
    quality: int = 85
    lossless_webp: bool = False
    background: str = "#ffffff"
    preserve_metadata: bool = False
    first_frame: bool = False
    rename: str = "{name}_edited"
    start_number: int = 1


@dataclass
class Collection:
    mode: str = "individual"
    name: str = "collection"
    columns: int = 3
    cell_width: int = 480
    cell_height: int = 360
    spacing: int = 20
    captions: bool = True
    page_size: str = "A4"
    dpi: int = 150
    duration: int = 200
    loop: int = 0


@dataclass
class Settings:
    resize: Resize = field(default_factory=Resize)
    crop: Crop = field(default_factory=Crop)
    adjust: Adjust = field(default_factory=Adjust)
    watermark: Watermark = field(default_factory=Watermark)
    output: Output = field(default_factory=Output)
    collection: Collection = field(default_factory=Collection)

    def validate(self):
        r, c, a, w, o, group = (
            self.resize, self.crop, self.adjust, self.watermark,
            self.output, self.collection,
        )
        _choice(r.mode, ("original", "percent", "width", "height", "contain", "cover", "stretch"), "Resize mode")
        _range(r.width, 1, MAX_DIMENSION, "Resize width")
        _range(r.height, 1, MAX_DIMENSION, "Resize height")
        _range(r.percent, 1, 500, "Scale percentage")
        if r.mode in ("contain", "cover", "stretch"):
            check_pixels((r.width, r.height))
        _choice(c.mode, ("none", "ratio", "box"), "Crop mode")
        _range(c.ratio_width, 0.01, 100, "Crop ratio width")
        _range(c.ratio_height, 0.01, 100, "Crop ratio height")
        for name in ("x", "y"):
            _range(getattr(c, name), 0, MAX_DIMENSION, f"Crop {name}")
        for name in ("width", "height"):
            _range(getattr(c, name), 1, MAX_DIMENSION, f"Crop {name}")
        _choice(a.rotate, (0, 90, 180, 270), "Clockwise rotation")
        _choice(a.effect, ("none", "grayscale", "sepia", "invert", "autocontrast"), "Effect")
        for name in ("brightness", "contrast", "saturation", "sharpness"):
            _range(getattr(a, name), 0, 5 if name == "sharpness" else 3, name.title())
        _choice(w.kind, ("text", "image"), "Watermark type")
        _choice(w.position, POSITIONS, "Watermark position")
        _range(w.font_size, 6, 600, "Watermark font size")
        _range(w.opacity, 0, 100, "Watermark opacity")
        _range(w.margin, 0, 2000, "Watermark margin")
        _range(w.scale, 1, 100, "Watermark image width (%)")
        _color(w.color, "Watermark color")
        if len(w.text) > 1000:
            raise ValueError("Watermark text must be at most 1000 characters.")
        if w.enabled:
            if w.kind == "text" and not w.text.strip():
                raise ValueError("Enter watermark text.")
            if w.kind == "image" and not Path(w.image_path).is_file():
                raise ValueError("Select an existing watermark image.")
            if w.kind == "text" and w.font_path and not Path(w.font_path).is_file():
                raise ValueError("The selected watermark font does not exist.")
        _choice(o.format, FORMATS, "Output format")
        _range(o.quality, 1, 100, "Quality")
        _range(o.start_number, 1, 999999, "First sequence number")
        _color(o.background, "Background color")
        render_name(o.rename, "example", o.start_number, "2026-01-01")
        _choice(group.mode, ("individual", "pdf", "collage", "gif"), "Export mode")
        validate_filename(group.name)
        _range(group.columns, 1, 20, "Collage columns")
        _range(group.cell_width, 32, 4000, "Cell width")
        _range(group.cell_height, 32, 4000, "Cell height")
        _range(group.spacing, 0, 200, "Spacing")
        _choice(group.page_size, ("A4", "Letter", "Image"), "PDF page size")
        _range(group.dpi, 72, 300, "PDF resolution")
        _range(group.duration, 20, 10000, "GIF frame duration (ms)")
        _range(group.loop, 0, 1000, "GIF loops")
        return self

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict):
            raise ValueError("Settings must be a JSON object.")
        result = cls()
        allowed = {item.name for item in fields(result)}
        if set(data) - allowed:
            raise ValueError(f"Unknown settings sections: {', '.join(sorted(set(data) - allowed))}")
        for section, values in data.items():
            if not isinstance(values, dict):
                raise ValueError(f"{section} must be an object.")
            target = getattr(result, section)
            keys = {item.name for item in fields(target)}
            for key, value in values.items():
                if key not in keys:
                    raise ValueError(f"Unknown setting: {section}.{key}")
                expected = type(getattr(target, key))
                if expected is float and type(value) in (int, float):
                    value = float(value)
                elif type(value) is not expected:
                    raise ValueError(f"{section}.{key} must be {expected.__name__}.")
                setattr(target, key, value)
        return result.validate()


def _range(value, low, high, label):
    if not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f"{label} must be between {low} and {high}.")


def _choice(value, choices, label):
    if value not in choices:
        raise ValueError(f"{label}: choose one of {', '.join(map(str, choices))}.")


def _color(value, label):
    try:
        ImageColor.getrgb(value)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"{label} must be a valid color, for example #ffffff.") from exc
    if len(ImageColor.getrgb(value)) != 3:
        raise ValueError(f"{label} must be an opaque RGB color.")


def check_pixels(size):
    if min(size) < 1 or max(size) > MAX_DIMENSION or size[0] * size[1] > MAX_PIXELS:
        raise ValueError("Image dimensions exceed the limit (20,000 px per side / 60 megapixels).")
    return size


def validate_filename(name):
    if not name or len(name) > 160 or name in (".", ".."):
        raise ValueError("Output names must contain 1–160 characters.")
    if re.search(r'[<>:"/\\|?*\x00-\x1f]', name) or name.endswith((" ", ".")):
        raise ValueError("Output names cannot contain path separators, reserved symbols or trailing dots/spaces.")
    if name.split(".")[0].upper() in {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(10)), *(f"LPT{i}" for i in range(10))}:
        raise ValueError("That filename is reserved by Windows.")
    return name


def render_name(pattern, name, num, date):
    if len(pattern) > 200:
        raise ValueError("Rename pattern is too long.")
    try:
        for _, key, spec, conversion in Formatter().parse(pattern):
            if key is None:
                continue
            if key not in ("name", "num", "date") or conversion:
                raise ValueError("Use only {name}, {num}, {num:03d} and {date} in filenames.")
            if spec and (key != "num" or not re.fullmatch(r"0?[1-6]?d", spec)):
                raise ValueError("Number padding supports up to 6 digits, for example {num:03d}.")
        return validate_filename(pattern.format(name=name, num=num, date=date))
    except (KeyError, IndexError) as exc:
        raise ValueError("Invalid rename pattern.") from exc


def save_preset(path, settings):
    settings.validate()
    payload = {"schema_version": 1, "settings": settings.to_dict()}
    Path(path).write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def load_preset(path):
    if Path(path).stat().st_size > 100_000:
        raise ValueError("Preset is too large.")
    payload = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(payload, dict) or payload.get("schema_version") != 1:
        raise ValueError("Unsupported preset schema.")
    return Settings.from_dict(payload.get("settings"))


def builtin_presets():
    web = Settings(resize=Resize(mode="width", width=1920), output=Output(format="webp"))
    square = Settings(resize=Resize(mode="cover", width=1080, height=1080, upscale=True), output=Output(format="jpg"))
    story = Settings(resize=Resize(mode="cover", width=1080, height=1920, upscale=True), output=Output(format="jpg"))
    thumbs = Settings(resize=Resize(mode="contain", width=400, height=400), output=Output(format="webp", rename="thumb_{name}"))
    return {"Original size": Settings(), "Web optimized": web, "Social square · 1080": square,
            "Story · 1080 × 1920": story, "Thumbnails · 400": thumbs}
