"""Image transformations. No tkinter or filesystem output dependencies."""

from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw, ImageEnhance, ImageFont, ImageOps

from .settings import Settings, check_pixels

RESAMPLE = Image.Resampling.LANCZOS


@dataclass
class SourceMetadata:
    exif: bytes = b""
    icc_profile: bytes = b""
    dpi: tuple | None = None


@dataclass
class ImageDetails:
    path: Path
    size: tuple[int, int]
    format: str
    mode: str
    frames: int
    file_bytes: int


def image_details(path):
    path = Path(path)
    with Image.open(path) as source:
        check_pixels(source.size)
        orientation = source.getexif().get(274, 1)
        size = source.size[::-1] if orientation in (5, 6, 7, 8) else source.size
        return ImageDetails(path, size, source.format or path.suffix[1:].upper(),
                            source.mode, getattr(source, "n_frames", 1), path.stat().st_size)


def load_image(path, first_frame=False):
    with Image.open(path) as source:
        check_pixels(source.size)
        if getattr(source, "n_frames", 1) > 1 and not first_frame:
            raise ValueError("Animated/multipage input: enable 'Use first frame' to export a still image.")
        metadata = SourceMetadata(
            exif=source.getexif().tobytes() if source.getexif() else b"",
            icc_profile=source.info.get("icc_profile", b"") if source.mode != "CMYK" else b"",
            dpi=source.info.get("dpi"),
        )
        image = ImageOps.exif_transpose(source).convert("RGBA")
        image.info.clear()
        return image, metadata


def target_size(size, resize):
    width, height = size
    if resize.mode == "original":
        return size
    if resize.mode == "percent":
        factor = resize.percent / 100
        if not resize.upscale:
            factor = min(factor, 1)
        return check_pixels((max(1, round(width * factor)), max(1, round(height * factor))))
    if resize.mode == "width":
        factor = resize.width / width
    elif resize.mode == "height":
        factor = resize.height / height
    elif resize.mode == "contain":
        factor = min(resize.width / width, resize.height / height)
    else:
        # Cover/stretch always produce the requested canvas. With upscaling
        # disabled, undersized images are centered on the background instead.
        return check_pixels((resize.width, resize.height))
    if not resize.upscale:
        factor = min(factor, 1)
    return check_pixels((max(1, round(width * factor)), max(1, round(height * factor))))


def crop_image(image, crop):
    if crop.mode == "none":
        return image
    if crop.mode == "box":
        box = (crop.x, crop.y, crop.x + crop.width, crop.y + crop.height)
        if box[2] > image.width or box[3] > image.height:
            raise ValueError(f"Crop rectangle exceeds the {image.width} × {image.height} image.")
        return image.crop(box)
    ratio = crop.ratio_width / crop.ratio_height
    width = min(image.width, max(1, round(image.height * ratio)))
    height = min(image.height, max(1, round(image.width / ratio)))
    x, y = (image.width - width) // 2, (image.height - height) // 2
    return image.crop((x, y, x + width, y + height))


def resize_image(image, resize, background):
    size = target_size(image.size, resize)
    if resize.mode == "cover":
        factor = max(size[0] / image.width, size[1] / image.height)
        if resize.upscale or factor <= 1:
            return ImageOps.fit(image, size, method=RESAMPLE)
        scaled = image.resize((max(1, round(image.width * min(factor, 1))),
                               max(1, round(image.height * min(factor, 1)))), RESAMPLE)
        canvas = Image.new("RGBA", size, ImageColor.getrgb(background) + (255,))
        canvas.alpha_composite(scaled, ((size[0] - scaled.width) // 2, (size[1] - scaled.height) // 2))
        return canvas
    if resize.mode == "stretch" and not resize.upscale:
        scaled_size = (min(size[0], image.width), min(size[1], image.height))
        scaled = image.resize(scaled_size, RESAMPLE)
        canvas = Image.new("RGBA", size, ImageColor.getrgb(background) + (255,))
        canvas.alpha_composite(scaled, ((size[0] - scaled.width) // 2, (size[1] - scaled.height) // 2))
        return canvas
    return image.resize(size, RESAMPLE) if size != image.size else image


def adjust_image(image, adjust):
    if adjust.rotate:
        image = image.transpose({90: Image.Transpose.ROTATE_270, 180: Image.Transpose.ROTATE_180,
                                 270: Image.Transpose.ROTATE_90}[adjust.rotate])
    if adjust.flip_horizontal:
        image = ImageOps.mirror(image)
    if adjust.flip_vertical:
        image = ImageOps.flip(image)
    for name, enhancer in (("brightness", ImageEnhance.Brightness), ("contrast", ImageEnhance.Contrast),
                           ("saturation", ImageEnhance.Color), ("sharpness", ImageEnhance.Sharpness)):
        factor = getattr(adjust, name)
        if factor != 1:
            image = enhancer(image).enhance(factor)
    alpha = image.getchannel("A")
    if adjust.effect == "grayscale":
        image = ImageOps.grayscale(image).convert("RGBA")
    elif adjust.effect == "sepia":
        image = ImageOps.colorize(ImageOps.grayscale(image), "#24150b", "#ffe6b3").convert("RGBA")
    elif adjust.effect == "invert":
        image = ImageOps.invert(image.convert("RGB")).convert("RGBA")
    elif adjust.effect == "autocontrast":
        image = ImageOps.autocontrast(image.convert("RGB")).convert("RGBA")
    image.putalpha(alpha)
    return image


def get_font(size, path=""):
    if path:
        return ImageFont.truetype(path, size)
    for name in ("DejaVuSans.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def watermark_image(image, watermark):
    if not watermark.enabled or watermark.opacity == 0:
        return image
    if watermark.kind == "image":
        with Image.open(watermark.image_path) as source:
            check_pixels(source.size)
            mark = ImageOps.exif_transpose(source).convert("RGBA")
        width = max(1, round(image.width * watermark.scale / 100))
        size = check_pixels((width, max(1, round(mark.height * width / mark.width))))
        mark = mark.resize(size, RESAMPLE)
    else:
        font = get_font(watermark.font_size, watermark.font_path)
        stroke = max(1, watermark.font_size // 24)
        box = ImageDraw.Draw(image).multiline_textbbox((0, 0), watermark.text, font=font, stroke_width=stroke)
        mark = Image.new("RGBA", check_pixels((box[2] - box[0] + 2, box[3] - box[1] + 2)))
        ImageDraw.Draw(mark).multiline_text((1 - box[0], 1 - box[1]), watermark.text, font=font,
                                          fill=watermark.color, stroke_width=stroke, stroke_fill="#202020")
    # Keep even large text/logos inside small images.
    margin = min(watermark.margin, max(0, (min(image.size) - 1) // 2))
    mark.thumbnail((max(1, image.width - 2 * margin), max(1, image.height - 2 * margin)), RESAMPLE)
    mark.putalpha(mark.getchannel("A").point(lambda p: round(p * watermark.opacity / 100)))
    x = margin if "left" in watermark.position else image.width - mark.width - margin
    y = margin if "top" in watermark.position else image.height - mark.height - margin
    if watermark.position == "center":
        x, y = (image.width - mark.width) // 2, (image.height - mark.height) // 2
    result = image.copy()
    result.alpha_composite(mark, (x, y))
    return result


def transform(image, settings: Settings):
    """Order: crop → rotate/flip/adjust → resize → watermark."""
    image = crop_image(image, settings.crop)
    image = adjust_image(image, settings.adjust)
    image = resize_image(image, settings.resize, settings.output.background)
    image = watermark_image(image, settings.watermark)
    image.info.clear()
    return image


def flatten(image, background):
    rgba = image.convert("RGBA")
    canvas = Image.new("RGBA", rgba.size, ImageColor.getrgb(background) + (255,))
    canvas.alpha_composite(rgba)
    return canvas.convert("RGB")
