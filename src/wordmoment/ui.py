"""Original Tk components inspired by shadcn/ui's neutral visual language.

MIT licensed. No React runtime or copied upstream implementation is used.
"""
import sys
import tkinter as tk
from tkinter import font as tkfont, ttk

COLORS = {
    'background': '#ffffff', 'foreground': '#18181b', 'muted': '#71717a',
    'subtle': '#fafafa', 'secondary': '#f4f4f5', 'border': '#e4e4e7',
    'primary': '#18181b', 'primary_hover': '#303034', 'ring': '#a1a1aa',
}
FONT = 'Microsoft YaHei UI' if sys.platform == 'win32' else ('PingFang SC' if sys.platform == 'darwin' else 'Noto Sans CJK SC')


def scale(widget, value):
    return max(1, round(value * float(widget.tk.call('tk', 'scaling')) / (96 / 72)))


def rounded(canvas, x1, y1, x2, y2, radius=8, **kwargs):
    r = min(radius, max(0, (x2-x1)/2), max(0, (y2-y1)/2))
    return canvas.create_polygon(
        x1+r,y1, x2-r,y1, x2,y1, x2,y1+r,
        x2,y2-r, x2,y2, x2-r,y2, x1+r,y2,
        x1,y2, x1,y2-r, x1,y1+r, x1,y1,
        smooth=True, splinesteps=24, **kwargs)


def label(parent, text='', size=10, weight='normal', muted=False, **kwargs):
    return tk.Label(parent, text=text, font=(FONT,size,weight),
                    bg=parent.cget('bg'), fg=COLORS['muted' if muted else 'foreground'],
                    anchor='w', justify='left', **kwargs)


class Button(tk.Canvas):
    """Rounded button with mouse, keyboard, focus and disabled states."""
    def __init__(self, parent, text='', command=None, variant='outline', compact=False,
                 takefocus=True, anchor='center', width=None, pixel=False, **kwargs):
        self.text, self.command, self.variant = text, command, variant
        self.hover = self.pressed = self.focused = self.disabled = False
        self.anchor, self.fixed_width, self.compact = anchor, width, compact
        self.pixel = pixel
        cursor = kwargs.pop('cursor', 'hand2')
        super().__init__(parent, bg=parent.cget('bg'), highlightthickness=0,
                         bd=0, takefocus=takefocus, cursor=cursor, **kwargs)
        self.font = tkfont.Font(family=FONT, size=-12 if pixel else (9 if compact else 10))
        self._measure()
        self.bind('<Configure>', lambda e: self.draw())
        self.bind('<Enter>', lambda e: self._hover(True))
        self.bind('<Leave>', lambda e: self._hover(False))
        self.bind('<FocusIn>', lambda e: self._focus(True))
        self.bind('<FocusOut>', lambda e: self._focus(False))
        self.bind('<ButtonPress-1>', self._press)
        self.bind('<ButtonRelease-1>', self._release)
        self.bind('<Return>', lambda e: self.invoke())
        self.bind('<space>', lambda e: self.invoke())

    def _measure(self):
        pixels = (lambda value: value) if self.pixel else (lambda value: scale(self,value))
        self.configure(width=pixels(self.fixed_width) if self.fixed_width else self.font.measure(self.text)+pixels(16 if self.compact else 28),
                       height=pixels(30 if self.compact else 38))

    def configure(self, cnf=None, **kwargs):
        if cnf:
            kwargs.update(cnf)
        changed = False
        for key in ('text', 'command', 'variant'):
            if key in kwargs:
                setattr(self,key,kwargs.pop(key))
                changed = True
        if 'state' in kwargs:
            self.disabled = kwargs.pop('state') == 'disabled'
            changed = True
        result = super().configure(**kwargs)
        if changed and hasattr(self,'font'):
            self._measure()
            self.draw()
        return result

    config = configure

    def _hover(self, active):
        self.hover = active
        if not active: self.pressed = False
        self.draw()

    def _focus(self, active):
        self.focused = active
        self.draw()

    def _press(self, event):
        if not self.disabled:
            if str(self.cget('takefocus')) == '1': self.focus_set()
            self.pressed = True
            self.draw()
        return 'break'

    def _release(self, event):
        active = self.pressed
        self.pressed = False
        self.draw()
        if active and 0<=event.x<self.winfo_width() and 0<=event.y<self.winfo_height():
            self.invoke()
        return 'break'

    def invoke(self):
        if not self.disabled and self.command:
            self.command()
        return 'break'

    def draw(self):
        self.delete('all')
        w,h = self.winfo_width(), self.winfo_height()
        if w<2 or h<2: return
        primary = self.variant in ('primary','destructive')
        if primary:
            bg=COLORS['primary_hover'] if self.hover or self.pressed else COLORS['primary']
            if self.variant == 'destructive':
                bg='#b91c1c' if self.hover or self.pressed else '#dc2626'
            fg='#ffffff'
        else:
            bg=COLORS['secondary'] if self.hover or self.pressed or self.variant in ('secondary','selected') else self.cget('bg')
            fg=COLORS['foreground']
        if self.disabled:
            bg,fg=COLORS['secondary'],COLORS['muted']
        outline = COLORS['border'] if self.variant=='outline' else bg
        if self.focused and not self.disabled: outline=COLORS['ring']
        rounded(self,1,1,w-1,h-1,scale(self,7),fill=bg,outline=outline,width=2 if self.focused else 1)
        self.create_text(scale(self,14) if self.anchor=='w' else w/2,h/2,
                         anchor='w' if self.anchor=='w' else 'center',text=self.text,fill=fg,font=self.font)


class Card(tk.Canvas):
    def __init__(self,parent,padding=20,**kwargs):
        super().__init__(parent,bg=parent.cget('bg'),highlightthickness=0,bd=0,width=100,height=100,**kwargs)
        self.pad=scale(self,padding)
        self.body=tk.Frame(self,bg=COLORS['background'])
        self.window=self.create_window(self.pad,self.pad,anchor='nw',window=self.body)
        self.bind('<Configure>',self._resize)
        self.body.bind('<Configure>',self._content_size)

    def _content_size(self,event):
        height=self.body.winfo_reqheight()+2*self.pad
        if int(float(self.cget('height')))!=height:
            self.configure(height=height)

    def _resize(self,event):
        self.delete('surface')
        rounded(self,1,1,event.width-1,event.height-1,scale(self,10),fill=COLORS['background'],outline=COLORS['border'],tags='surface')
        self.tag_lower('surface')
        self.itemconfigure(self.window,width=max(1,event.width-2*self.pad),height=max(1,event.height-2*self.pad))


class Input(tk.Frame):
    def __init__(self,parent,textvariable=None,width=20):
        super().__init__(parent,bg=COLORS['background'],highlightbackground=COLORS['border'],highlightcolor=COLORS['ring'],highlightthickness=1,bd=0)
        self.entry=tk.Entry(self,textvariable=textvariable,width=width,font=(FONT,10),relief='flat',bd=0,
                            bg=COLORS['background'],fg=COLORS['foreground'],insertbackground=COLORS['foreground'],
                            selectbackground=COLORS['primary'],selectforeground='white')
        self.entry.pack(fill='both',expand=True,padx=scale(self,10),pady=scale(self,8))
        self.entry.bind('<FocusIn>',lambda e:self.configure(highlightbackground=COLORS['foreground']))
        self.entry.bind('<FocusOut>',lambda e:self.configure(highlightbackground=COLORS['border']))

    def get(self): return self.entry.get()
    def insert(self,*args): return self.entry.insert(*args)
    def delete(self,*args): return self.entry.delete(*args)


class ScrollPage(tk.Frame):
    def __init__(self,parent):
        super().__init__(parent,bg=COLORS['background'])
        self.canvas=tk.Canvas(self,bg=COLORS['background'],highlightthickness=0,bd=0)
        self.scroll=ttk.Scrollbar(self,orient='vertical',command=self.canvas.yview)
        self.scroll.pack(side='right',fill='y')
        self.canvas.pack(fill='both',expand=True)
        self.canvas.configure(yscrollcommand=self.scroll.set)
        self.body=tk.Frame(self.canvas,bg=COLORS['background'],padx=scale(self,28),pady=scale(self,24))
        self.window=self.canvas.create_window(0,0,anchor='nw',window=self.body)
        self.canvas.bind('<Configure>',lambda e:self.canvas.itemconfigure(self.window,width=e.width))
        self.body.bind('<Configure>',lambda e:self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        self.bind_all('<MouseWheel>',self._wheel,add='+')
        self.bind_all('<Button-4>',self._wheel,add='+')
        self.bind_all('<Button-5>',self._wheel,add='+')

    def _wheel(self,event):
        if not self.winfo_viewable(): return
        widget=self.winfo_containing(event.x_root,event.y_root)
        while widget is not None:
            if isinstance(widget,(ttk.Treeview,tk.Text)): return
            if widget==self:
                if self.body.winfo_height()>self.canvas.winfo_height():
                    delta=(-1 if event.num==4 else 1) if getattr(event,'num',None) in (4,5) else (-1 if event.delta>0 else 1)
                    self.canvas.yview_scroll(delta*3,'units')
                return
            widget=widget.master


def install_theme(root):
    root.configure(bg=COLORS['background'])
    root.option_add('*Font',(FONT,10))
    root.option_add('*TCombobox*Listbox.background',COLORS['background'])
    root.option_add('*TCombobox*Listbox.foreground',COLORS['foreground'])
    root.option_add('*TCombobox*Listbox.selectBackground',COLORS['secondary'])
    root.option_add('*TCombobox*Listbox.selectForeground',COLORS['foreground'])
    style=ttk.Style(root)
    style.theme_use('clam')
    style.configure('.',font=(FONT,10),background=COLORS['background'],foreground=COLORS['foreground'])
    style.configure('TFrame',background=COLORS['background'])
    style.configure('TLabel',background=COLORS['background'],foreground=COLORS['foreground'])
    style.configure('Shell.TNotebook',background=COLORS['background'],borderwidth=0,tabmargins=0,lightcolor='white',darkcolor='white',bordercolor='white')
    style.layout('Shell.TNotebook.Tab',[])
    style.configure('Treeview',background='white',fieldbackground='white',foreground=COLORS['foreground'],
                    rowheight=scale(root,42),borderwidth=0,lightcolor='white',darkcolor='white',font=(FONT,10))
    style.map('Treeview',background=[('selected',COLORS['secondary'])],foreground=[('selected',COLORS['foreground'])])
    style.configure('Treeview.Heading',background=COLORS['subtle'],foreground=COLORS['muted'],
                    font=(FONT,9),padding=(12,12),relief='flat',borderwidth=0)
    style.map('Treeview.Heading',background=[('active',COLORS['secondary'])])
    style.configure('TCombobox',fieldbackground='white',background='white',bordercolor=COLORS['border'],
                    lightcolor=COLORS['border'],darkcolor=COLORS['border'],arrowsize=scale(root,12),padding=8)
    style.map('TCombobox',fieldbackground=[('readonly','white')],foreground=[('readonly',COLORS['foreground'])],
              selectbackground=[('readonly','white')],selectforeground=[('readonly',COLORS['foreground'])],
              bordercolor=[('focus',COLORS['foreground'])])
    style.configure('TCheckbutton',background='white',foreground=COLORS['foreground'],font=(FONT,10),padding=4)
    style.map('TCheckbutton',background=[('active','white')],indicatorbackground=[('selected',COLORS['primary'])])
    style.configure('TSeparator',background=COLORS['border'])
    style.configure('Vertical.TScrollbar',background=COLORS['border'],troughcolor='white',
                    borderwidth=0,arrowsize=scale(root,8),width=scale(root,8))
    style.configure('Horizontal.TScrollbar',background=COLORS['border'],troughcolor='white',borderwidth=0,arrowsize=scale(root,8))

    style.layout('Vertical.TScrollbar', [('Vertical.Scrollbar.trough', {'sticky':'ns', 'children':[('Vertical.Scrollbar.thumb', {'expand':1,'sticky':'nswe'})]})])
    style.layout('Horizontal.TScrollbar', [('Horizontal.Scrollbar.trough', {'sticky':'we', 'children':[('Horizontal.Scrollbar.thumb', {'expand':1,'sticky':'nswe'})]})])
