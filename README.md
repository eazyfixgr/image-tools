# Image Tools

[![Checks](https://github.com/eazyfixgr/image-tools/actions/workflows/checks.yml/badge.svg)](https://github.com/eazyfixgr/image-tools/actions/workflows/checks.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**An all-in-one, local image toolkit for batch editing and creative exports.**

Resize, crop, convert, enhance and watermark images in one workflow. Create PDF
documents, contact sheets and animated GIFs using the same edits. Use the desktop
app for previews, or reuse its JSON presets from the command line.

No accounts, uploads or cloud services. Images are processed on your computer.

## Γρήγορη εκκίνηση

- **Windows, χωρίς Python:** κατέβασε το `ImageTools-2.0.0-windows.exe` από τα
  [Releases](https://github.com/eazyfixgr/image-tools/releases/latest) και άνοιξέ το.
- **Από τον πηγαίο κώδικα:** εγκατέστησε Python 3.11+ και τρέξε το `setup.bat`.
  Για τις επόμενες εκκινήσεις χρησιμοποίησε το `run.bat`.
- Πρόσθεσε εικόνες ή φακέλους, διάλεξε εργαλεία/preset, όρισε φάκελο αποθήκευσης
  και πάτησε **Export images**. Η καρτέλα **Collections** δημιουργεί PDF, κολάζ ή GIF.
- Τα πρωτότυπα διατηρούνται: αν υπάρχει ήδη το όνομα εξόδου, προστίθεται αρίθμηση.

## Tools

| Tool | Features |
| --- | --- |
| Resize | Percentage, width, height, fit inside a box, crop-to-fill, exact dimensions; optional upscaling |
| Crop | Centered aspect ratio or a pixel rectangle |
| Orientation | Automatic EXIF orientation, clockwise rotation, horizontal/vertical flips |
| Enhance | Brightness, contrast, saturation, sharpness |
| Effects | Grayscale, sepia, invert, auto-contrast |
| Convert & compress | JPEG, PNG, WebP, AVIF, BMP, TIFF, GIF; quality control and lossless WebP |
| Watermark | Text or transparent logo; font, opacity, color, size, position and margins |
| Metadata | Strip metadata by default, optionally preserve supported EXIF/ICC/DPI; image information viewer |
| Rename | Original name, padded sequence numbers and date placeholders |
| PDF | One edited image per page, A4/Letter/image-sized pages, automatic landscape orientation |
| Collage | PNG contact sheet with adjustable grid, cell dimensions, spacing and filename captions |
| Animated GIF | Adjustable frame duration/loops; frames fitted to a common canvas |
| Batch workflow | Folder import, optional recursion, drag & drop, reordering, exact duplicate removal from the list |
| Presets & automation | Built-in web/social presets, JSON import/export, shared command-line pipeline |

The before/after preview uses the actual output encoder for individual images,
including its compressed file size. Collection mode previews the edited image;
the document/grid/frame layout is applied during export.

## Install and run

### Windows executable

Download the standalone `.exe` from
[Releases](https://github.com/eazyfixgr/image-tools/releases/latest). Python is not required.

### Windows from source

Install [Python 3.11 or newer](https://www.python.org/downloads/), with pip enabled.
Double-click **`setup.bat`**. It creates an isolated `.venv`, installs the requirements
and opens the app. After setup, double-click **`run.bat`**.

### Manual setup / macOS / Linux

```sh
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS / Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
python -m image_tools
```

Linux may need its distribution's Tk package (for example `python3-tk` on Ubuntu).
Drag & drop uses `tkinterdnd2`; file/folder browsing remains available if the native
drag-and-drop library cannot load. Windows is the primary distribution target.

Alternatively, `python -m pip install .` installs the `image-tools` command.
The old `python image_resizer.py` entry point is kept for existing shortcuts.

## Desktop workflow

1. **Add images** or **Add folder**, or drop files/folders on the window.
   Enable **Include subfolders** before importing a recursive folder tree.
2. Select a file to inspect the original and edited preview.
3. Apply a built-in preset, or combine edits across the tool tabs.
4. Choose a destination. Use **Collections** to change from individual images
   to PDF, collage or GIF. The arrows under the file list control export order.
5. Export. Progress and per-file status are shown in the window. **Cancel** stops
   after the current image operation. **Save report** writes the results/errors as JSON.

Double-click a file, or use **Image info**, to see metadata and its last export result.
**Remove duplicates** compares file bytes using SHA-256 and keeps the first entry;
it only changes the import list.

### Resize and crop behavior

- `contain` preserves aspect ratio and fits inside the requested width/height.
- `cover` produces an exact canvas by scaling and center cropping.
- `stretch` produces the requested dimensions without preserving aspect ratio.
- Enlarging images is off by default. In `cover`/`stretch`, undersized images are
  centered on the selected background instead of being enlarged.
- Edits run in this order: **EXIF orientation → crop → rotate/flip/enhance → resize → watermark**.

### Rename patterns

| Pattern | Example |
| --- | --- |
| `{name}_edited` | `holiday_edited.jpg` |
| `photo_{num:03d}` | `photo_001.jpg` |
| `{date}_{name}` | `2026-11-29_holiday.jpg` |

Sequence numbering can start at a custom value. Existing filenames are never
overwritten: collisions become `photo_001_001.jpg`, `photo_001_002.jpg`, etc.
Writes are published atomically and incomplete files are removed on failure.

### Formats, transparency and metadata

- **Input:** JPG/JPEG/JFIF, PNG, WebP, AVIF, BMP, GIF, TIF/TIFF.
- **Individual output:** same format, JPG, PNG, WebP, AVIF, BMP, TIFF, GIF.
  JPEG/JFIF and TIF extensions are normalized to `.jpg` and `.tiff`.
- PNG uses lossless optimization; its quality is not controlled by the quality setting.
  Quality applies to JPEG, lossy WebP, AVIF and PDF image encoding.
- JPEG/BMP flatten transparency onto the selected background. GIF has a limited
  palette and binary transparency; animated GIF collections use an opaque background.
- Animated/multipage inputs require **Use first frame** for still-image export.
  Source animation timing and extra TIFF pages are not preserved.
- Metadata is removed by default. **Preserve EXIF / ICC / DPI** retains those
  fields where the output format supports them, including GPS data in EXIF.
  Orientation/dimensions are updated. Other metadata containers are not copied.
  Collection exports omit source metadata.
- AVIF requires a Pillow build with AVIF encoding support; official desktop wheels
  normally provide it. The application reports an error if an encoder is unavailable.

Collection exports are all-or-nothing: a failed source does not silently remove
a page/frame. Individual-image exports keep successful files if another input fails.
Settings and the input list are snapshotted at the start of each export.

To bound memory usage, processing allows at most **60 megapixels per image**,
**20,000 pixels per side**, and **80 megapixels of prepared images per collection**.
For large collections, apply a resize preset or split the inputs into smaller batches.

## Command-line examples

```sh
# Batch web optimization
python -m image_tools batch ./photos -o ./output --recursive --width 1920 --format webp --quality 85

# Square social images, numbered filenames
python -m image_tools batch ./photos -o ./output --width 1080 --height 1080 --resize cover --upscale --format jpg --rename "post_{num:03d}"

# Use all settings from a desktop JSON preset
python -m image_tools batch ./photos -o ./output --preset ./my-preset.json --report ./report.json

# A PDF photo document
python -m image_tools batch ./photos -o ./output --export pdf --name album --width 1600

# A PNG contact sheet
python -m image_tools batch ./photos -o ./output --export collage --columns 4 --name contact-sheet --width 800

# Animated GIF, 250 ms per frame
python -m image_tools batch frame1.png frame2.png frame3.png -o ./output --export gif --width 640 --duration 250

# Full option reference
python -m image_tools batch --help
```

Explicit CLI options override a preset. Exit codes: `0` success, `1` processing
errors/cancellation, `2` invalid input/settings, `130` interrupted by Ctrl+C.

## Development and checks

```sh
python -m pip install -r requirements-dev.txt
python -m ruff check .
python -m unittest discover -s tests -v
```

Desktop tests use a real Tk event loop. On headless Linux, run them with
`xvfb-run -a python -m unittest discover -s tests -v`.
GitHub Actions checks Windows and Linux with Python 3.11 and 3.14.

### Build a Windows executable

Double-click **`build_exe.bat`**, or run:

```powershell
.\build_exe.ps1
```

The builder uses the project `.venv`, installs `requirements-build.txt`, reads the
version from `image_tools/__init__.py` and writes
`release/ImageTools-2.0.0-windows.exe`. Build outputs, environments and generated
PyInstaller specs are ignored by Git. The **Windows executable** workflow can
also build a downloadable Actions artifact manually or on version tags.

### Project layout

```text
image_tools/
  settings.py       Validated settings and presets
  core.py           Image loading and transformations
  output.py         Encoders and atomic output handling
  exports.py        PDF, collage and GIF layouts
  batch.py          Batch processing, cancellation and reports
  files.py          Discovery and exact duplicate detection
  cli.py            Command-line interface
  ui/               Desktop application, tool panels and previews
tests/              Processing, CLI and desktop regression checks
```

## License

[MIT](LICENSE) · Georgios Tsouchnikas / EazyFix
