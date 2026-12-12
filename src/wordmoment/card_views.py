"""桌面单词卡片布局。"""
import tkinter as tk
from .ui import Button, COLORS, FONT, label, themed


def build_floating(app):
    panel=tk.Frame(app.card,bg='white',highlightbackground=COLORS['border'],highlightthickness=1,padx=14,pady=12)
    panel.pack(fill='both',expand=True)
    header=tk.Frame(panel,bg='white')
    header.pack(fill='x',pady=(0,6))
    Button(header,text='×',command=app.close_card,variant='ghost',compact=True,takefocus=False,pixel=True,width=24).pack(side='right')
    title=app.card_title=themed(label(header,'词刻',8,cursor='fleur'),foreground='accent_text')
    title.configure(font=(FONT,-11))
    title.pack(side='left',fill='x',expand=True)
    app.drag_surfaces=[panel,header,title]
    footer=tk.Frame(panel,bg='white')
    footer.pack(side='bottom',fill='x',pady=(8,0))
    tk.Frame(footer,bg=COLORS['border'],height=1).pack(fill='x',pady=(0,8))
    app.priority_button=Button(footer,text='重点关注',command=lambda:app.mark_current('priority'),compact=True,takefocus=False,pixel=True)
    app.priority_button.pack(side='left')
    Button(footer,text='标熟',command=lambda:app.mark_current('mastered'),variant='primary',compact=True,takefocus=False,pixel=True).pack(side='left',padx=5)
    app.card_next_button=Button(footer,text='下一词',command=app.next_word,variant='ghost',compact=True,takefocus=False,pixel=True)
    app.card_next_button.pack(side='right')
    Button(footer,text='隐藏',command=app.close_card,variant='ghost',compact=True,takefocus=False,pixel=True).pack(side='right')
    app.word_label=label(panel,size=23,weight='bold',wraplength=330)
    app.word_label.configure(font=(FONT,-app.config['word_font_size'],'bold'))
    app.word_label.pack(anchor='w',fill='x')
    app.drag_surfaces.append(app.word_label)
    for target in app.drag_surfaces:
        target.configure(cursor='fleur')
        target.bind('<ButtonPress-1>',app.drag_start)
        target.bind('<B1-Motion>',app.drag_move)
        target.bind('<ButtonRelease-1>',app.drag_end)
    app.meaning_label=tk.Text(panel,height=2,wrap='word',font=(FONT,-app.config['meaning_font_size']),relief='flat',bd=0,
                              bg='white',fg=COLORS['foreground'],selectbackground=COLORS['secondary'],
                              selectforeground=COLORS['foreground'],takefocus=False,highlightthickness=0)
    app.meaning_label.pack(fill='both',expand=True)
    app.word_mask=themed(tk.Label(app.word_label,text='点击显示英文',font=(FONT,-14),
        cursor='hand2',anchor='center',takefocus=False),background='subtle',foreground='accent_text')
    app.meaning_mask=themed(tk.Label(app.meaning_label,text='点击显示释义',font=(FONT,-14),
        cursor='hand2',anchor='center',takefocus=False),background='subtle',foreground='accent_text')
    app.word_mask.bind('<Button-1>',lambda event:app.reveal_card_part('english'))
    app.meaning_mask.bind('<Button-1>',lambda event:app.reveal_card_part('meaning'))
    app.resize_grips={}
    for direction, placement, cursor in [
        ('n',dict(relx=0,rely=0,relwidth=1,height=6),'sb_v_double_arrow'),
        ('s',dict(relx=0,rely=1,relwidth=1,height=6,anchor='sw'),'sb_v_double_arrow'),
        ('w',dict(relx=0,rely=0,width=6,relheight=1),'sb_h_double_arrow'),
        ('e',dict(relx=1,rely=0,width=6,relheight=1,anchor='ne'),'sb_h_double_arrow'),
        ('nw',dict(relx=0,rely=0,width=10,height=10),'top_left_corner'),
        ('ne',dict(relx=1,rely=0,width=10,height=10,anchor='ne'),'top_right_corner'),
        ('sw',dict(relx=0,rely=1,width=10,height=10,anchor='sw'),'top_right_corner'),
        ('se',dict(relx=1,rely=1,width=10,height=10,anchor='se'),'top_left_corner')]:
        grip=themed(tk.Frame(app.card,cursor=cursor),background='border')
        grip.place(**placement)
        grip.bind('<ButtonPress-1>',lambda event,d=direction:app.resize_start(event,d))
        grip.bind('<B1-Motion>',app.resize_move)
        grip.bind('<ButtonRelease-1>',app.resize_end)
        app.resize_grips[direction]=grip
