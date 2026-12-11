# 词刻开发说明

项目使用 Python 3.10+ 和 Tkinter，无第三方运行依赖。源码入口为 `python app.py`，安装 Python 包后可使用 `wordmoment` 命令。

## 项目结构

```text
WordMoment/
├─ app.py                   源码启动入口
├─ pyproject.toml           包元数据与构建配置
├─ src/wordmoment/          应用代码、默认数据及图标
├─ tests/                   单元测试与窗口检查
├─ tools/                   数据转换工具
├─ 词库/                    源码运行时的词库目录
└─ docs/                    开发、主题和测试说明
```

## 数据模型

完整数据备份、恢复与后台任务的待实现流程见[数据管理设计方案](data-management.md)。

`vocabulary.py` 负责 CSV / TSV 文件的读取与导入检查。词条字段为 `english`、`meaning`，词库元数据的 `schema_version` 为 2。

`meanings.py` 负责释义规范化：按词性分组，同词性内容合并，a./ad. 规范为 adj./adv.，清理可识别音标。多行字段使用标准 CSV / TSV 引号规则保存。

`catalog.json` 定义四本默认词库，ID 为 cet4、cet6、postgraduate、ielts。各词库独立存放；目录缺失时从包内种子数据创建。系统词库支持修改前备份及恢复。

词库文件保存词条内容，SQLite 保存索引、展示记录、英文级标记和设置。`Store.words()` 返回 id、english、meaning，`annotated()` 追加 mastered、priority。

## 界面

界面由学习首页、卡片设置、词库导入、单词列表和桌面浮卡组成。

添加单词使用英文、释义两个输入字段。批量导入提供检查结果与确认弹窗，提交时核对源文件和目标词库哈希。单词列表支持独立切库、搜索、状态筛选、详情、多选与删除确认。系统词库可分别恢复。

浮卡支持展示开关、自动与手动换词、标熟、重点关注、拖动和外观设置。

## 转换与来源

`tools/convert_word_vocab.py` 用于整理默认词库的 Word 材料。二进制 Word 文件按 CFB FAT、FIB、CLX 片段表读取正文；DOCX 按表格单元格提取。

`data/v2/conversion-report.json` 保存源文件哈希、记录数量、重复合并和修正记录。历史词库的来源及许可材料位于 `docs/archive/`。

## 验证与构建

测试命令与覆盖内容见[测试说明](validation.md)。

`pyproject.toml` 使用 setuptools 构建，包内包含 `data/v2/` 和 `assets/`，用户词库目录独立保存。构建命令：

```sh
python -m pip wheel . --no-deps --no-build-isolation --wheel-dir dist
```

构建环境需安装 setuptools 和 wheel。

## 主题与列表反馈

主题配置见[主题说明](themes.md)。主题切换更新现有控件的颜色，并将选择保存到设置中。

`selection.py` 管理单选、多选、Ctrl/Shift 组合选择、方向键、空格和清空操作。`refresh_list()` 构建可见行缓存，`selection_changed()` 更新勾选、详情与数量。筛选后只保留当前可见的选中词条。

## 界面与浮卡字号

`ui.app_font()` 按 Tk 根窗口缓存命名字体，界面字号以 10 磅为基准。调整字号时更新字体、按钮尺寸和列表行高。浮卡英文、释义及操作按钮使用独立像素字号。标题通过 `accent_text` 语义角色使用主题色。

## 后端结构

| 模块 | 职责 |
| --- | --- |
| app.py | 启动入口、应用状态与事件协调 |
| views.py / library_views.py | 页面布局与浮卡布局 |
| ui.py | 控件、字体、主题配置与重绘 |
| selection.py | 列表选择与键盘交互 |
| import_dialogs.py / theme_dialog.py | 导入、删除、新建词库和主题弹窗 |
| vocabulary.py | 词库读取、检查、导入、删除、备份及同步 |
| meanings.py | 释义规范化 |
| config.py | 路径、环境变量与默认参数 |
| domain.py | 选词候选过滤与权重计算 |
| migrations.py | SQLite 表结构迁移与版本记录 |
| repositories.py | 索引、展示记录、标记与设置的 SQLite 访问 |
| concurrency.py | 单实例锁与可重入词库文件锁 |
| maintenance.py | 备份轮换、事件保留期与按日汇总 |
| services.py | 维护任务入口 |
| logging_setup.py | 轮转日志与诊断信息 |

`wordmoment.app` 导出 `Store`、`parse_words`、`data_dir` 和 `library_dir`。`Store` 继承 `ProgressRepository`。

默认配置集中于 `config.py`：备份保留 20 份、事件保留期为 0（保留全部记录）、日志保留 3 份轮转文件、维护间隔 3600 秒、卡片检查间隔 500 毫秒。

启动时初始化日志并申请单实例锁，创建数据库与窗口；退出时释放相关资源。单实例通过 `.instance.lock` 持有操作系统排他锁，`.running` 中的 PID 和心跳用于诊断。锁文件在运行中需保留。

词库修改的读取、校验和写入在同一把文件锁内执行；写入使用临时文件、flush、fsync 和原子替换。启动后及周期检查中执行维护任务，按配置轮换备份、处理事件保留期并重建按日汇总。
