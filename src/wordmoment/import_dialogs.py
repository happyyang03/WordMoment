"""Small, modal vocabulary flows with one explicit confirmation after inspection."""
from pathlib import Path
import tkinter as tk
from tkinter import ttk
from .ui import Button, Input, label, scale, FONT, COLORS, app_font
from .vocabulary import valid_name


class Dialog(tk.Toplevel):
    def __init__(self,app,title,parent=None,width=650,height=540):
        super().__init__(parent or app.root)
        self.app=app
        self.previous=self.grab_current()
        app.dialogs.append(self)
        self.title(title)
        self.transient(parent or app.root)
        self.configure(bg='white')
        growth=max(1,getattr(app.root,'ui_font_size',10)/10)
        w,h=min(scale(self,width*growth),self.winfo_screenwidth()-80),min(scale(self,height*growth),self.winfo_screenheight()-100)
        anchor=parent or app.root
        x=max(0,min(self.winfo_screenwidth()-w,anchor.winfo_rootx()+(anchor.winfo_width()-w)//2))
        y=max(0,min(self.winfo_screenheight()-h,anchor.winfo_rooty()+(anchor.winfo_height()-h)//2))
        self.geometry(f'{w}x{h}+{x}+{y}')
        self.minsize(scale(self,420),scale(self,280))
        self.protocol('WM_DELETE_WINDOW',self.close)
        self.bind('<Escape>',lambda e:self.close())
        self.footer=tk.Frame(self,bg='white',padx=scale(self,24),pady=scale(self,16))
        self.footer.pack(side='bottom',fill='x')
        self.body=tk.Frame(self,bg='white',padx=scale(self,24),pady=scale(self,22))
        self.body.pack(fill='both',expand=True)
        app.hide()
        self.grab_set()

    def close(self):
        self.grab_release()
        self.destroy()
        if self in self.app.dialogs:
            self.app.dialogs.remove(self)
        try:
            if self.previous and self.previous.winfo_exists():
                self.previous.grab_set()
        except tk.TclError:
            pass


class NewLibraryDialog(Dialog):
    def __init__(self,app):
        super().__init__(app,'新建词库',width=480,height=300)
        label(self.body,'新建词库',18,'bold').pack(anchor='w')
        label(self.body,'起一个名字，先创建空白词库。',9,muted=True).pack(anchor='w',pady=(8,20))
        self.name=tk.StringVar()
        field=Input(self.body,textvariable=self.name)
        field.pack(fill='x')
        self.error=tk.StringVar()
        label(self.body,textvariable=self.error,size=9,muted=True,wraplength=scale(self,400)).pack(anchor='w',pady=8)
        Button(self.footer,text='取消',command=self.close,variant='ghost').pack(side='right',padx=8)
        self.create_button=Button(self.footer,text='创建词库',command=self.create,variant='primary')
        self.create_button.pack(side='right')
        field.entry.bind('<Return>',lambda e:self.create())
        field.entry.focus_set()

    def create(self):
        try:
            name=valid_name(self.name.get())
            if any(lib.name.casefold()==name.casefold() for lib in self.app.libraries.libraries()):
                raise ValueError('这个名称已存在。想补充单词，请取消后使用下方“批量导入”。')
        except ValueError as exc:
            self.error.set(str(exc))
            return
        if self.app.create_empty_library(name):
            self.close()


class ImportDialog(Dialog):
    def __init__(self,app,report):
        super().__init__(app,'确认导入' if report.ok else '文件需要调整')
        self.report=report
        label(self.body,'可以导入了' if report.ok else '请先调整文件',18,'bold').pack(anchor='w')
        verb='导入到'
        label(self.body,f'{verb}：{report.name}  ·  {Path(report.source).name}',9,muted=True,wraplength=scale(self,580)).pack(anchor='w',pady=(8,16))
        summary=(f'新增 {report.added} 个 · 更新 {report.updated} 个 · 无变化 {report.unchanged} 个' if report.ok else f'发现 {len(report.errors)} 处问题，尚未导入任何单词')
        label(self.body,summary,12,'bold').pack(anchor='w',pady=(0,10))
        lines=[f'格式：{report.format or "未识别"} · 有效单词 {len(report.rows)} 个',
               f'清理空白 {report.cleaned} 条 · 忽略空行 {report.blank} 条 · 文件内重复 {report.duplicates} 条', '']
        lines += report.warnings
        lines += [f'第 {item["line"]} 行：{item["message"]}' for item in report.errors[:100]]
        if report.rows:
            lines += ['', '单词预览（最多 10 条）', '英文\t释义']
            lines += ['\t'.join(row) for row in report.rows[:10]]
        lines += ['', '完整检查报告已自动保存到词库目录的 _reports 文件夹。']
        details='\n'.join(lines)
        area=tk.Frame(self.body,bg=COLORS['subtle'],highlightbackground=COLORS['border'],highlightthickness=1)
        area.pack(fill='both',expand=True)
        self.details=tk.Text(area,height=9,wrap='word',font=app_font(self,9),bg=COLORS['subtle'],fg=COLORS['foreground'],bd=0,padx=12,pady=12,highlightthickness=0)
        scroll=ttk.Scrollbar(area,orient='vertical',command=self.details.yview)
        scroll.pack(side='right',fill='y')
        self.details.configure(yscrollcommand=scroll.set)
        self.details.pack(fill='both',expand=True)
        self.details.insert('1.0',details)
        self.details.configure(state='disabled')
        hint='重复英文以本次提交为准，确认后更新所选个人词库。'
        self.hint_label=label(self.body,hint,9,muted=True,wraplength=scale(self,570))
        self.hint_label.pack(side='bottom',fill='x',pady=(12,0),before=area)
        self.cancel_button=Button(self.footer,text='取消',command=self.cancel,variant='ghost')
        self.cancel_button.pack(side='right',padx=8)
        self.confirm_button=Button(self.footer,text='确认导入',command=self.confirm,variant='primary')
        self.confirm_button.pack(side='right')
        self.confirm_button.configure(state='normal' if report.ok else 'disabled')
        self.protocol('WM_DELETE_WINDOW',self.cancel)
        self.bind('<Escape>',lambda e:self.cancel())

    def cancel(self):
        self.app.pending_import=None
        self.close()

    def confirm(self):
        if not self.report.ok:
            return
        self.confirm_button.configure(state='disabled')
        if self.app.commit_import_report(self.report):
            self.close()
        else:
            self.cancel()


class DeleteDialog(Dialog):
    def __init__(self,app,library,rows,sha256):
        super().__init__(app,'确认删除',width=520,height=360)
        label(self.body,f'删除选中的 {len(rows)} 个词条？',18,'bold').pack(anchor='w')
        label(self.body,f'仅从“{library.name}”删除，不影响其他词库。',10,muted=True,wraplength=scale(self,460)).pack(anchor='w',pady=(12,8))
        warning='默认词库会先备份，学习记录保留。' if library.is_default else '此操作不可撤销，自定义词库不会自动备份。'
        label(self.body,warning,10,muted=True,wraplength=scale(self,460)).pack(anchor='w',pady=(0,12))
        label(self.body,'、'.join(row[0] for row in rows[:8])+(' …' if len(rows)>8 else ''),9,muted=True,wraplength=scale(self,460)).pack(anchor='w')
        self.cancel_button=Button(self.footer,text='取消',command=self.close,variant='ghost')
        self.cancel_button.pack(side='right',padx=8)
        self.confirm_button=Button(self.footer,text=f'删除 {len(rows)} 个词条',variant='destructive',command=lambda:self.confirm(library,rows,sha256))
        self.confirm_button.pack(side='right')

    def confirm(self,library,rows,sha256):
        self.confirm_button.configure(state='disabled')
        self.app.delete_confirmed(library,rows,sha256)
        self.close()
