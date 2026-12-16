"""Compress a photo to fit the bridge limits. Needs Pillow (not part of CI). Usage: IN.jpg OUT.jpg"""
import sys
from outgoing_photo_limits import MAX_BYTES, MAX_PIXELS, MAX_SIDE, check_bridge_limits


def compress(src, dst):
    from PIL import Image, ImageOps
    image = ImageOps.exif_transpose(Image.open(src)).convert('RGB')
    scale = min(1.0, MAX_SIDE / max(image.size), (MAX_PIXELS * 0.75 / (image.size[0] * image.size[1])) ** 0.5)
    if scale < 1.0:
        image = image.resize((max(1, int(image.size[0] * scale)), max(1, int(image.size[1] * scale))))
    for quality in (88, 82, 76, 70, 62, 55):
        image.save(dst, 'JPEG', quality=quality, optimize=True)
        data = open(dst, 'rb').read()
        if len(data) <= MAX_BYTES * 0.95:
            return check_bridge_limits(data)
    raise ValueError('photo cannot be compressed under the bridge limit')


if __name__ == '__main__':
    print(compress(sys.argv[1], sys.argv[2]))
