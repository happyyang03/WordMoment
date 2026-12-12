"""Ensure Windows can select native small icon sizes instead of enlarging a bitmap."""
from pathlib import Path
import struct
import unittest


class IconAssetTests(unittest.TestCase):
    def test_tray_icon_contains_valid_png_frames_for_common_scales(self):
        path = Path(__file__).resolve().parents[1] / 'src/wordmoment/assets/icon-tray.ico'
        data = path.read_bytes()
        reserved, kind, count = struct.unpack_from('<HHH', data)
        self.assertEqual((reserved, kind), (0, 1))
        sizes = set()
        for index in range(count):
            width, height, _, _, planes, bits, length, offset = struct.unpack_from('<BBBBHHII', data, 6 + 16 * index)
            size = (width or 256, height or 256)
            frame = data[offset:offset+length]
            self.assertEqual(len(frame), length)
            self.assertEqual(frame[:8], b'\x89PNG\r\n\x1a\n')
            self.assertEqual(struct.unpack_from('>II', frame, 16), size)
            self.assertEqual((planes, bits), (1, 32))
            sizes.add(size[0])
        self.assertTrue({16, 20, 24, 32, 40, 48, 64, 96, 128, 256} <= sizes)
