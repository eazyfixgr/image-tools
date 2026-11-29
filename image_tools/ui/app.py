"""Desktop application; every Tk operation stays on the main thread."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import Empty, Queue
import os
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import ExifTags, Image

from .. import __version__
from ..batch import run_batch
from ..core import image_details
from ..files import FILE_PATTERN, discover, duplicate_paths, path_key
from .preview import PreviewPane, human_bytes, render_preview
from .settings_panel import SettingsPanel
from .theme import configure_theme


class ImageToolsApp:
    def __init__(self, root, drag_and_drop=False):
        self.root = root
        self.drag_and_drop = drag_and_drop
        self.events = Queue()
        self.images = []
        self.details = {}
        self.results = {}
        self.busy = False
        self.closed = False
        self.cancel_event = threading.Event()
        self.report = None
        self.preview_generation = 0
        self.preview_timer = None
        self.preview_future = None
        self.preview_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="image-preview")
        self.mutation_buttons = []
        self.root.title(f"Image Tools {__version__} · EazyFix")
        width = min(1380, self.root.winfo_screenwidth() - 60)
        height = min(900, self.root.winfo_screenheight() - 90)
        self.root.geometry(f"{max(1000, width)}x{max(660, height)}")
        self.root.minsize(1000, 660)
        configure_theme(root)
        self._build()
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.bind("<Control-o>", lambda event: self.browse_images())
        self.root.bind("<Delete>", self._delete_key)
        self.root.bind("<MouseWheel>", self._mousewheel, add="+")
        self.root.bind("<Button-4>", lambda event: self._mousewheel(event, -1), add="+")
        self.root.bind("<Button-5>", lambda event: self._mousewheel(event, 1), add="+")
        self.poll_timer = self.root.after(80, self._poll)

    def _build(self):
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(2, weight=1)
        header = ttk.Frame(self.root, padding=(18, 10))
        header.grid(row=0, column=0, sticky="ew")
        ttk.Label(header, text="Image Tools", style="Title.TLabel").pack(side="left")
        ttk.Label(header, text="Resize · Convert · Edit · Create", style="Muted.TLabel").pack(side="left", padx=18, pady=(10, 0))
        ttk.Button(header, text=f"v{__version__}  /  Help", command=self.about).pack(side="right")

        toolbar = ttk.Frame(self.root, padding=(14, 0, 14, 8))
        toolbar.grid(row=1, column=0, sticky="ew")
        for text, command in (("Add images", self.browse_images), ("Add folder", self.browse_folder),
                               ("Remove", self.remove_selected), ("Clear", self.clear),
                               ("Remove duplicates", self.find_duplicates)):
            button = ttk.Button(toolbar, text=text, command=command)
            button.pack(side="left", padx=3)
            self.mutation_buttons.append(button)
        self.recursive = tk.BooleanVar(self.root, value=False)
        self.recursive_check = ttk.Checkbutton(toolbar, text="Include subfolders", variable=self.recursive)
        self.recursive_check.pack(side="left", padx=12)
        self.count_label = ttk.Label(toolbar, text="0 images", style="Muted.TLabel")
        self.count_label.pack(side="right")

        panes = ttk.Panedwindow(self.root, orient="horizontal")
        panes.grid(row=2, column=0, sticky="nsew", padx=14)
        library = ttk.Frame(panes, width=300)
        workspace = ttk.Panedwindow(panes, orient="vertical")
        panes.add(library, weight=0)
        panes.add(workspace, weight=1)
        self._library(library)
        self.preview = PreviewPane(workspace)
        self.settings = SettingsPanel(workspace, self.settings_changed)
        workspace.add(self.preview, weight=3)
        workspace.add(self.settings, weight=2)

        destination = ttk.Frame(self.root, padding=(17, 10, 17, 4))
        destination.grid(row=3, column=0, sticky="ew")
        ttk.Label(destination, text="Save to", width=9).pack(side="left")
        self.output_dir = tk.StringVar(self.root, value=str(Path.cwd() / "image-tools-output"))
        ttk.Entry(destination, textvariable=self.output_dir).pack(side="left", fill="x", expand=True)
        ttk.Button(destination, text="Browse…", command=self.browse_output).pack(side="left", padx=5)
        ttk.Button(destination, text="Open folder", command=self.open_output).pack(side="left")
        footer = ttk.Frame(self.root, padding=(17, 4, 17, 12))
        footer.grid(row=4, column=0, sticky="ew")
        self.run_button = ttk.Button(footer, text="Export images", style="Primary.TButton", command=self.process)
        self.run_button.pack(side="right", padx=(8, 0))
        self.cancel_button = ttk.Button(footer, text="Cancel", state="disabled", command=self.cancel)
        self.cancel_button.pack(side="right", padx=5)
        self.report_button = ttk.Button(footer, text="Save report", state="disabled", command=self.save_report)
        self.report_button.pack(side="right", padx=5)
        progress = ttk.Frame(footer)
        progress.pack(side="left", fill="both", expand=True, padx=(0, 12))
        self.status = tk.StringVar(self.root, value="Ready · All processing happens locally on your computer.")
        status_label = ttk.Label(progress, textvariable=self.status, style="Muted.TLabel", wraplength=600)
        status_label.pack(anchor="w")
        progress.bind("<Configure>", lambda event: status_label.configure(wraplength=max(180, event.width)))
        self.progress = ttk.Progressbar(progress, mode="determinate", maximum=100)
        self.progress.pack(fill="x", pady=(5, 0))

    def _library(self, parent):
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(1, weight=1)
        self.drop_label = tk.Label(parent, text="Drop images or folders here\nor click to add images",
                                   background="#e4ecff", foreground="#315cdb", pady=14,
                                   font=("Segoe UI", 10), cursor="hand2")
        self.drop_label.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        self.drop_label.bind("<Button-1>", lambda event: self.browse_images())
        if self.drag_and_drop:
            from tkinterdnd2 import DND_FILES
            self.drop_label.drop_target_register(DND_FILES)
            self.drop_label.dnd_bind("<<Drop>>", self._drop)
        else:
            self.drop_label.configure(text="Click to add images\nFolder import is also available")
        table = ttk.Frame(parent)
        table.grid(row=1, column=0, sticky="nsew")
        self.tree = ttk.Treeview(table, columns=("name", "dimensions", "status"), show="headings", selectmode="extended")
        for column, text, width in (("name", "File", 145), ("dimensions", "Pixels", 90), ("status", "Status", 80)):
            self.tree.heading(column, text=text)
            self.tree.column(column, width=width, minwidth=55, stretch=column == "name")
        scrollbar = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.tree.tag_configure("error", foreground="#b3261e")
        self.tree.tag_configure("done", foreground="#168047")
        self.tree.bind("<<TreeviewSelect>>", lambda event: self.schedule_preview())
        self.tree.bind("<Double-1>", lambda event: self.inspect())
        if self.drag_and_drop:
            self.tree.drop_target_register(DND_FILES)
            self.tree.dnd_bind("<<Drop>>", self._drop)
        actions = ttk.Frame(parent)
        actions.grid(row=2, column=0, sticky="ew", pady=6)
        for text, command in (("↑", lambda: self.move(-1)), ("↓", lambda: self.move(1))):
            button = ttk.Button(actions, text=text, width=3, command=command)
            button.pack(side="left", padx=2)
            self.mutation_buttons.append(button)
        self.info_button = ttk.Button(actions, text="Image info", command=self.inspect)
        self.info_button.pack(side="right")
        ttk.Label(parent, text="Ctrl+O to add · Double-click for metadata\nDuplicates are removed from the list only.",
                  style="Muted.TLabel", justify="left").grid(row=3, column=0, sticky="w", pady=(0, 6))

    def _drop(self, event):
        if not self.busy:
            self.add_paths(self.root.tk.splitlist(event.data))
        return "copy"

    def browse_images(self):
        if self.busy:
            return
        paths = filedialog.askopenfilenames(parent=self.root, title="Add images", filetypes=[("Images", FILE_PATTERN), ("All files", "*.*")])
        if paths:
            self.add_paths(paths)

    def browse_folder(self):
        if not self.busy:
            path = filedialog.askdirectory(parent=self.root, title="Add image folder")
            if path:
                self.add_paths([path])

    def add_paths(self, paths):
        if self.busy:
            return
        recursive = self.recursive.get()
        paths = list(paths)
        known = set(self.details)
        self._set_busy(True, "Reading images…", indeterminate=True)

        def work():
            added, errors = [], []
            for path in discover(paths, recursive):
                if self.cancel_event.is_set():
                    break
                if path_key(path) in known:
                    continue
                try:
                    added.append(image_details(path))
                except (OSError, ValueError, Image.DecompressionBombError) as exc:
                    errors.append(f"{path.name}: {exc}")
            return added, errors

        self._worker(work, "added")

    def _worker(self, function, event):
        def run():
            try:
                self.events.put((event, function()))
            except Exception as exc:
                self.events.put(("job_error", str(exc)))
        threading.Thread(target=run, daemon=True, name="image-job").start()

    def _set_busy(self, busy, text=None, indeterminate=False):
        self.busy = busy
        for button in self.mutation_buttons:
            button.state(["disabled" if busy else "!disabled"])
        self.recursive_check.state(["disabled" if busy else "!disabled"])
        self.run_button.state(["disabled" if busy else "!disabled"])
        self.cancel_button.state(["!disabled" if busy else "disabled"])
        self.progress.stop()
        if busy:
            self.cancel_event = threading.Event()
            self.progress.configure(mode="indeterminate" if indeterminate else "determinate", value=0)
            if indeterminate:
                self.progress.start(15)
        else:
            self.progress.configure(mode="determinate")
        if text:
            self.status.set(text)

    def _poll(self):
        if self.closed:
            return
        try:
            for _ in range(100):
                event, payload = self.events.get_nowait()
                self._handle(event, payload)
        except Empty:
            pass
        self.poll_timer = self.root.after(80, self._poll)

    def _handle(self, event, payload):
        if event == "added":
            added, errors = payload
            for details in added:
                key = path_key(details.path)
                if key in self.details:
                    continue
                self.images.append(key)
                self.details[key] = details
                self.tree.insert("", "end", iid=key, values=(details.path.name, f"{details.size[0]}×{details.size[1]}", "Ready"))
            self._set_busy(False, f"Added {len(added)} images" + (f" · {len(errors)} unreadable files" if errors else ""))
            self._update_count()
            if self.images and not self.tree.selection():
                self.tree.selection_set(self.images[0])
            if errors:
                messagebox.showwarning("Some images could not be added", "\n".join(errors[:10]), parent=self.root)
        elif event == "duplicates":
            for path in payload:
                self._remove(path_key(path))
            self._set_busy(False, f"Removed {len(payload)} identical duplicates from the list.")
            self._update_count()
            self.schedule_preview()
        elif event == "progress":
            done, total, result = payload
            self.progress.configure(value=done * 100 / total)
            self.status.set(f"Processing {done}/{total} · {Path(result.source).name}")
            self._show_result(result)
        elif event == "complete":
            self.report = payload
            for result in payload.results:
                self._show_result(result)
            prefix = "Cancelled" if payload.cancelled else "Finished"
            summary = f"{prefix} · {payload.successful} completed · {payload.failed} errors · {payload.elapsed}s"
            if payload.error:
                summary += f" · {payload.error}"
            self._set_busy(False, summary)
            self.progress.configure(value=100 if not payload.cancelled else self.progress["value"])
            self.report_button.state(["!disabled"])
        elif event == "job_error":
            self._set_busy(False, "Operation failed.")
            messagebox.showerror("Image Tools", payload, parent=self.root)
        elif event == "preview":
            generation, data, error = payload
            if generation == self.preview_generation:
                if error:
                    self.preview.clear(f"Preview: {error}")
                else:
                    self.preview.display(data)

    def _show_result(self, result):
        key = path_key(result.source)
        self.results[key] = result
        if key in self.details:
            self.tree.set(key, "status", result.status.title())
            self.tree.item(key, tags=(result.status,))

    def _update_count(self):
        self.count_label.configure(text=f"{len(self.images)} images")

    def _remove(self, key):
        if key in self.details:
            self.images.remove(key)
            self.details.pop(key)
            self.results.pop(key, None)
            self.tree.delete(key)

    def remove_selected(self):
        if not self.busy:
            for key in self.tree.selection():
                self._remove(key)
            self._update_count()
            self.schedule_preview()

    def clear(self):
        if not self.busy:
            for key in list(self.images):
                self._remove(key)
            self._update_count()
            self.schedule_preview()

    def move(self, direction):
        selected = self.tree.selection()
        if self.busy or not selected:
            return
        indices = sorted((self.images.index(key) for key in selected), reverse=direction > 0)
        selected_set = set(selected)
        for index in indices:
            other = index + direction
            if 0 <= other < len(self.images) and self.images[other] not in selected_set:
                self.images[index], self.images[other] = self.images[other], self.images[index]
        for index, key in enumerate(self.images):
            self.tree.move(key, "", index)

    def find_duplicates(self):
        if not self.busy and self.images:
            paths = [self.details[key].path for key in self.images]
            self._set_busy(True, "Comparing image contents…", indeterminate=True)
            self._worker(lambda: duplicate_paths(paths, self.cancel_event), "duplicates")

    def settings_changed(self):
        mode = self.settings.variables["collection", "mode"].get()
        self.run_button.configure(text={"individual": "Export images", "pdf": "Create PDF", "collage": "Create collage", "gif": "Create GIF"}[mode])
        self.schedule_preview()

    def schedule_preview(self):
        self.preview_generation += 1
        if self.preview_timer is not None:
            self.root.after_cancel(self.preview_timer)
        self.preview_timer = self.root.after(300, self._request_preview)

    def _request_preview(self):
        self.preview_timer = None
        selection = self.tree.selection()
        if not selection:
            self.preview.clear("Select an image to preview your edits.")
            return
        try:
            settings = self.settings.read()
        except ValueError as exc:
            self.preview.clear(str(exc))
            return
        key = selection[0]
        if key not in self.details:
            return
        path = self.details[key].path
        generation = self.preview_generation
        if self.preview_future is not None:
            self.preview_future.cancel()
        self.preview.note.configure(text=f"Rendering {path.name}…")
        self.preview_future = self.preview_executor.submit(render_preview, path, settings)

        def done(future):
            if future.cancelled():
                return
            try:
                data = future.result()
                self.events.put(("preview", (generation, data, "")))
            except Exception as exc:
                self.events.put(("preview", (generation, None, str(exc))))
        self.preview_future.add_done_callback(done)

    def browse_output(self):
        path = filedialog.askdirectory(parent=self.root, title="Choose output folder")
        if path:
            self.output_dir.set(path)

    def open_output(self):
        path = Path(self.output_dir.get()).expanduser()
        if not path.is_dir():
            messagebox.showinfo("Output folder", "The output folder will be created when you export.", parent=self.root)
            return
        try:
            if sys.platform == "win32":
                os.startfile(path.resolve())
            else:
                subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path.resolve())])
        except OSError as exc:
            messagebox.showerror("Cannot open folder", str(exc), parent=self.root)

    def process(self):
        if self.busy:
            return
        try:
            settings = self.settings.read()
            if not self.images:
                raise ValueError("Add images first.")
            if not self.output_dir.get().strip():
                raise ValueError("Choose an output folder.")
            if settings.collection.mode == "gif" and len(self.images) < 2:
                raise ValueError("An animated GIF needs at least two images.")
        except ValueError as exc:
            messagebox.showerror("Check export settings", str(exc), parent=self.root)
            return
        paths = [self.details[key].path for key in self.images]
        directory = self.output_dir.get()
        self.results.clear()
        for key in self.images:
            self.tree.set(key, "status", "Queued")
            self.tree.item(key, tags=())
        self._set_busy(True, f"Processing {len(paths)} images…")
        self._worker(lambda: run_batch(paths, directory, settings, self.cancel_event,
                                      lambda done, total, result: self.events.put(("progress", (done, total, result)))), "complete")

    def cancel(self):
        self.cancel_event.set()
        self.cancel_button.state(["disabled"])
        self.status.set("Cancelling after the current image operation…")

    def save_report(self):
        if self.report is None:
            return
        path = filedialog.asksaveasfilename(parent=self.root, title="Save batch report", defaultextension=".json",
                                           initialfile="image-tools-report.json", filetypes=[("JSON report", "*.json")])
        if path:
            try:
                self.report.save(path)
            except OSError as exc:
                messagebox.showerror("Cannot save report", str(exc), parent=self.root)

    def inspect(self):
        selection = self.tree.selection()
        if not selection:
            return
        key = selection[0]
        details = self.details.get(key)
        if details is None:
            return
        rows = [("File", str(details.path)), ("Format", details.format), ("Color mode", details.mode),
                ("Oriented dimensions", f"{details.size[0]} × {details.size[1]} px"),
                ("File size", human_bytes(details.file_bytes)), ("Frames / pages", str(details.frames))]
        try:
            with Image.open(details.path) as image:
                for tag, value in image.getexif().items():
                    label = ExifTags.TAGS.get(tag, f"Tag {tag}")
                    text = f"<{len(value)} bytes>" if isinstance(value, bytes) else str(value)[:500]
                    rows.append((label, text))
        except (OSError, ValueError) as exc:
            rows.append(("Read error", str(exc)))
        result = self.results.get(key)
        if result:
            rows.extend((("Last export", result.status), ("Output", result.output), ("Error", result.error)))
        window = tk.Toplevel(self.root)
        window.title(f"Image info · {details.path.name}")
        window.geometry("760x470")
        text = tk.Text(window, wrap="word", padx=16, pady=12, font=("Segoe UI", 10))
        scrollbar = ttk.Scrollbar(window, command=text.yview)
        text.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        text.pack(fill="both", expand=True)
        text.insert("1.0", "\n\n".join(f"{label}\n{value}" for label, value in rows))
        text.configure(state="disabled")

    def about(self):
        messagebox.showinfo("Image Tools", f"Image Tools {__version__} · EazyFix\n\n"
                            "Batch resize, crop, rotate, convert, enhance and watermark.\n"
                            "Create PDF documents, collages and animated GIFs.\n\n"
                            "Apply a preset or combine tools across the tabs, then export.\n"
                            "JSON presets can also be used from the command line.\n\n"
                            "https://github.com/eazyfixgr/image-tools\nMIT License",
                            parent=self.root)

    def _delete_key(self, event):
        if event.widget == self.tree:
            self.remove_selected()

    def _mousewheel(self, event, direction=None):
        widget = event.widget
        while widget is not None:
            if widget == self.settings:
                tab = self.settings.tabs[self.settings.notebook.tab(self.settings.notebook.select(), "text")]
                tab.canvas.yview_scroll(direction if direction is not None else (-1 if event.delta > 0 else 1), "units")
                return "break"
            widget = getattr(widget, "master", None)

    def close(self):
        if self.busy and not messagebox.askyesno("Close Image Tools", "Cancel the running operation and close?", parent=self.root):
            return
        self.closed = True
        self.cancel_event.set()
        self.preview_executor.shutdown(wait=False, cancel_futures=True)
        if self.preview_timer is not None:
            self.root.after_cancel(self.preview_timer)
        self.root.after_cancel(self.poll_timer)
        self.root.destroy()


def launch():
    drag_and_drop = False
    root = tk.Tk()
    try:
        from tkinterdnd2 import TkinterDnD
        TkinterDnD.require(root)
        drag_and_drop = True
    except (ImportError, tk.TclError, RuntimeError):
        # Standard file/folder import works even when the optional native TkDND
        # library is unavailable (for example, a new system Tk version).
        pass
    ImageToolsApp(root, drag_and_drop)
    root.mainloop()
