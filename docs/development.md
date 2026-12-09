# 开发说明

## 项目结构

- src/wordmoment/app.py：桌面调度、SQLite 索引与进度、交互回调。
- ui.py：Tk 原生的 shadcn 风格配色、Card、Button、Input 和滚动页面。
- views.py / library_views.py：仪表盘、设置、列表及单个/批量导入页面。
- import_dialogs.py：空白创建、自动检查确认和红色删除确认弹窗。
- vocabulary.py：稳定文件协议、清洗、合并、默认库备份恢复和精确删除。
- src/wordmoment/data：首次创建默认库及必要恢复所需的内置种子、许可与来源。
- 词库：用户可编辑文件，实际内容不纳入 Git 或发布包。
- tests、tools、docs：测试、词库整理与文档。

## 运行与测试

使用 Python 3.10+ 和 Tk，执行 `python app.py`。无需额外运行依赖。可选 `python -m pip install -e .` 后运行 `wordmoment`；本项目尚未发布至 PyPI。start.bat 保留原有 py 启动器行为；不等于已有包含 Python/Tk 的 Windows 安装包。

```sh
python -m unittest discover -s tests -v
python tests/gui_smoke.py
python tests/gui_ui.py
python tests/gui_libraries.py
```

三个窗口检查均需图形桌面，使用临时数据。可选截图检查需 Pillow，应用运行不需要。GitHub Actions 只执行核心检查，未在线验证此配置。

## 文件与数据契约

源码默认使用项目旁的“词库”目录，安装包使用用户数据目录中的“词库”；WORDMOMENT_LIBRARIES 可指定独立位置。各库包含 schema_version=1 的 meta.json（稳定 id、名称）与 UTF-8 words.tsv（三列 english、pos、meaning）。空白库以只有表头的文件表示；读取允许空库，上传批量文件仍须有有效词汇。

启动只读取已有文件，不自动覆写或升级；未知版本报告错误。SQLite library_members 是由文件构建的派生索引，不能反向覆盖源文件。words、events 与英文级 word_state 保留历史身份；删除只移除当前文件中的精确词条并同步当前库索引，不删其他库及全局记录。旧单表无来源的额外词条首次迁移至历史自定义词库，不保证恢复原有导入分组。

数据目录优先 WORDMOMENT_DATA，兼容 DESKTOP_WORDS_DATA。Windows 默认 LOCALAPPDATA/WordMoment，macOS ~/Library/Application Support/WordMoment，Linux XDG_DATA_HOME/wordmoment（默认 ~/.local/share）；新目录无库且旧 DesktopWords（Linux desktop-words）有数据库时继续使用旧位置。

## 当前词库交互

新建只命名并创建空白文件，随后选为单个添加、批量导入和列表目标，不切换 active_library。页面顺序为单个添加、批量导入、默认库恢复。选择上传文件后自动检查并弹窗，显式确认前不写入词汇；取消不修改文件，错误禁用确认。

CSV/TSV/TXT/JSON/XLSX 清洗到 TSV，XLSX 仅读第一表且拒绝公式。字段不自动补全或截断。新提交按英文 casefold 匹配，文件最后一条优先；提交某英文时替换其所有旧释义，其余词保留。未显式修改的旧多义词文件读取时不压缩。

ImportReport 保存新增/更新/无变化、清洗/错误、源文件与目标 SHA-256。提交时复核两端，避免检查后文件变化造成覆盖。完整 JSON 报告自动写入 _reports，不作为常驻界面功能。

## 默认库备份与删除

只为系统默认词库自动备份，original.tsv 仅创建一次，后续快照带时间；默认库恢复前也备份。用户自定义库不新建备份、不提供恢复，旧备份文件保留。界面只显示恢复默认词库入口。

list_library 独立于 active_library，启动和切换背诵时默认跟随，手动浏览不影响播放。Treeview extended 支持 Ctrl/Shift 多选及 Ctrl+A 全选当前结果。删除按钮和确认按钮均为红色 destructive，确认窗显示词库与数量；自定义库明确提示不可自动撤销。单词标记按钮只对单选启用。

delete_words 使用精确三列集合及确认前文件哈希，仅修改目标词库；异常或过期选择不写入。默认库先备份，自定义库直接原子替换。删除所有词条后保留 header、meta 和文件夹，重启不会复活已删词。

写文件使用同目录临时文件、flush/fsync、os.replace。SQLite 同步失败时文件仍是内容来源，可重新读取恢复索引；不承诺文件系统与 SQLite 的跨介质事务。一律按单实例操作设计，不支持多进程并发合并。

## 界面与维护

Tk 组件为原创实现，参考 shadcn 的中性主题与层级，没有 React/WebView 依赖。颜色集中在 ui.py 的 COLORS，删除 variant 使用红色；系统文件选择和普通错误提示沿用本机对话框。

原始 ECDICT CSV 可另行下载到 work/ecdict.csv，再运行 tools/build_vocab.py 重建只读种子与覆盖报告，不更新用户文件。许可必须随数据保留。构建目录和缓存不属于运行必需文件；更新时保留整个用户词库目录。
