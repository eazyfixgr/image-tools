"""PDF, contact sheet and GIF exporters for transformed images."""

import math

from PIL import Image, ImageColor, ImageDraw, ImageOps

from .core import RESAMPLE, flatten, get_font
from .output import atomic_output, save_image
from .settings import MAX_COLLECTION_PIXELS, check_pixels


class Cancelled(Exception):
    """The user cancelled a running job."""


def check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise Cancelled()


def collection_size(images):
    total = sum(image.width * image.height for image in images)
    if total > MAX_COLLECTION_PIXELS:
        raise ValueError("Collection exceeds 80 megapixels in memory. Resize images or split the batch.")


def make_collage(images, names, settings, cancel=None):
    group = settings.collection
    columns = min(group.columns, len(images))
    rows = math.ceil(len(images) / columns)
    caption_height = 32 if group.captions else 0
    width = columns * group.cell_width + (columns + 1) * group.spacing
    height = rows * (group.cell_height + caption_height) + (rows + 1) * group.spacing
    canvas = Image.new("RGB", check_pixels((width, height)), settings.output.background)
    draw = ImageDraw.Draw(canvas)
    font = get_font(16)
    color = ImageColor.getrgb(settings.output.background)
    text_color = "#172033" if sum(color) > 380 else "#ffffff"
    for index, (image, name) in enumerate(zip(images, names, strict=True)):
        check_cancel(cancel)
        tile = ImageOps.contain(flatten(image, settings.output.background),
                                (group.cell_width, group.cell_height), RESAMPLE)
        left = group.spacing + (index % columns) * (group.cell_width + group.spacing)
        top = group.spacing + (index // columns) * (group.cell_height + caption_height + group.spacing)
        canvas.paste(tile, (left + (group.cell_width - tile.width) // 2,
                            top + (group.cell_height - tile.height) // 2))
        if group.captions:
            label = name
            while label and draw.textlength(label, font=font) > group.cell_width - 12:
                label = label[:-1]
            draw.text((left + group.cell_width // 2, top + group.cell_height + 8), label,
                      fill=text_color, font=font, anchor="mt")
    return canvas


def _pdf_pages(images, settings, cancel):
    group = settings.collection
    for image in images:
        check_cancel(cancel)
        image = flatten(image, settings.output.background)
        if group.page_size == "Image":
            yield image
            continue
        inches = (8.2677, 11.6929) if group.page_size == "A4" else (8.5, 11)
        size = tuple(round(side * group.dpi) for side in inches)
        if image.width > image.height:
            size = size[::-1]
        margin = round(group.dpi * 0.25)
        tile = ImageOps.contain(image, (size[0] - 2 * margin, size[1] - 2 * margin), RESAMPLE)
        page = Image.new("RGB", size, settings.output.background)
        page.paste(tile, ((size[0] - tile.width) // 2, (size[1] - tile.height) // 2))
        yield page


def write_collection(images, names, directory, settings, cancel=None):
    if not images:
        raise ValueError("No valid images to export.")
    check_cancel(cancel)
    group = settings.collection
    collection_size(images)
    extension = {"pdf": ".pdf", "collage": ".png", "gif": ".gif"}[group.mode]
    with atomic_output(directory, group.name, extension) as (temporary, target):
        if group.mode == "collage":
            canvas = make_collage(images, names, settings, cancel)
            save_image(canvas, temporary, "png", settings.output)
        elif group.mode == "pdf":
            # Pillow retains all append_images in memory. Append one page at a
            # time so large A4 canvases can be released between page encodes.
            for index, page in enumerate(_pdf_pages(images, settings, cancel)):
                page.save(temporary, format="PDF", append=index > 0,
                          resolution=group.dpi, quality=settings.output.quality,
                          title=group.name, author="", creator="Image Tools")
        else:
            if len(images) < 2:
                raise ValueError("An animated GIF needs at least two images.")
            # All frames share the first image's canvas; contain avoids distortion.
            size = images[0].size
            if size[0] * size[1] * len(images) > MAX_COLLECTION_PIXELS:
                raise ValueError("GIF frame canvases exceed 80 megapixels. Use a smaller resize preset.")
            frames = []
            for image in images:
                check_cancel(cancel)
                frame = ImageOps.pad(flatten(image, settings.output.background), size,
                                     method=RESAMPLE, color=settings.output.background)
                frames.append(frame)
            frames[0].save(temporary, format="GIF", save_all=True, append_images=frames[1:],
                           duration=group.duration, loop=group.loop, disposal=2, optimize=False)
        check_cancel(cancel)
    return target
