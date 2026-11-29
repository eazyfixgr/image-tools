# Changelog

## 2.0.0 — 2026-11-29

### All-in-one image toolkit

- Rebuilt the desktop application with a file library, resizable before/after
  previews and five scrollable tool tabs.
- Added aspect-ratio and pixel-box crop, contain/cover resize, rotation/flips,
  brightness/contrast/saturation/sharpness and image effects.
- Added text/logo watermarks with custom fonts, positioning and transparency.
- Added AVIF, BMP, TIFF and GIF outputs alongside JPEG, PNG and WebP.
- Added multipage PDF documents, PNG collages/contact sheets and animated GIFs.
- Added metadata inspection, default metadata removal and optional EXIF/ICC/DPI retention.
- Added folder import, recursion, image ordering and exact duplicate detection.
- Added web/social presets, JSON preset import/export, a command-line interface
  and installable Python packaging.

### Reliability and repository maintenance

- Split the processing engine, exporters, settings and desktop interface into
  focused modules.
- Correct EXIF orientation and handle transparency when converting to JPEG/BMP.
- Reserve unique output filenames, publish completed files atomically and remove
  incomplete artifacts on failure/cancellation.
- Snapshot settings before starting worker threads; pass UI updates through a queue.
- Add cancellation, per-file status and JSON batch reports.
- Process PDF page canvases incrementally to limit memory growth.
- Consolidate Windows setup/run scripts, remove redundant installers and obsolete
  documentation, and exclude build outputs/environments from source control.
- Add processing/CLI/desktop regression tests, Windows/Linux checks and a Windows
  executable build workflow.

## 1.0.0

- Initial image resizer with compression, conversion, batch rename and drag & drop.
