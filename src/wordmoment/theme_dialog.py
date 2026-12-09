"""Named custom palettes and a Windows desktop eyedropper, standard library only."""
import ctypes
import sys
import tkinter as tk
from tkinter import colorchooser
from .import_dialogs import Dialog
from .ui import Button, Input, label, THEMES, normalize_color, foreground_for, blend


def screen_pixel(x,y):
    user32,gdi32=ctypes.windll.user32,ctypes.windll.gdi32
    user32.GetDC.argtypes=[ctypes.c_void_p];user32.GetDC.restype=ctypes.c_void_p
    user32.ReleaseDC.argtypes=[ctypes.c_void_p,ctypes.c_void_p]
    gdi32.GetPixel.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_int]
    gdi32.GetPixel.restype=ctypes.c_uint32
    dc=user32.GetDC(None)
    if not dc:raise OSError('无法读取屏幕颜色。')
    try:
        value=gdi32.GetPixel(dc,x,y)
        if value==0xffffffff:raise OSError('无法读取此位置，请重新取色。')
        return f'#{value & 255:02x}{(value>>8) & 255:02x}{(value>>16) & 255:02x}'
    finally:user32.ReleaseDC(None,dc)


class ThemeDialog(Dialog):
    def __init__(self,app,theme_id=None):
        super().__init__(app,'编辑主题' if theme_id else '自定义主题',width=520,height=480)
        self.theme_id=theme_id
        name,color=THEMES.get(theme_id,('', '#005cb9'))
        self.name=tk.StringVar(value=name);self.color=tk.StringVar(value=color.upper())
        self.error=tk.StringVar();self.picker=None;self.sample_job=None
        label(self.body,'为喜欢的颜色起个名字',17,'bold').pack(anchor='w',pady=(0,16))
        label(self.body,'主题名称（1–16 个字）',9).pack(anchor='w')
        self.name_input=Input(self.body,textvariable=self.name)
        self.name_input.pack(fill='x',pady=(6,14))
        label(self.body,'颜色编码',9).pack(anchor='w')
        self.color_input=Input(self.body,textvariable=self.color)
        self.color_input.pack(fill='x',pady=(6,10))
        tools=tk.Frame(self.body,bg='white');tools.pack(fill='x')
        self.palette_button=Button(tools,text='调色板',command=self.choose,compact=True)
        self.palette_button.pack(side='left')
        self.pipette_button=Button(tools,text='取色笔',command=self.pick,compact=True)
        self.pipette_button.pack(side='left',padx=8)
        if sys.platform!='win32':
            self.pipette_button.configure(state='disabled')
            label(self.body,'屏幕取色目前支持 Windows；可使用调色板。',8,muted=True).pack(anchor='w',pady=5)
        label(self.body,'取色笔：点击屏幕取色，按 Esc 取消。',8,muted=True).pack(anchor='w',pady=(8,0))
        self.preview=tk.Label(self.body,text='Aa  词刻 · 颜色预览',padx=16,pady=16,anchor='w')
        self.preview.theme_static=True
        self.preview.pack(fill='x',pady=(14,6))
        label(self.body,textvariable=self.error,size=9,wraplength=450).pack(anchor='w')
        label(self.body,'支持 #RRGGBB 或三位简写；保存后应用，取消不更改主题。',8,muted=True,wraplength=450).pack(anchor='w',pady=8)
        Button(self.footer,text='取消',variant='ghost',command=self.close).pack(side='right',padx=8)
        self.save_button=Button(self.footer,text='保存并应用',variant='primary',command=self.save)
        self.save_button.pack(side='right')
        self.color.trace_add('write',self.update_preview)
        self.update_preview();self.name_input.entry.focus_set()
        self.color_input.entry.bind('<Return>',lambda e:self.save())

    def update_preview(self,*args):
        try:
            color=normalize_color(self.color.get())
            self.preview.configure(bg=color,fg=foreground_for(color),highlightbackground=blend(color,.5),highlightthickness=2)
            self.error.set('')
        except ValueError:self.error.set('颜色编码尚未完整，例如 #005CB9。')

    def choose(self):
        try:initial=normalize_color(self.color.get())
        except ValueError:initial='#005cb9'
        color=colorchooser.askcolor(color=initial,parent=self,title='选择主题颜色')[1]
        if color:self.color.set(color.upper())

    def pick(self):
        if sys.platform!='win32' or self.picker:return
        self.error.set('点击屏幕上的颜色；按 Esc 取消。')
        self.grab_release();self.withdraw()
        overlay=self.picker=tk.Toplevel(self)
        overlay.overrideredirect(True);overlay.attributes('-topmost',True)
        overlay.configure(bg='black',cursor='crosshair')
        user32=ctypes.windll.user32
        x,y,w,h=(user32.GetSystemMetrics(i) for i in (76,77,78,79))
        overlay.geometry(f'{w}x{h}{x:+d}{y:+d}')
        overlay.attributes('-alpha',.01)
        overlay.bind('<Button-1>',self.capture)
        overlay.bind('<Escape>',lambda e:self.finish_pick())
        overlay.update_idletasks();overlay.grab_set();overlay.focus_force()

    def capture(self,event):
        x,y=event.x_root,event.y_root
        self.picker.withdraw()
        # Sample only after the transparent input overlay has left the display.
        self.sample_job=self.after(100,lambda:self.sample(x,y))

    def sample(self,x,y):
        self.sample_job=None
        try:self.color.set(screen_pixel(x,y).upper())
        except OSError as exc:self.error.set(str(exc))
        finally:self.finish_pick()

    def finish_pick(self):
        if self.sample_job:self.after_cancel(self.sample_job);self.sample_job=None
        if self.picker:
            self.picker.grab_release();self.picker.destroy();self.picker=None
        if self.winfo_exists():
            self.deiconify();self.grab_set();self.lift();self.color_input.entry.focus_set()

    def save(self):
        try:self.app.save_custom_theme(self.name.get(),self.color.get(),self.theme_id)
        except ValueError as exc:self.error.set(str(exc));return
        self.close()

    def close(self):
        if self.picker or self.sample_job:self.finish_pick()
        super().close()
