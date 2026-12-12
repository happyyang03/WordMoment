"""SettingsActions：应用对应操作，由 App 提供共享状态。"""
import time
from tkinter import messagebox
from .. import config
from ..ui import (apply_ui_font_size, COLORS, THEMES, ThemeSwatch, set_theme,
    repaint_theme, normalize_color, finish_animations)


class SettingsActions:
    def change_theme(self, name):
        previous=dict(COLORS)
        self.theme_id=set_theme(name)
        self.store.set('theme',self.theme_id)
        repaint_theme(self.root,previous)
        self.tree.tag_configure('alternate',background=COLORS['subtle'])
        self.tree.tag_configure('hover',background=COLORS['secondary'])
        self.selection_changed()
        if hasattr(self,'edit_theme_button'):
            self.edit_theme_button.configure(state='normal' if self.theme_id.startswith('custom_') else 'disabled')
        self.notify('主题已应用并保存。')

    def render_theme_choices(self):
        for child in self.theme_grid.winfo_children():child.destroy()
        self.theme_buttons={}
        for index,name in enumerate(THEMES):
            swatch=ThemeSwatch(self.theme_grid,name,lambda key=name:self.change_theme(key))
            swatch.grid(row=index//3,column=index%3,sticky='ew',padx=(0,8),pady=(0,8))
            self.theme_grid.columnconfigure(index%3,weight=1,uniform='themes')
            self.theme_buttons[name]=swatch

    def customize_theme(self,theme_id=None):
        from ..theme_dialog import ThemeDialog
        self.theme_dialog=ThemeDialog(self,theme_id)

    def edit_custom_theme(self):
        if self.theme_id.startswith('custom_'):self.customize_theme(self.theme_id)

    def save_custom_theme(self,name,color,theme_id=None):
        import uuid
        name=name.strip();color=normalize_color(color)
        if not 1<=len(name)<=16:raise ValueError('主题名称请输入 1–16 个字。')
        if any(key!=theme_id and value[0].casefold()==name.casefold() for key,value in THEMES.items()):
            raise ValueError('这个主题名称已存在，请换一个名称。')
        if theme_id is not None and theme_id not in THEMES:raise ValueError('主题已不存在，请重新打开。')
        if theme_id is not None and not theme_id.startswith('custom_'):raise ValueError('内置主题不能修改。')
        if theme_id is None and len(THEMES)>=56:raise ValueError('最多可保存 50 个自定义主题。')
        theme_id=theme_id or 'custom_'+uuid.uuid4().hex
        THEMES[theme_id]=(name,color)
        self.store.set('custom_themes',[{'id':key,'name':value[0],'color':value[1]} for key,value in THEMES.items() if key.startswith('custom_')])
        self.render_theme_choices()
        self.change_theme(theme_id)
        return theme_id

    def set_reduce_motion(self):
        self.root.reduce_motion=bool(self.reduce_motion.get())
        self.store.set('reduce_motion',self.root.reduce_motion)
        if self.root.reduce_motion:
            finish_animations(self.root)
        self.notify('已减少动态效果。' if self.root.reduce_motion else '已开启轻量动态效果。')

    def save(self):
        try:
            values = {k: int(v.get()) for k,v in self.fields.items()}
            bounds = {'ui_font_size':(8,14),'word_font_size':(18,56),'meaning_font_size':(12,28),'interval': (3,3600), 'opacity': (30,100),
                      'width': (360,10000), 'height': (240,10000), 'x': (-100000,100000), 'y': (-100000,100000)}
            if any(not bounds[k][0] <= v <= bounds[k][1] for k,v in values.items()):
                raise ValueError()
        except ValueError:
            messagebox.showerror('设置无效', '请输入范围内的整数，副屏位置可使用负坐标。')
            return
        self.config = values
        self.clamp_geometry()
        for k,v in self.config.items():
            self.store.set(k,v)
            self.fields[k].set(str(v))
        apply_ui_font_size(self.root,values['ui_font_size'])
        self.period = values['interval']
        self.next_at = time.monotonic() + self.period
        self.apply_geometry()
        self.rhythm.set(f'每 {self.period} 秒自动换词\n也可以随时点击“下一词”')
        self.notify('设置已保存。')

    def reset_settings(self):
        self.config=config.default_card_config(self.root)
        self.clamp_geometry()
        self.store.set_many({**self.config,'theme':'black','reduce_motion':False,
                             'mask_english':False,'mask_meaning':False})
        self.mask_english.set(False)
        self.mask_meaning.set(False)
        self._card_revealed.clear()
        self.update_card_masks()
        self.root.reduce_motion=False
        self.reduce_motion.set(False)
        for key,value in self.config.items():self.fields[key].set(str(value))
        apply_ui_font_size(self.root,self.config['ui_font_size'])
        self.period=self.config['interval']
        self.next_at=time.monotonic()+self.period
        self.change_theme('black')
        self.apply_geometry()
        self.rhythm.set(f'每 {self.period} 秒自动换词\n也可以随时点击“下一词”')
        self.notify('已恢复默认主题和参数，词库与学习记录保留。')
