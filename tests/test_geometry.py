import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from wordmoment.geometry import fit_card


class CardGeometryTests(unittest.TestCase):
    def test_left_upper_and_right_monitors(self):
        for x,y in [(-1500,200), (2200,200), (100,-900)]:
            config = dict(x=x,y=y,width=420,height=300)
            fit_card(config, (-1920,-1080,5760,3240))
            self.assertEqual((config['x'],config['y']), (x,y))

    def test_clamps_to_virtual_desktop_after_disconnect(self):
        config = dict(x=-1500,y=-900,width=420,height=300)
        fit_card(config, (0,0,1920,1080))
        self.assertEqual(config, dict(x=0,y=0,width=420,height=300))

    def test_oversized_card_fits_desktop(self):
        config = dict(x=90000,y=90000,width=10000,height=10000)
        fit_card(config, (-1920,0,3840,1080))
        self.assertEqual(config, dict(x=-1920,y=0,width=3840,height=1080))


if __name__ == '__main__':unittest.main()
