"""Synthetic EXIF-orientation regression tests for compress(). Local runs without Pillow skip; the hosted smoke job requires Pillow."""
import os
import tempfile
import unittest

try:
    from PIL import Image

    HAVE_PIL = True
except ImportError:
    HAVE_PIL = False

from compress_outgoing_photo import compress


def make_jpeg(path, orientation):
    image = Image.new('RGB', (40, 30), (120, 60, 30))
    exif = Image.Exif()
    exif[0x0112] = orientation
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


if __name__ == '__main__':
    unittest.main()
