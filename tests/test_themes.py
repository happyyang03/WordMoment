from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from wordmoment import ui


class ThemeContrastTests(unittest.TestCase):
    def test_white_text_remains_readable_in_all_themes(self):
        original=ui.CURRENT_THEME
        def luminance(hexcolor):
            values=[int(hexcolor[i:i+2],16)/255 for i in (1,3,5)]
            rgb=[v/12.92 if v<=0.04045 else ((v+0.055)/1.055)**2.4 for v in values]
            return sum(v*w for v,w in zip(rgb,(0.2126,0.7152,0.0722)))
        try:
            for name in ui.THEMES:
                ui.set_theme(name)
                with self.subTest(theme=name):
                    self.assertEqual(ui.COLORS['background'],'#ffffff')
                    self.assertGreaterEqual(1.05/(luminance(ui.COLORS['primary'])+0.05),4.5)
        finally:ui.set_theme(original)


class CustomThemeTests(unittest.TestCase):
    def tearDown(self):
        ui.load_custom_themes([]);ui.set_theme('black')

    def test_hex_normalization_and_rejection(self):
        self.assertEqual(ui.normalize_color('  #AbC  '),'#aabbcc')
        self.assertEqual(ui.normalize_color('005CB9'),'#005cb9')
        for invalid in ('##fff','#ff','red','#1234567','12345g',None):
            with self.subTest(value=invalid),self.assertRaises(ValueError):ui.normalize_color(invalid)

    def test_corrupt_saved_themes_do_not_break_startup(self):
        ui.load_custom_themes([None,{}, {'id':'black','name':'覆盖','color':'#fff'},
            {'id':'custom_bad','name':'坏颜色','color':'wrong'},
            {'id':'custom_ok','name':'薄荷','color':'#cfe'}])
        self.assertEqual(ui.THEMES['black'],ui.BUILTIN_THEMES['black'])
        self.assertEqual(ui.THEMES['custom_ok'],('薄荷','#ccffee'))
        self.assertNotIn('custom_bad',ui.THEMES)
        self.assertEqual(ui.set_theme({'bad':'setting'}),'black')

    def test_light_and_dark_custom_theme_text_contrast(self):
        for color in ('#ffffff','#000000','#ccffee','#ffea00','#808080','#777777','#005cb9'):
            ui.load_custom_themes([{'id':'custom_test','name':'测试','color':color}])
            ui.set_theme('custom_test')
            a,b=sorted((ui.luminance(color),ui.luminance(ui.COLORS['primary_fg'])))
            with self.subTest(color=color):self.assertGreaterEqual((b+.05)/(a+.05),4.5)
            self.assertEqual(ui.COLORS['background'],'#ffffff')
            self.assertNotEqual(ui.COLORS['border'],'#ffffff')


if __name__=='__main__':unittest.main()

