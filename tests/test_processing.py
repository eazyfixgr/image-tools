"""Regression checks for destructive/cross-format edge cases."""

from io import BytesIO
from pathlib import Path
import tempfile
import threading
import unittest

from PIL import Image, ImageChops
from pypdf import PdfReader

from image_tools.batch import run_batch
from image_tools.core import load_image, transform
from image_tools.exports import Cancelled, write_collection
from image_tools.files import discover, duplicate_paths
from image_tools.output import atomic_output, encoded_image, resolve_format
from image_tools.settings import Settings, load_preset, render_name, save_preset


class ProcessingTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="image-tools-test-")
        self.addCleanup(self.temporary.cleanup)
        # Windows runners expose TEMP through an 8.3 alias; compare canonical paths.
        self.directory = Path(self.temporary.name).resolve()
        self.source = self.directory / "source.png"
        image = Image.new("RGBA", (120, 80), (200, 50, 20, 255))
        image.paste((0, 0, 0, 0), (0, 0, 20, 20))
        image.save(self.source)
        self.output = self.directory / "output"

    def test_existing_source_and_outputs_are_never_overwritten(self):
        original = self.source.read_bytes()
        settings = Settings()
        settings.output.rename = "{name}"
        first = run_batch([self.source], self.directory, settings)
        second = run_batch([self.source], self.directory, settings)
        self.assertEqual(first.successful, 1)
        self.assertEqual(second.successful, 1)
        self.assertEqual(self.source.read_bytes(), original)
        self.assertNotEqual(first.outputs, second.outputs)
        self.assertTrue(Path(first.outputs[0]).exists())
        self.assertTrue(Path(second.outputs[0]).exists())

    def test_atomic_failure_removes_incomplete_files(self):
        with self.assertRaisesRegex(OSError, "encoder failed"):
            with atomic_output(self.output, "test", ".png") as (temporary, target):
                temporary.write_bytes(b"incomplete")
                raise OSError("encoder failed")
        self.assertEqual(list(self.output.iterdir()), [])

    def test_alpha_flattens_correctly_in_jpeg_and_bmp(self):
        image, metadata = load_image(self.source)
        settings = Settings()
        settings.output.background = "#00ff00"
        for format in ("jpg", "bmp"):
            with self.subTest(format=format):
                encoded = encoded_image(image, format, settings.output, metadata)
                with Image.open(BytesIO(encoded)) as result:
                    red, green, blue = result.getpixel((5, 5))
                    self.assertGreater(green, 220)
                    self.assertLess(red, 30)
                    self.assertLess(blue, 30)

    def test_transparency_survives_supported_lossless_formats_and_effects(self):
        image, metadata = load_image(self.source)
        settings = Settings()
        settings.adjust.effect = "sepia"
        settings.adjust.contrast = 1.3
        transformed = transform(image, settings)
        self.assertIsNone(ImageChops.difference(image.getchannel("A"), transformed.getchannel("A")).getbbox())
        settings.output.lossless_webp = True
        for format in ("png", "webp", "tiff", "gif"):
            with self.subTest(format=format):
                resolve_format(self.source, format)
                data = encoded_image(transformed, format, settings.output, metadata)
                with Image.open(BytesIO(data)) as result:
                    self.assertEqual(result.size, (120, 80))
                    self.assertEqual(result.convert("RGBA").getpixel((5, 5))[3], 0)

    def test_avif_round_trip_when_encoder_available(self):
        Image.init()
        if "AVIF" not in Image.SAVE:
            self.skipTest("AVIF encoder unavailable")
        image, metadata = load_image(self.source)
        encoded = encoded_image(image, "avif", Settings().output, metadata)
        with Image.open(BytesIO(encoded)) as result:
            self.assertEqual(result.size, image.size)
            self.assertEqual(result.convert("RGBA").getpixel((5, 5))[3], 0)

    def test_exif_orientation_is_applied_and_metadata_is_opt_in(self):
        path = self.directory / "oriented.jpg"
        exif = Image.Exif()
        exif[274] = 6
        exif[271] = "Test camera"
        Image.new("RGB", (120, 80), "red").save(path, exif=exif, dpi=(144, 144))
        image, metadata = load_image(path)
        self.assertEqual(image.size, (80, 120))
        settings = Settings()
        settings.resize.mode = "width"
        settings.resize.width = 40
        image = transform(image, settings)
        for format in ("jpg", "png", "webp", "tiff"):
            with self.subTest(format=format):
                stripped = encoded_image(image, format, settings.output, metadata)
                with Image.open(BytesIO(stripped)) as result:
                    self.assertNotIn(271, result.getexif())
                settings.output.preserve_metadata = True
                preserved = encoded_image(image, format, settings.output, metadata)
                with Image.open(BytesIO(preserved)) as result:
                    self.assertEqual(result.getexif().get(271), "Test camera")
                    self.assertEqual(result.getexif().get(274), 1)
                    self.assertEqual(result.getexif().get(256), 40)
                    self.assertEqual(result.getexif().get(257), 60)
                settings.output.preserve_metadata = False

    def test_center_crop_and_clockwise_rotation_use_oriented_dimensions(self):
        settings = Settings()
        settings.crop.mode = "box"
        settings.crop.x, settings.crop.y = 20, 10
        settings.crop.width, settings.crop.height = 40, 30
        settings.adjust.rotate = 90
        image, _ = load_image(self.source)
        self.assertEqual(transform(image, settings).size, (30, 40))
        settings.crop.x = 100
        with self.assertRaisesRegex(ValueError, "Crop rectangle"):
            transform(image, settings)

    def test_resize_preserves_ratio_and_respects_upscale_setting(self):
        image, _ = load_image(self.source)
        settings = Settings()
        settings.resize.mode = "contain"
        settings.resize.width, settings.resize.height = 90, 90
        self.assertEqual(transform(image, settings).size, (90, 60))
        settings.resize.width, settings.resize.height = 240, 240
        self.assertEqual(transform(image, settings).size, (120, 80))
        settings.resize.upscale = True
        self.assertEqual(transform(image, settings).size, (240, 160))
        settings.resize.mode = "cover"
        self.assertEqual(transform(image, settings).size, (240, 240))

    def test_small_cover_uses_background_without_enlarging_pixels(self):
        image = Image.new("RGBA", (10, 10), "red")
        settings = Settings()
        settings.resize.mode = "cover"
        settings.resize.width, settings.resize.height = 20, 20
        settings.output.background = "#0000ff"
        result = transform(image, settings)
        self.assertEqual(result.size, (20, 20))
        self.assertEqual(result.getpixel((0, 0)), (0, 0, 255, 255))
        self.assertEqual(result.getpixel((10, 10)), (255, 0, 0, 255))

    def test_watermark_preserves_image_size_and_honors_opacity(self):
        image = Image.new("RGBA", (200, 100), "black")
        settings = Settings()
        settings.watermark.enabled = True
        settings.watermark.text = "TEST"
        settings.watermark.position = "center"
        settings.watermark.font_size = 24
        result = transform(image, settings)
        self.assertEqual(result.size, image.size)
        self.assertIsNotNone(ImageChops.difference(image.convert("RGB"), result.convert("RGB")).getbbox())
        settings.watermark.opacity = 0
        self.assertIsNone(ImageChops.difference(image, transform(image, settings)).getbbox())

    def test_corrupt_input_is_reported_and_batch_continues(self):
        corrupt = self.directory / "broken.png"
        corrupt.write_bytes(b"this is not an image")
        report = run_batch([corrupt, self.source], self.output, Settings())
        self.assertEqual(report.failed, 1)
        self.assertEqual(report.successful, 1)
        self.assertTrue(report.results[0].error)

    def test_cancellation_keeps_finished_outputs_and_marks_remaining_inputs(self):
        other = self.directory / "other.png"
        Image.new("RGB", (60, 60), "blue").save(other)
        cancel = threading.Event()
        report = run_batch([self.source, other], self.output, Settings(), cancel,
                           progress=lambda *_: cancel.set())
        self.assertTrue(report.cancelled)
        self.assertEqual(report.successful, 1)
        self.assertEqual(report.results[1].status, "cancelled")
        self.assertEqual(len(list(self.output.iterdir())), 1)

    def test_animated_input_requires_explicit_first_frame_choice(self):
        path = self.directory / "animated.gif"
        frames = [Image.new("RGB", (50, 50), color) for color in ("red", "blue")]
        frames[0].save(path, save_all=True, append_images=frames[1:], duration=100)
        settings = Settings()
        self.assertEqual(run_batch([path], self.output, settings).failed, 1)
        settings.output.first_frame = True
        report = run_batch([path], self.output, settings)
        self.assertEqual(report.successful, 1)
        with Image.open(report.outputs[0]) as result:
            self.assertEqual(result.n_frames, 1)

    def test_pdf_collage_and_gif_export_real_files_with_correct_layout(self):
        paths = [self.source]
        for index, color in enumerate(("blue", "green")):
            path = self.directory / f"{index}.png"
            Image.new("RGB", (60 + index * 10, 40), color).save(path)
            paths.append(path)
        settings = Settings()
        for mode in ("pdf", "collage", "gif"):
            with self.subTest(mode=mode):
                settings.collection.mode = mode
                report = run_batch(paths, self.output, settings)
                self.assertEqual(report.error, "")
                self.assertEqual(report.successful, 3)
                output = Path(report.outputs[0])
                if mode == "pdf":
                    data = output.read_bytes()
                    self.assertTrue(data.startswith(b"%PDF"))
                    reader = PdfReader(output)
                    self.assertEqual(len(reader.pages), 3)
                    # Landscape source images produce landscape A4 pages.
                    self.assertGreater(float(reader.pages[0].mediabox.width), float(reader.pages[0].mediabox.height))
                else:
                    with Image.open(output) as image:
                        if mode == "gif":
                            self.assertEqual(image.n_frames, 3)
                            self.assertEqual(image.size, (120, 80))
                            self.assertEqual(image.info["duration"], 200)
                        else:
                            self.assertEqual(image.size, (1520, 432))

    def test_collection_failure_does_not_silently_omit_a_page(self):
        bad = self.directory / "bad.jpg"
        bad.write_bytes(b"bad")
        settings = Settings()
        settings.collection.mode = "pdf"
        report = run_batch([self.source, bad], self.output, settings)
        self.assertTrue(report.error)
        self.assertEqual(report.outputs, [])
        self.assertEqual(report.results[0].status, "not exported")
        self.assertEqual(list(self.output.iterdir()), [])

    def test_cancelled_collection_has_no_partial_artifact(self):
        settings = Settings()
        settings.collection.mode = "pdf"
        cancel = threading.Event()
        cancel.set()
        image, _ = load_image(self.source)
        with self.assertRaises(Cancelled):
            write_collection([image], ["source"], self.output, settings, cancel)
        self.assertFalse(self.output.exists())

    def test_presets_round_trip_and_reject_invalid_or_unknown_settings(self):
        settings = Settings()
        settings.watermark.text = "Δοκιμή εικόνας"
        path = self.directory / "preset.json"
        save_preset(path, settings)
        self.assertEqual(load_preset(path), settings)
        for payload in ({"output": {"typo": 1}}, {"resize": {"width": -1}},
                        {"resize": {"width": True}}, {"adjust": {"brightness": float("nan")}}):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                Settings.from_dict(payload)

    def test_rename_patterns_are_portable_and_cannot_escape_output_folder(self):
        self.assertEqual(render_name("{name}_{num:03d}_{date}", "photo", 7, "2026-01-01"), "photo_007_2026-01-01")
        for pattern in ("../escape", "C:\\escape", "CON", "{name.__class__}", "{num:0999999d}", "{unknown}", "{name!r}", "trailing."):
            with self.subTest(pattern=pattern), self.assertRaises(ValueError):
                render_name(pattern, "name", 1, "2026-01-01")

    def test_folder_discovery_and_duplicates_keep_first_copy(self):
        nested = self.directory / "nested"
        nested.mkdir()
        duplicate = nested / "copy.PNG"
        duplicate.write_bytes(self.source.read_bytes())
        self.assertEqual(list(discover([self.directory])), [self.source])
        found = list(discover([self.directory, self.source], recursive=True))
        self.assertEqual(len(found), 2)
        self.assertEqual(duplicate_paths([self.source, duplicate]), [duplicate])


if __name__ == "__main__":
    unittest.main()
