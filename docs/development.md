# 词刻开发说明

项目使用 Python 3.10+ 和 Tkinter，无第三方运行依赖。源码入口为 `python app.py`，安装 Python 包后可使用 `wordmoment` 命令。

## 项目结构

```text
WordMoment/
├─ app.py                   源码启动入口
├─ pyproject.toml           包元数据与构建配置
├─ src/wordmoment/
│  ├─ app.py               启动入口与应用组装
│  ├─ controllers/         卡片、词库、列表和设置操作
│  ├─ views.py             主窗口页面布局
│  ├─ card_views.py        桌面卡片布局
│  └─ data/、assets/       默认数据及图标
├─ tests/                   单元测试与窗口检查
├─ tools/                   数据转换工具
├─ 词库/                    词库文件结构说明
└─ docs/                    使用指南、开发和测试说明
```

## 数据模型

完整数据备份、恢复与后台任务的待实现流程见[数据管理设计方案](data-management.md)。

`vocabulary.py` 负责 CSV / TSV 文件的读取与导入检查。词条字段为 `english`、`meaning`，词库元数据的 `schema_version` 为 2。

`meanings.py` 负责词性分组与释义规范化。多行字段使用 CSV / TSV 引号规则保存。

`catalog.json` 定义四本只读默认词库，ID 为 cet4、cet6、postgraduate、ielts，直接读取包内 TSV。个人词库使用独立目录，支持添加、导入、删除和导出。

词库文件保存词条内容，SQLite 保存索引、展示记录、英文级标记和设置。

程序更新沿用独立的用户数据目录。显式配置 `WORDMOMENT_LIBRARIES` 时继续使用指定目录。`migrations.py` 管理数据库结构版本，拒绝打开超出程序支持版本的数据；新增结构迁移须补充数据保留测试。

展示次数与统计使用内存缓存，新增展示时增量更新。缓存依据本连接修改计数、SQLite data_version 和日期校验；外部写入、记录清理及跨日后重新计算，设置和标记修改保留已有历史缓存。

## 界面

界面由学习首页、卡片设置、词库导入、单词列表和桌面浮卡组成。

功能与操作方法见 [README](../README.md)。

## 转换与来源

`tools/build_ecdict.py` 从指定版本的 ECDICT CSV 按考试标签构建默认词库。构建参数为源 CSV、上游许可证、输出目录及 `--commit`。

`data/v2/conversion-report.json` 保存版本、源文件哈希、标签、词条数量和排除记录。上游许可证保存在 `data/v2/LICENSE`。历史词库的来源及许可材料位于 `docs/archive/`。

## 验证与构建

测试命令与覆盖内容见[测试说明](validation.md)。

`pyproject.toml` 使用 setuptools 构建，包内包含 `data/v2/` 和 `assets/`，用户词库目录独立保存。构建命令：

```sh
python -m pip wheel . --no-deps --no-build-isolation --wheel-dir dist
```

构建环境需安装 setuptools 和 wheel。

## 主题与列表反馈

用户操作见[主题说明](themes.md)。`ui.py` 的 `THEMES`、`COLORS` 和 `set_theme()` 管理配色，`repaint_theme()` 更新现有控件；主题保存在本地设置中。

`selection.py` 管理列表选择与键盘操作。列表内容未变化时跳过重建；浮卡换词不刷新列表。筛选后只保留当前可见的选中词条。

全部词库每页显示 250 条，搜索先覆盖全部词条再分页。词库同步通过文件 SHA-256 跳过未变化内容的解析与索引重写；数据库按 word_id 建立反向成员索引。

## 界面与浮卡字号

`ui.app_font()` 管理界面命名字体。浮卡使用独立像素字号；调整界面字号时更新按钮尺寸和列表行高。

## 后端结构

| 模块 | 职责 |
| --- | --- |
| app.py | 启动入口、共享应用状态与控制器组装 |
| controllers/cards.py | 卡片展示、遮盖、拖动、缩放与换词计时 |
| controllers/libraries.py | 词库切换、新建、导入、删除及导出交互 |
| controllers/word_list.py | 列表过滤、分页、来源、选择及标记操作 |
| controllers/settings.py | 主题、参数保存、动态效果与默认设置 |
| views.py / library_views.py | 主窗口与词库页面布局 |
| card_views.py | 浮卡布局、缩放边缘与遮盖控件 |
| ui.py | 控件、字体、主题配置与重绘 |
| selection.py | 列表选择与键盘交互 |
| import_dialogs.py / theme_dialog.py | 导入、删除、新建词库和主题弹窗 |
| vocabulary.py | 默认词库只读保护、个人词库管理、导出及索引同步 |
| meanings.py | 释义规范化 |
| config.py | 路径、环境变量与默认参数 |
| geometry.py | 虚拟桌面边界和卡片位置、大小约束 |
| domain.py | 选词候选过滤与权重计算 |
| migrations.py | SQLite 表结构迁移与版本记录 |
| repositories.py | 索引、展示记录、标记与设置的 SQLite 访问 |
| concurrency.py | 单实例锁与可重入词库文件锁 |
| maintenance.py | 备份轮换、事件保留期与按日汇总 |
| services.py | 维护任务入口 |
| logging_setup.py | 轮转日志与诊断信息（异常文本可含文件路径） |

`wordmoment.app` 导出 `Store`、`parse_words`、`data_dir` 和 `library_dir`。`Store` 继承 `ProgressRepository`。

四个操作控制器由 `App` 组合使用，共享同一个应用状态；它们不单独创建数据库或 Tk 根窗口。`default_card_config()` 的实现集中于 `config.py`，`app.py` 保留调用入口。

默认配置集中于 `config.py`：备份保留 20 份、事件保留期为 0（保留全部记录）、日志保留 3 份轮转文件、维护间隔 3600 秒、卡片检查间隔 500 毫秒。

启动时初始化日志并申请单实例锁，创建数据库与窗口；退出时释放相关资源。单实例通过 `.instance.lock` 持有操作系统排他锁，`.running` 中的 PID 和心跳用于诊断。锁文件在运行中需保留。

软件对词库内容的修改在文件锁内执行；写入使用临时文件、flush、fsync 和原子替换。启动后及周期检查中执行维护任务，按配置轮换备份、处理事件保留期并重建按日汇总。
