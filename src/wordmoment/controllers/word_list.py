"""WordListActions：应用对应操作，由 App 提供共享状态。"""
from ..ui import COLORS


class WordListActions:
    def refresh_list(self):
        query = self.search.get().strip().casefold()
        mode = self.filter.get()
        rows = [w for w in self.store.annotated(self.list_library, listed_only=True)
                if (not query or query in (w[1] + ' ' + w[2]).casefold())
                and (mode != '已标熟' or w[3])
                and (mode != '重点关注' or w[4])
                and (mode != '待展示' or not w[3])]
        query_context = (self.list_library, query, mode)
        if query_context != getattr(self, '_list_query_context', None):
            self.list_page = 0
        self._list_query_context = query_context
        total = len(rows)
        paged = self.list_library is None
        pages = max(1, (total + 249) // 250) if paged else 1
        self.list_page = max(0, min(getattr(self, 'list_page', 0), pages - 1))
        if paged:
            rows = rows[self.list_page*250:(self.list_page+1)*250]
        self.page_label.set(f'第 {self.list_page+1} / {pages} 页' if paged else '')
        self.previous_page.configure(state='normal' if paged and self.list_page else 'disabled')
        self.next_page.configure(state='normal' if paged and self.list_page+1 < pages else 'disabled')
        self.select_all_button.configure(text='全选当前页' if paged else '全选当前结果')
        sources = self.store.word_sources()
        self.list_sources = {str(w[0]): '、'.join(
            lib.name for lib in self.available_libraries if lib.id in sources.get(w[0], []))
            for w in rows}
        context = (*query_context, self.list_page)
        signature = (context, rows, [self.list_sources.get(str(w[0]), '') for w in rows])
        if signature == getattr(self, '_list_signature', None):
            return
        same_context = context == getattr(self, '_list_context', None)
        scroll = self.tree.yview()
        focused = self.tree.focus()
        selected = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        visible = 0
        self.list_rows={}
        self.painted_selection=set()
        if hasattr(self,'word_selection'):self.word_selection.clear_hover()
        for w in rows:
            state = ('已标熟' if w[3] else '待展示') + (' · 重点' if w[4] else '')
            index = visible
            visible += 1
            self.tree.insert('', 'end', iid=str(w[0]), values=('☐',w[1],w[2].splitlines()[0]+(' …' if '\n' in w[2] else ''),self.list_sources.get(str(w[0]), ''),state), tags=('alternate',) if index % 2 else ())
            self.list_rows[str(w[0])]=w
        retained = [item for item in selected if self.tree.exists(item)]
        if retained:
            self.tree.selection_set(retained)
        if same_context:
            if focused and self.tree.exists(focused):
                self.tree.focus(focused)
            if scroll:
                self.tree.yview_moveto(scroll[0])
        else:
            self.tree.yview_moveto(0)
        self._list_signature, self._list_context = signature, context
        self.list_summary.set((f'共 {total} 条 · 当前页 {visible} 条 · 搜索范围为全部词库' if paged else f'当前结果 {visible} 条 · 点击单词查看详情；开启多选模式可批量选择') if visible else '没有找到单词，可以调整搜索条件或添加词汇。')
        self.selection_changed()

    def turn_list_page(self, step):
        self.list_page = getattr(self, 'list_page', 0) + step
        self.tree.selection_remove(self.tree.selection())
        self.refresh_list()

    def clear_selection(self):
        self.word_selection.clear()

    def mark_selected(self, field, value):
        selected = self.tree.selection()
        if selected:
            self.mark_word(int(selected[0]), field, value)

    def mark_word(self, word_id, field, value):
        self.store.mark(word_id, field, value)
        if self.last_id and self.store.state(self.store.db.execute('SELECT english FROM words WHERE id=?', (self.last_id,)).fetchone()[0])[0]:
            self.show_word()
        elif self.card and word_id == self.last_id:
            self.priority_button.configure(text='取消重点' if value else '重点关注')
        self.refresh()
        self.notify(('已标熟。' if value else '已撤销标熟。') if field=='mastered'
                    else ('已加入重点关注。' if value else '已取消重点关注。'))

    def mark_current(self, field):
        if self.last_id:
            english = self.store.db.execute('SELECT english FROM words WHERE id=?', (self.last_id,)).fetchone()[0]
            value = 1 if field == 'mastered' else not self.store.state(english)[1]
            self.mark_word(self.last_id, field, value)

    def selection_changed(self, event=None):
        selected=set(self.tree.selection())
        if not self.multi_select.get() and len(selected)>1:
            focused=self.tree.focus()
            self.tree.selection_set(focused if focused in selected else next(iter(self.tree.selection())))
            selected=set(self.tree.selection())
        self.select_all_button.configure(state='normal' if self.multi_select.get() else 'disabled')
        count=len(selected)
        for item in selected ^ self.painted_selection:
            if self.tree.exists(item):self.tree.set(item,'select','☑' if item in selected else '☐')
        self.painted_selection=selected
        focused=self.tree.focus()
        item=focused if focused in selected else next(iter(self.tree.selection()),None)
        row=self.list_rows.get(item)
        self.selection_count.set(f'已选 {count} / {len(self.list_rows)}' if count else f'未选择 · 共 {len(self.list_rows)} 条')
        self.selection_count_label.configure(fg=COLORS['accent_text'] if count else COLORS['muted'])
        self.selection_title.set(f'查看：{row[1]}' if row else '词条详情')
        self.selection_source.set('来源词库：' + self.list_sources.get(str(row[0]), '') if row else '')
        self.selection_title_label.configure(fg=COLORS['accent_text'] if row else COLORS['foreground'])
        self.detail_frame.configure(highlightbackground=COLORS['primary'] if count else COLORS['border'])
        self.list_meaning.configure(state='normal')
        self.list_meaning.delete('1.0','end')
        self.list_meaning.insert('1.0',row[2] if row else '点击一个单词查看完整释义；开启多选模式可批量选择。')
        self.list_meaning.configure(state='disabled')
        for button in self.list_buttons:
            button.configure(state='normal' if count==1 else 'disabled')
        readonly = self.list_library is None or self.list_library in self.libraries.builtins
        self.delete_button.configure(state='normal' if count and not readonly else 'disabled',text='选择个人词库后删除' if self.list_library is None else ('默认词库只读' if readonly else (f'删除选中（{count}）' if count else '删除选中')))

    def select_all_visible(self, event=None):
        if not self.multi_select.get():
            self.notify('请先开启多选模式，再全选当前结果。')
            return 'break'
        self.tree.selection_set(self.tree.get_children())
        self.selection_changed()
        return 'break'
