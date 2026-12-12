"""CardActions：应用对应操作，由 App 提供共享状态。"""
import ctypes
import logging
import sqlite3
import sys
import time
import tkinter as tk
from .. import config
from ..ui import FONT
from ..geometry import desktop_bounds, fit_card
from ..card_views import build_floating


class CardActions:
    def save_card_masks(self):
        self.store.set_many({'mask_english':self.mask_english.get(),
                             'mask_meaning':self.mask_meaning.get()})
        self._card_revealed.clear()
        self.update_card_masks()
        self.notify('卡片遮盖设置已保存，点击遮盖区域可显示内容。')

    def update_card_masks(self):
        if self.card is None:
            return
        for part, variable, widget in (
                ('english',self.mask_english,self.word_mask),
                ('meaning',self.mask_meaning,self.meaning_mask)):
            if variable.get() and part not in self._card_revealed:
                widget.place(x=0,y=0,relwidth=1,relheight=1,bordermode='outside')
                widget.lift()
            else:
                widget.place_forget()

    def reveal_card_part(self, part):
        self._card_revealed.add(part)
        self.update_card_masks()
        return 'break'

    def clamp_geometry(self):
        fit_card(self.config, desktop_bounds(self.root))

    def apply_geometry(self):
        self.clamp_geometry()
        if self.card:
            c = self.config
            self.card.geometry(f"{c['width']}x{c['height']}+{c['x']}+{c['y']}")
            self.card.attributes('-alpha', c['opacity']/100)
            self.word_label.configure(wraplength=c['width']-40,font=(FONT,-c['word_font_size'],'bold'))
            self.meaning_label.configure(font=(FONT,-c['meaning_font_size']))

    def drag_start(self, event):
        self.drag = (event.x_root, event.y_root, self.config['x'], self.config['y'])

    def drag_move(self, event):
        x,y,cx,cy = self.drag
        self.config['x'], self.config['y'] = cx+event.x_root-x, cy+event.y_root-y
        self.apply_geometry()

    def drag_end(self, event):
        self.save_card_geometry()

    def save_card_geometry(self):
        values = {key: self.config[key] for key in ('x','y','width','height')}
        self.store.set_many(values)
        for key, value in values.items():
            self.fields[key].set(str(value))

    def reset_card_geometry(self):
        defaults = config.default_card_config(self.root)
        self.config.update({key: defaults[key] for key in ('x','y','width','height')})
        self.apply_geometry()
        self.save_card_geometry()
        self.notify('卡片位置与大小已复位。')

    def resize_start(self, event, direction):
        self._resize = (direction, event.x_root, event.y_root, dict(self.config))
        self._resize_grip = event.widget
        event.widget.grab_set()
        return 'break'

    def resize_move(self, event):
        direction, x, y, original = self._resize
        dx, dy = event.x_root-x, event.y_root-y
        if 'e' in direction or 'w' in direction:
            width = max(360, min(10000, original['width'] + (dx if 'e' in direction else -dx)))
            self.config['width'] = width
            self.config['x'] = original['x'] + original['width'] - width if 'w' in direction else original['x']
        if 's' in direction or 'n' in direction:
            height = max(240, min(10000, original['height'] + (dy if 's' in direction else -dy)))
            self.config['height'] = height
            self.config['y'] = original['y'] + original['height'] - height if 'n' in direction else original['y']
        self.apply_geometry()
        return 'break'

    def resize_end(self, event):
        self._resize_grip.grab_release()
        self.save_card_geometry()
        return 'break'

    def update_display_controls(self):
        self.display_enabled.set(self.card_enabled)
        for toggle in (self.header_toggle,self.settings_toggle):
            toggle.configure(text='隐藏卡片' if self.card_enabled else '显示卡片')
        if not self.card_enabled:
            self.status.set('卡片已关闭，打开“展示单词卡片”即可开始。')
        elif not self.can_display:
            self.status.set('词库为空，请先添加单词。' if not self.library_size else '当前词库已全部标熟，可换一本词库或撤销标熟。')
        elif self.card and self.card.winfo_viewable():
            self.status.set('卡片展示中 · 自动轮换，也可手动切换下一词。')
        else:
            self.status.set('卡片已开启，正在准备展示…')

    def set_card_enabled(self,enabled):
        self.card_enabled=bool(enabled)
        self.store.set('card_enabled',self.card_enabled)
        self.update_display_controls()
        if self.card_enabled:
            self.show_word()
        else:
            self.hide()
        self.notify('已开启单词卡片。' if self.card_enabled else '已关闭单词卡片。')

    def toggle_card(self):
        self.set_card_enabled(not self.card_enabled)

    def next_word(self):
        if self.card_enabled:self.show_word()

    def background(self):
        self.root.iconify()

    def hide(self):
        if self.card:
            self.card.withdraw()

    def close_card(self):
        self.set_card_enabled(False)

    def show_word(self):
        if not self.card_enabled or self.dialogs:
            return
        word = self.store.choose(self.last_id, self.active_library)
        if word is None:
            self.hide()
            self.status.set('没有待展示单词，可在列表撤销标熟或导入新词。')
            self.next_at = time.monotonic() + self.period
            return
        if self.card is None:
            self.card = tk.Toplevel(self.root, takefocus=False)
            self.card.withdraw()
            self.card.overrideredirect(True)
            self.card.attributes('-topmost', True)
            if sys.platform == 'win32':
                self.card.attributes('-toolwindow', True)
            build_floating(self)
        self.word_label.configure(text=word[1])
        self.meaning_label.configure(state='normal')
        self.meaning_label.delete('1.0', 'end')
        self.meaning_label.insert('1.0', word[2])
        self.meaning_label.configure(state='disabled')
        self._card_revealed.clear()
        self.update_card_masks()
        self.priority_button.configure(text='取消重点' if word[4] else '重点关注')
        self.apply_geometry()
        if sys.platform == 'win32':
            # Tk can recreate its Windows wrapper after alpha/geometry changes.
            self.card.update_idletasks()
            user32 = ctypes.windll.user32
            user32.GetParent.argtypes = [ctypes.c_void_p]
            user32.GetParent.restype = ctypes.c_void_p
            self.hwnd = user32.GetParent(ctypes.c_void_p(self.card.winfo_id()))
            handle = ctypes.c_void_p(self.hwnd)
            user32.SetWindowLongW(handle, -20, user32.GetWindowLongW(handle, -20) | 0x08000000)
        self.card.deiconify()
        if sys.platform == 'win32':
            ctypes.windll.user32.SetWindowPos(ctypes.c_void_p(self.hwnd), ctypes.c_void_p(-1), 0, 0, 0, 0, 0x0013)
        self.last_id = word[0]
        self.store.record(word[0])
        self.next_at = time.monotonic() + self.period
        self.refresh(update_list=False)

    def tick(self):
        delay = config.CARD_TICK_MS
        try:
            now = time.monotonic()
            if now >= self.next_maintenance:
                self.next_maintenance = now + config.MAINTENANCE_INTERVAL
                self._run_maintenance('周期维护')
            if not self.dialogs:
                self.update_display_controls()
                if not self.card_enabled or not self.can_display:
                    self.hide()
                elif now >= self.next_at or not self.card or not self.card.winfo_viewable():
                    self.show_word()
            self._tick_error = False
        except (OSError, ValueError, sqlite3.Error) as exc:
            delay = 5000
            if not getattr(self, '_tick_error', False):
                logging.getLogger(__name__).exception('卡片刷新失败')
                self.notify('卡片暂时无法更新，稍后自动重试；可查看日志。')
            self._tick_error = True
        finally:
            self.timer_id = self.root.after(delay, self.tick)
