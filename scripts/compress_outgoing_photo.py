"""Compress a photo to fit the bridge limits. Needs Pillow (not part of CI). Usage: IN.jpg OUT.jpg"""
from contextlib import closing
import sys
from outgoing_photo_limits import MAX_BYTES, MAX_PIXELS, MAX_SIDE, check_bridge_limits


def compress(src, dst):
    from PIL import Image, ImageOps
    with closing(Image.open(src)) as source, closing(ImageOps.exif_transpose(source)) as oriented:
        rgb = oriented.convert('RGB')
    with closing(rgb):
        scale = min(1.0, MAX_SIDE / max(rgb.size), (MAX_PIXELS * 0.75 / (rgb.size[0] * rgb.size[1])) ** 0.5)
        if scale >= 1.0:
            return _write_jpeg(rgb, dst)
        resized = rgb.resize((max(1, int(rgb.size[0] * scale)), max(1, int(rgb.size[1] * scale))))
    with closing(resized):
        return _write_jpeg(resized, dst)


def _write_jpeg(image, dst):
    for quality in (88, 82, 76, 70, 62, 55):
        image.save(dst, 'JPEG', quality=quality, optimize=True)
        with open(dst, 'rb') as output:
            data = output.read()
        if len(data) <= MAX_BYTES * 0.95:
            return check_bridge_limits(data)
    raise ValueError('photo cannot be compressed under the bridge limit')


if __name__ == '__main__':
    print(compress(sys.argv[1], sys.argv[2]))
