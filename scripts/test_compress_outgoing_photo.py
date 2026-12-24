"""Synthetic EXIF-orientation regression tests for compress(). Local runs without Pillow skip; the hosted smoke job requires Pillow."""
import os
import tempfile
import unittest
from contextlib import ExitStack
from unittest.mock import patch

try:
    from PIL import Image, ImageOps

    HAVE_PIL = True
except ImportError:
    HAVE_PIL = False

import compress_outgoing_photo
from compress_outgoing_photo import compress


def make_jpeg(path, orientation):
    exif = Image.Exif()
    exif[0x0112] = orientation
    with Image.new('RGB', (40, 30), (120, 60, 30)) as image:
        image.save(path, 'JPEG', exif=exif)


@unittest.skipUnless(HAVE_PIL, 'Pillow not installed')
class CompressOrientationTests(unittest.TestCase):
    def test_orientation_6_produces_portrait_pixels(self):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, 'in.jpg')
            dst = os.path.join(d, 'out.jpg')
            make_jpeg(src, 6)  # Rotate 90 CW: stored 40x30 landscape, displays 30x40 portrait
            compress(src, dst)
            with Image.open(dst) as result:
                self.assertGreater(result.size[1], result.size[0])

    def test_orientation_1_keeps_landscape_pixels(self):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, 'in.jpg')
            dst = os.path.join(d, 'out.jpg')
            make_jpeg(src, 1)
            compress(src, dst)
            with Image.open(dst) as result:
                self.assertGreater(result.size[0], result.size[1])

    def test_output_carries_no_orientation_tag(self):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, 'in.jpg')
            dst = os.path.join(d, 'out.jpg')
            make_jpeg(src, 6)
            compress(src, dst)
            with Image.open(dst) as result:
                self.assertNotIn(0x0112, result.getexif())


@unittest.skipUnless(HAVE_PIL, 'Pillow not installed')
class CompressResourceTests(unittest.TestCase):
    def check_resource_cleanup(self, *, byte_budget, expected_reads):
        images = {stage: [] for stage in ('source', 'transpose', 'rgb', 'resize')}
        reads = []

        def track(function, seen):
            def wrapped(*args, **kwargs):
                obj = function(*args, **kwargs)
                seen.append(obj)  # Keep it alive; collection must not make the test pass.
                return obj
            return wrapped

        with tempfile.TemporaryDirectory() as d, ExitStack() as probes:
            src = os.path.join(d, 'source.jpg')
            dst = os.path.join(d, 'result.jpg')
            make_jpeg(src, 6)
            for owner, name, stage in ((Image, 'open', 'source'), (ImageOps, 'exif_transpose', 'transpose'),
                                       (Image.Image, 'convert', 'rgb'), (Image.Image, 'resize', 'resize')):
                probes.enter_context(patch.object(owner, name, track(getattr(owner, name), images[stage])))
            probes.enter_context(patch.object(compress_outgoing_photo, 'open', track(open, reads), create=True))
            probes.enter_context(patch.object(compress_outgoing_photo, 'MAX_SIDE', 20))
            probes.enter_context(patch.object(compress_outgoing_photo, 'MAX_BYTES', byte_budget))
            try:
                if byte_budget:
                    self.assertEqual(compress(src, dst), (15, 20))
                else:
                    with self.assertRaisesRegex(ValueError, 'photo cannot be compressed under the bridge limit'):
                        compress(src, dst)
                self.assertEqual(len(reads), expected_reads)
                self.assertTrue(all(handle.closed for handle in reads), 'output readers must close at every quality')
                for stage, captured in images.items():
                    with self.subTest(stage=stage):
                        self.assertEqual(len(captured), 1)
                        with self.assertRaises(ValueError):
                            captured[0].getpixel((0, 0))
            finally:
                # Clean up even when testing a version without explicit closes.
                for captured in images.values():
                    for image in captured:
                        image.close()
                for handle in reads:
                    handle.close()

    def test_resources_close_after_successful_resize(self):
        self.check_resource_cleanup(byte_budget=1_100_000, expected_reads=1)

    def test_resources_close_after_all_quality_attempts_fail(self):
        self.check_resource_cleanup(byte_budget=0, expected_reads=6)


if __name__ == '__main__':
    unittest.main()
