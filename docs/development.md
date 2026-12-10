# 词刻 0.3 开发说明

运行使用 Python 3.10+ 和 Tk，无第三方运行依赖。python app.py；可安装源码包后使用 wordmoment。UI 仍是 Tk 原生 shadcn 风格实现。

## 新数据模型

vocabulary.py 仅接受 CSV/TSV 两列 english、meaning；schema_version=2。meanings.py 将已知词性标记分组并置于各行开头，同词性合并，a./ad. 规范为 adj./adv.，不推断缺失词性，去除可识别音标。磁盘 CSV/TSV 用标准引号保存真实换行；空库只有表头。

catalog.json 声明四本默认词库，ID 分别 cet4/cet6/postgraduate/ielts。各书是独立可编辑 TSV，种子只在目录缺失时复制，更新不覆盖已有 v2 数据。四本分别支持默认备份与恢复，自定义库不备份。

Store.words 为 id、english、meaning，annotated 追加 mastered、priority。旧 pos 索引首次启动删除，旧曝光词条 ID 改为负数隔离并保留统计，旧词库文件已由本次升级删除；不再将旧缓存导出为历史词库。英文级标记保留。词库文件是内容来源，SQLite 是索引与进度。

## 界面

单个填写两栏。上传自动检查后弹窗确认，核对源与目标哈希。新建为空白，独立列表选择与红色删除保留。列表显示第一词性预览，单选后下方显示完整多行释义；浮卡没有词性专栏。四本系统词库的恢复下拉不包含自定义库。

## 转换与来源

tools/convert_word_vocab.py 专门读取给定的两份 Word 二进制文件与两份 DOCX。旧 Word 按 CFB FAT、FIB、CLX 片段表读取正文；DOCX 按表格单元格提取。仅处理这批已核验材料，不是通用 Word 上传器。源文件只读，转换报告包含哈希、原记录数、合并重复、显式修正及原文缺项。Word 格式不是用户上传选项。

原始数据授权尚未验证，代码 MIT 不覆盖这些词汇内容。旧许可、来源资料与原三列测试工具保留在 docs/archive/v1，仅供追溯，不在运行或测试路径，实际旧词库 TSV 已删除。

## 验证与构建

python -m unittest discover -s tests -v
python tests/gui_v2.py

窗口检查使用临时目录。pyproject 打包 data/v2 与独立 assets 图标，用户词库目录排除在发布包外。未提供包含 Python/Tk 的 EXE 安装包，多进程同时修改和其他桌面平台仍未实机验证。

## 可选主题与列表反馈

主题与来源见 themes.md。设置页立即应用并持久保存，repaint 不销毁控件。Treeview 选中状态使用主题色和自动对比文字，极浅主题适当加深底色；焦点转移不变灰。selection.py 仅在多选模式启用勾选、Ctrl 切换、Shift 范围、方向键、空格和清空，关闭模式收回单选；悬停只影响未选中背景。refresh_list 构建可见行缓存，selection_changed 从缓存即时更新勾选、详情边框/标题及数量，不在每次点击时重新查询整本词库。筛选只保留仍可见的已选词条，避免误删隐藏结果。

python tests/gui_theme_selection.py 检查真实鼠标和键盘事件、主题切换不丢选择、失焦颜色保持、重开保存、过滤边界和浮卡。可选 --capture 路径仅截应用窗口，需 Pillow；正常检查无额外依赖。

## 独立界面与浮卡字号

ui.app_font 按每个 Tk 根窗口缓存命名字体，以 10 磅为界面基准，动态更新时直接调整字体及按钮尺寸和列表行高，避免重建控件丢失输入。切换主题、新建弹窗继续使用当前字号；弹窗按大字号适当增加尺寸。浮卡英文/释义和操作按钮使用独立像素字号，避免被界面字号叠加；标题绑定 accent_text 语义角色跟随主题。

## 后端基础结构（后续封装准备）

本轮只调整非 UI 的后端结构，界面、词库格式、数据库表语义与外部行为保持不变；不做 EXE 打包。

| 模块 | 职责 |
| --- | --- |
| `config.py` | 集中路径与环境变量解析，显式传入 platform/home/environ 便于测试 |
| `domain.py` | 选词候选过滤与权重公式，纯函数、无 IO |
| `migrations.py` | schema 版本化迁移，`schema_meta` 记录版本；旧三列索引清理逻辑迁入 |
| `repositories.py` | `ProgressRepository` 承载原 `Store` 的 SQLite 逻辑；`app.Store` 保留为兼容子类 |
| `concurrency.py` | 单实例锁与词库文件排他锁（Windows msvcrt / POSIX fcntl） |
| `maintenance.py` | 备份轮换、事件保留期、按日聚合表；默认不删除任何历史数据 |
| `services.py` | `MaintenanceService` 后端入口，供后续设置页或托盘菜单调用 |
| `logging_setup.py` | 轮转日志与脱敏诊断摘要，日志写入应用数据目录 |

兼容约束：`wordmoment.app.Store`、`parse_words`、`data_dir`、`library_dir` 保持原有符号；`wordmoment.vocabulary.os.replace` 的调用位置未移动，既有 patch 路径全部有效。

基础能力默认参数在 `config.py`：`BACKUP_RETENTION=20`、`EVENT_RETENTION_DAYS=0`（不自动清理）、`LOG_RETENTION=3`。启动入口 `main()` 现在会初始化日志并申请单实例锁；异常写入日志后仍弹出错误框。

验证：`python -m unittest discover -s tests -v`（32 项通过）、`tests/gui_v2.py`、`tests/gui_display.py` 均通过。
