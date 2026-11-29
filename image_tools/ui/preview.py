"""Actual encoded before/after previews, rendered off the Tk main thread."""

from dataclasses import dataclass
from io import BytesIO
import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageTk

from ..core import RESAMPLE, image_details, load_image, transform
from ..output import encoded_image, resolve_format


def human_bytes(value):
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{value} B"
        value /= 1024


@dataclass
class PreviewData:
    before: Image.Image
    after: Image.Image
    original_info: str
    output_info: str
    note: str = ""


def render_preview(path, settings):
    details = image_details(path)
    image, metadata = load_image(path, first_frame=True)
    before = image.copy()
    before.thumbnail((1000, 800), RESAMPLE)
    edited = transform(image, settings)
    output_info = f"{edited.width} × {edited.height} px"
    if settings.collection.mode == "individual":
        format = resolve_format(path, settings.output.format)
        encoded = encoded_image(edited, format, settings.output, metadata)
        output_info += f" · {format.upper()} · {human_bytes(len(encoded))}"
        with Image.open(BytesIO(encoded)) as decoded:
            decoded.thumbnail((1000, 800), RESAMPLE)
            after = decoded.convert("RGBA")
    else:
        edited.thumbnail((1000, 800), RESAMPLE)
        after = edited
        output_info += " · collection layout on export"
    original_info = f"{details.size[0]} × {details.size[1]} px · {details.format} · {human_bytes(details.file_bytes)}"
    note = f"Input has {details.frames} frames/pages. Preview shows the first." if details.frames > 1 else ""
    return PreviewData(before, after, original_info, output_info, note)


class PreviewPane(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)
        self.columnconfigure((0, 1), weight=1, uniform="preview")
        self.rowconfigure(1, weight=1)
        self.images = [None, None]
        self.photos = [None, None]
        self.canvases, self.labels = [], []
        for index, text in enumerate(("ORIGINAL", "EDITED PREVIEW")):
            ttk.Label(self, text=text, style="Section.TLabel").grid(row=0, column=index, sticky="w", padx=8, pady=6)
            canvas = tk.Canvas(self, background="#e6eaf1", highlightthickness=0, width=260, height=210)
            canvas.grid(row=1, column=index, sticky="nsew", padx=5)
            label = ttk.Label(self, text="—", style="Muted.TLabel")
            label.grid(row=2, column=index, sticky="w", padx=8, pady=6)
            self.canvases.append(canvas)
            self.labels.append(label)
            canvas.bind("<Configure>", lambda event, slot=index: self._resize(slot, event.width))
        self.note = ttk.Label(self, text="Add images to get started. Select a file to preview your edits.", style="Muted.TLabel")
        self.note.grid(row=3, column=0, columnspan=2, sticky="w", padx=8, pady=(0, 4))
        self.bind("<Configure>", lambda event: self.note.configure(wraplength=max(200, event.width - 20)))

    def _resize(self, slot, width):
        self.labels[slot].configure(wraplength=max(100, width - 16))
        self._paint(slot)

    def display(self, data):
        self.images = [data.before, data.after]
        self.labels[0].configure(text=data.original_info)
        self.labels[1].configure(text=data.output_info)
        self.note.configure(text=data.note)
        self._paint(0)
        self._paint(1)

    def clear(self, message="Add images to get started."):
        self.images = [None, None]
        self.photos = [None, None]
        for label in self.labels:
            label.configure(text="—")
        self.note.configure(text=message)
        self._paint(0)
        self._paint(1)

    def _paint(self, index):
        canvas = self.canvases[index]
        width, height = canvas.winfo_width(), canvas.winfo_height()
        if width < 4 or height < 4:
            return
        canvas.delete("all")
        image = self.images[index]
        if image is None:
            canvas.create_text(width // 2, height // 2, text="Image Tools", fill="#8290a5", font=("Segoe UI", 16))
            return
        display = image.copy()
        display.thumbnail((max(1, width - 16), max(1, height - 16)), RESAMPLE)
        left, top = (width - display.width) // 2, (height - display.height) // 2
        for x in range(left, left + display.width, 16):
            for y in range(top, top + display.height, 16):
                fill = "#ffffff" if ((x - left) // 16 + (y - top) // 16) % 2 == 0 else "#d7dce5"
                canvas.create_rectangle(x, y, min(x + 16, left + display.width), min(y + 16, top + display.height), fill=fill, outline="")
        self.photos[index] = ImageTk.PhotoImage(display, master=self)
        canvas.create_image(width // 2, height // 2, image=self.photos[index])
