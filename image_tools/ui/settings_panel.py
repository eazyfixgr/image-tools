"""Compact, scrollable settings tabs and reusable JSON presets."""

from dataclasses import fields
from pathlib import Path
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, ttk

from ..settings import FORMATS, POSITIONS, Settings, builtin_presets, load_preset, save_preset


class ScrollableTab(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)
        self.canvas = tk.Canvas(self, highlightthickness=0, background="#f3f5fa")
        scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.body = ttk.Frame(self.canvas, padding=8)
        self.window = self.canvas.create_window(0, 0, window=self.body, anchor="nw")
        self.canvas.configure(yscrollcommand=scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.body.columnconfigure((0, 1), weight=1, uniform="settings")
        self.body.bind("<Configure>", lambda event: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda event: self.canvas.itemconfigure(self.window, width=event.width))


class SettingsPanel(ttk.Frame):
    def __init__(self, parent, on_change):
        super().__init__(parent)
        self.on_change = on_change
        self.variables = {}
        self.widgets = {}
        self.suspended = True
        defaults = Settings()
        for section in fields(defaults):
            model = getattr(defaults, section.name)
            for item in fields(model):
                value = getattr(model, item.name)
                variable = tk.BooleanVar(self, value=value) if isinstance(value, bool) else tk.StringVar(self, value=str(value))
                self.variables[section.name, item.name] = variable
        self._presets_bar()
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True)
        self.tabs = {}
        for title, builder in (("Size & crop", self._size_tab), ("Adjust", self._adjust_tab),
                               ("Watermark", self._watermark_tab), ("Output", self._output_tab),
                               ("Collections", self._collection_tab)):
            tab = ScrollableTab(self.notebook)
            self.tabs[title] = tab
            self.notebook.add(tab, text=title)
            builder(tab.body)
        for variable in self.variables.values():
            variable.trace_add("write", self._changed)
        self.suspended = False
        self._refresh_modes()
        self.bind("<MouseWheel>", self._scroll)

    def _presets_bar(self):
        bar = ttk.Frame(self, padding=(0, 6))
        bar.pack(fill="x")
        ttk.Label(bar, text="TOOLS & PRESETS", style="Section.TLabel").pack(side="left", padx=(0, 12))
        self.preset_name = tk.StringVar(self, value="Original size")
        ttk.Combobox(bar, textvariable=self.preset_name, values=list(builtin_presets()), state="readonly", width=23).pack(side="left")
        ttk.Button(bar, text="Apply", command=lambda: self.apply(builtin_presets()[self.preset_name.get()])).pack(side="left", padx=4)
        ttk.Button(bar, text="Load JSON", command=self.load).pack(side="right")
        ttk.Button(bar, text="Save JSON", command=self.save).pack(side="right", padx=4)

    def _group(self, parent, title, column, row=0):
        frame = ttk.LabelFrame(parent, text=title)
        frame.grid(row=row, column=column, sticky="new", padx=4, pady=4)
        return frame

    def _field(self, parent, label, section, name, choices=None, limits=None, browse=None):
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=3)
        ttk.Label(row, text=label, width=15).pack(side="left")
        variable = self.variables[section, name]
        if choices is not None:
            control = ttk.Combobox(row, textvariable=variable, values=choices, state="readonly", width=15)
        elif limits:
            control = ttk.Spinbox(row, textvariable=variable, from_=limits[0], to=limits[1],
                                  increment=limits[2] if len(limits) > 2 else 1, width=12)
        else:
            control = ttk.Entry(row, textvariable=variable, width=16)
        if browse:
            ttk.Button(row, text="…", width=3, command=browse).pack(side="right", padx=(4, 0))
        control.pack(side="left", fill="x", expand=True)
        self.widgets[section, name] = control
        return control

    def _check(self, parent, label, section, name):
        control = ttk.Checkbutton(parent, text=label, variable=self.variables[section, name])
        control.pack(anchor="w", pady=4)
        self.widgets[section, name] = control

    def _note(self, parent, text):
        label = ttk.Label(parent, text=text, style="Muted.TLabel", wraplength=330, justify="left")
        label.pack(anchor="w", pady=(6, 2))
        parent.bind("<Configure>", lambda event: label.configure(wraplength=max(160, event.width - 20)), add="+")

    def _size_tab(self, parent):
        group = self._group(parent, "Resize", 0)
        self._field(group, "Mode", "resize", "mode", ("original", "percent", "width", "height", "contain", "cover", "stretch"))
        self._field(group, "Width (px)", "resize", "width", limits=(1, 20000))
        self._field(group, "Height (px)", "resize", "height", limits=(1, 20000))
        self._field(group, "Scale (%)", "resize", "percent", limits=(1, 500))
        self._check(group, "Allow enlarging images", "resize", "upscale")
        self._note(group, "contain: fit inside the box · cover: fill and center crop · stretch: exact dimensions. Without enlarging, small cover/stretch images get a background canvas.")
        group = self._group(parent, "Crop before resizing", 1)
        self._field(group, "Mode", "crop", "mode", ("none", "ratio", "box"))
        self._field(group, "Ratio width", "crop", "ratio_width", limits=(0.01, 100, 0.1))
        self._field(group, "Ratio height", "crop", "ratio_height", limits=(0.01, 100, 0.1))
        self._field(group, "Left / X (px)", "crop", "x", limits=(0, 20000))
        self._field(group, "Top / Y (px)", "crop", "y", limits=(0, 20000))
        self._field(group, "Crop width", "crop", "width", limits=(1, 20000))
        self._field(group, "Crop height", "crop", "height", limits=(1, 20000))
        self._note(group, "Ratio is a centered crop, e.g. 1:1, 4:3 or 16:9. Box coordinates use the correctly oriented original.")

    def _adjust_tab(self, parent):
        group = self._group(parent, "Orientation & effects", 0)
        self._field(group, "Clockwise (°)", "adjust", "rotate", (0, 90, 180, 270))
        self._check(group, "Mirror horizontally", "adjust", "flip_horizontal")
        self._check(group, "Flip vertically", "adjust", "flip_vertical")
        self._field(group, "Effect", "adjust", "effect", ("none", "grayscale", "sepia", "invert", "autocontrast"))
        self._note(group, "EXIF orientation is corrected automatically. Transparency is preserved through edits.")
        group = self._group(parent, "Image enhancements", 1)
        for name in ("brightness", "contrast", "saturation", "sharpness"):
            self._field(group, name.title(), "adjust", name, limits=(0, 5 if name == "sharpness" else 3, 0.1))
        self._note(group, "1.0 is neutral. Below 1.0 reduces the effect; above 1.0 increases it. Saturation 0 produces grayscale.")

    def _watermark_tab(self, parent):
        group = self._group(parent, "Text or logo", 0)
        self._check(group, "Enable watermark", "watermark", "enabled")
        self._field(group, "Type", "watermark", "kind", ("text", "image"))
        self._field(group, "Text", "watermark", "text")
        self._field(group, "Logo image", "watermark", "image_path", browse=lambda: self._browse("image_path"))
        self._field(group, "Font file", "watermark", "font_path", browse=lambda: self._browse("font_path"))
        self._note(group, "PNG logos keep their transparency. Leave the font file empty for the system font, or choose a .ttf/.otf font.")
        group = self._group(parent, "Appearance & position", 1)
        self._field(group, "Font size (px)", "watermark", "font_size", limits=(6, 600))
        self._field(group, "Logo width (%)", "watermark", "scale", limits=(1, 100))
        self._field(group, "Opacity (%)", "watermark", "opacity", limits=(0, 100))
        self._field(group, "Position", "watermark", "position", POSITIONS)
        self._field(group, "Margin (px)", "watermark", "margin", limits=(0, 2000))
        self._field(group, "Text color", "watermark", "color", browse=lambda: self._color("watermark", "color"))
        self._note(group, "Watermarks are applied after resizing, at the final output resolution.")

    def _output_tab(self, parent):
        group = self._group(parent, "Format & privacy", 0)
        self._field(group, "Format", "output", "format", FORMATS)
        self._field(group, "Quality", "output", "quality", limits=(1, 100))
        self._check(group, "Lossless WebP", "output", "lossless_webp")
        self._field(group, "Background", "output", "background", browse=lambda: self._color("output", "background"))
        self._check(group, "Preserve EXIF / ICC / DPI", "output", "preserve_metadata")
        self._check(group, "Use first frame of animated / multipage input", "output", "first_frame")
        self._note(group, "Metadata is removed by default. Preserving EXIF can retain GPS/camera data. JPEG/BMP transparency is flattened onto the background. PNG compression is lossless.")
        group = self._group(parent, "Batch filenames", 1)
        self._field(group, "Pattern", "output", "rename")
        self._field(group, "First number", "output", "start_number", limits=(1, 999999))
        self._note(group, "{name} = original name\n{num:03d} = 001, 002, …\n{date} = processing date\n\nExample: photo_{num:03d}\n\nExisting files are kept. A numbered suffix is added on name collisions.")

    def _collection_tab(self, parent):
        group = self._group(parent, "Export mode", 0)
        self._field(group, "Create", "collection", "mode", ("individual", "pdf", "collage", "gif"))
        self._field(group, "Collection name", "collection", "name")
        self._note(group, "Edited images are combined in list order. Move images up/down to reorder. Collages are PNG; GIF frames use the first image's canvas. Collection exports omit source metadata.")
        group = self._group(parent, "PDF pages", 0, 1)
        self._field(group, "Page size", "collection", "page_size", ("A4", "Letter", "Image"))
        self._field(group, "Resolution (DPI)", "collection", "dpi", limits=(72, 300))
        group = self._group(parent, "Collage / contact sheet", 1)
        for label, name, limits in (("Columns", "columns", (1, 20)), ("Cell width (px)", "cell_width", (32, 4000)),
                                    ("Cell height (px)", "cell_height", (32, 4000)), ("Spacing (px)", "spacing", (0, 200))):
            self._field(group, label, "collection", name, limits=limits)
        self._check(group, "Show filename captions", "collection", "captions")
        group = self._group(parent, "Animated GIF", 1, 1)
        self._field(group, "Frame time (ms)", "collection", "duration", limits=(20, 10000, 10))
        self._field(group, "Loops (0 = ∞)", "collection", "loop", limits=(0, 1000))

    def _browse(self, name):
        types = [("Fonts", "*.ttf *.otf")] if name == "font_path" else [("Images", "*.png *.jpg *.jpeg *.webp *.bmp *.gif")]
        path = filedialog.askopenfilename(parent=self, title="Select watermark file", filetypes=types + [("All files", "*.*")])
        if path:
            self.variables["watermark", name].set(path)

    def _color(self, section, name):
        value = self.variables[section, name].get()
        try:
            color = colorchooser.askcolor(value, parent=self, title="Select color")[1]
        except tk.TclError:
            color = colorchooser.askcolor(parent=self, title="Select color")[1]
        if color:
            self.variables[section, name].set(color)

    def _changed(self, *_):
        if not self.suspended:
            self._refresh_modes()
            self.on_change()

    def _refresh_modes(self):
        mode = self.variables["resize", "mode"].get()
        crop = self.variables["crop", "mode"].get()
        enabled = self.variables["watermark", "enabled"].get()
        kind = self.variables["watermark", "kind"].get()
        collection = self.variables["collection", "mode"].get()
        rules = {
            ("resize", "width"): mode in ("width", "contain", "cover", "stretch"),
            ("resize", "height"): mode in ("height", "contain", "cover", "stretch"),
            ("resize", "percent"): mode == "percent",
            ("crop", "ratio_width"): crop == "ratio", ("crop", "ratio_height"): crop == "ratio",
        }
        rules.update({("crop", key): crop == "box" for key in ("x", "y", "width", "height")})
        for key in ("kind", "opacity", "position", "margin"):
            rules["watermark", key] = enabled
        for key in ("text", "font_path", "font_size", "color"):
            rules["watermark", key] = enabled and kind == "text"
        for key in ("image_path", "scale"):
            rules["watermark", key] = enabled and kind == "image"
        for key in ("columns", "cell_width", "cell_height", "spacing", "captions"):
            rules["collection", key] = collection == "collage"
        for key in ("page_size", "dpi"):
            rules["collection", key] = collection == "pdf"
        for key in ("duration", "loop"):
            rules["collection", key] = collection == "gif"
        rules["collection", "name"] = collection != "individual"
        for key, active in rules.items():
            self.widgets[key].state(["!disabled" if active else "disabled"])

    def _scroll(self, event):
        tab = self.tabs[self.notebook.tab(self.notebook.select(), "text")]
        tab.canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")
        return "break"

    def read(self):
        settings = Settings()
        for (section, name), variable in self.variables.items():
            model = getattr(settings, section)
            expected = type(getattr(model, name))
            try:
                value = expected(variable.get())
            except (ValueError, tk.TclError) as exc:
                raise ValueError(f"Enter a valid {section.replace('_', ' ')} / {name.replace('_', ' ')}.") from exc
            setattr(model, name, value)
        return settings.validate()

    def apply(self, settings):
        self.suspended = True
        try:
            for (section, name), variable in self.variables.items():
                variable.set(getattr(getattr(settings, section), name))
        finally:
            self.suspended = False
        self._refresh_modes()
        self.on_change()

    def save(self):
        try:
            settings = self.read()
            path = filedialog.asksaveasfilename(parent=self, title="Save preset", defaultextension=".json",
                                               initialfile="image-tools-preset.json", filetypes=[("JSON preset", "*.json")])
            if path:
                save_preset(path, settings)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Cannot save preset", str(exc), parent=self)

    def load(self):
        path = filedialog.askopenfilename(parent=self, title="Load preset", filetypes=[("JSON preset", "*.json")])
        if path:
            try:
                self.apply(load_preset(Path(path)))
            except (OSError, ValueError) as exc:
                messagebox.showerror("Cannot load preset", str(exc), parent=self)
