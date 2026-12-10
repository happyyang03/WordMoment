# 词刻 WordMoment 项目审查报告

> 审查日期：2026-12-10
> 审查范围：`D:/WordMoment` 全仓库，全程只读；未修改任何源码、词库、数据库或配置
> 基线版本：`0.3.0`（`pyproject.toml`），`git status` 干净
> 验证环境：Windows / Python 3.13.9 + Tk 8.6（系统解释器）；受管 Python 3.13.12 缺少 `tkinter`
> 验证结果：核心测试 **27 项全部通过**；GUI 脚本未在本次运行中启动

---

## 0. 执行摘要

词刻已经是一个**功能闭环完整、数据可靠性设计扎实**的本地桌面单词卡片工具：四本内置词库、桌面浮卡、主题与字号、导入确认、批量删除、备份恢复均已落地，且零第三方运行依赖。

当前的主要矛盾不在“功能有没有”，而在**从“可运行的 Python 脚本”到“可交付的桌面产品”之间的工程 gap**：没有安装包与自动更新、数据目录策略绑定源码位置、单进程假设、全局状态耦合、缺少日志与诊断、CI 只跑核心测试。这些问题在单人/源码运行场景下不致命，但会随用户量与词库规模放大。

| 维度 | 评价 | 关键依据 |
| --- | --- | --- |
| 功能完备性 | 良好 | 仪表盘 / 卡片设置 / 词库导入 / 单词列表 + 浮卡，四条用户路径闭环 |
| 数据安全性 | 良好 | `atomic_write` + fsync + 双哈希校验 + 确认前零写入 + 默认库备份 |
| 可维护性 | 中等 | `app.py` 766 行、`ui.py` 425 行，全局 `THEMES/COLORS` 单例，无类型标注 |
| 可测试性 | 中等偏上 | 27 项核心测试 + 4 组 GUI 脚本；GUI 脚本未进 CI，无覆盖率/静态检查 |
| 桌面产品化 | 不足 | 无 EXE/MSI、无自动更新、无托盘、无单实例、无崩溃日志 |
| 跨平台一致性 | 不足 | DPI、置顶、取色、窗口样式均走 Windows ctypes；其他平台未实机验证 |

---

## 1. 项目现状盘点

### 1.1 技术栈与规模

| 项 | 现状 |
| --- | --- |
| 语言 / UI | Python 3.10+，Tkinter 8.6，自绘 Canvas 组件（Button / Switch / Card / Input / ScrollPage） |
| 存储 | 本地 TSV 文件（内容权威源）+ SQLite（索引、曝光、标记、设置） |
| 运行依赖 | 无第三方包；`pyproject.toml` 中 `dependencies = []` |
| 分发 | `start.bat`（`py -3 app.py`）、`python app.py`、pip wheel；**无安装包** |
| 源码规模 | `src/wordmoment` 11 个文件 / 2,374 行；`tests` 9 个文件 / 740 行；`tools` 134 行 |
| 最大模块 | `app.py` 766 行、`ui.py` 425 行、`vocabulary.py` 416 行、`views.py` 299 行 |
| CI | GitHub Actions：windows-latest × Python 3.11/3.13，仅 `unittest discover` |

### 1.2 关键数据资产

- `src/wordmoment/data/v2/`：4 本内置词库（四级 4,424 / 六级 5,518 / 考研 5,490 / 雅思 4,531，合计约 19,963 条），`catalog.json` 声明 ID，`conversion-report.json` 记录来源哈希与修正。
- 项目根目录 `词库/`：用户词库目录，每本一个子目录，含 `words.tsv` + `meta.json`（schema_version=2）。
- `docs/archive/v1/`、`work/`：旧版词库、许可、测试工具与临时脚本，当前不参与运行与测试发现。

### 1.3 模块职责

| 文件 | 职责 |
| --- | --- |
| `app.py` | 入口、`Store`（SQLite）、`App`（全部状态与事件协调）、500ms 轮询 |
| `views.py` | 四页面与浮卡的控件搭建，把大量属性动态挂到 `App` 实例上 |
| `ui.py` | 配色 token、主题切换/重绘、自绘控件、命名缓存字体、DPI 缩放 |
| `vocabulary.py` | `LibraryManager`：词库发现/读取/导入检查/提交/删除/备份/同步 |
| `meanings.py` | 释义归一化：词性识别分组、别名规范化、可识别音标清理 |
| `selection.py` | 列表单选/多选、Ctrl/Shift/空格/方向键、悬停态 |
| `import_dialogs.py` / `theme_dialog.py` | 模态确认弹窗、新建词库、自定义主题与 Windows 取色 |
| `library_views.py` | 词库选择器与词库管理页 |

---

## 2. 功能解析

### 2.1 用户能力矩阵

| 页面 | 已实现能力 |
| --- | --- |
| 仪表盘 | 今日/累计展示、已标熟、重点关注统计；词库切换与重新读取；展示开关；最小化 |
| 卡片设置 | 6 套内置主题 + 50 个自定义主题；界面字号 8–14 磅、英文 18–56 px、释义 12–28 px；换词 3–3600 秒；透明度 30–100%；宽高与坐标；一键恢复默认 |
| 词库导入 | 新建空白词库；单条添加；CSV/TSV 两列批量导入；检查报告预览、确认前零写入、取消不改动；四本系统词库分别备份与恢复 |
| 单词列表 | 搜索、状态筛选、独立词库浏览；单选详情 / 多选批量选择（Ctrl/Shift/空格/Ctrl+A/Esc）；标熟、重点、批量删除（二次确认） |
| 桌面浮卡 | 置顶无激活窗口、权重选词、自动轮换、下一词、标熟/重点、拖动保存位置、透明度与尺寸应用 |

### 2.2 核心机制

1. **双源数据模型**：`词库/*.tsv` 是内容权威源，`Store` 启动时 `synchronize()` 重建 `library_members` 索引；SQLite 只存搜索索引、曝光事件、标记与设置。用户直接改 TSV 后可通过“重新读取”生效。
2. **选词权重**：`Store.choose()` 从当前词库取未标熟词，重点词权重 3、普通词 1，再按历史曝光次数 `1/(1+count)` 衰减，并排除上一个词条；曝光按英文快照统计，兼容旧事件表。
3. **写入安全**：`atomic_write()` 使用同目录临时文件 + `os.fsync` + `os.replace`；导入/删除前后核对源文件与目标词库 SHA-256；默认词库写入前备份 `original.tsv`，可恢复。
4. **主题引擎**：`set_theme()` 原地更新 `COLORS` token，`repaint_theme()` 遍历控件树按旧色值映射重绘，避免重建页面导致表单/选择状态丢失；自定义主题按亮度自动选前景色。
5. **平台适配**：Windows 下设置 DPI 感知、浮卡 `WS_EX_NOACTIVATE`、虚拟桌面取色；非 Windows 有降级路径。

### 2.3 文档与验证沉淀

`docs/development.md`、`docs/themes.md`、`docs/validation.md` 记录了历次变更、配色来源、验证步骤与**明确的未验证清单**（其他平台、多显示器、并发编辑、断电、全部 DPI 组合、屏幕阅读器、词库人工校对）。这份诚实度是项目的加分项。

---

## 3. 验证结果与证据

| 检查项 | 命令 / 方式 | 结果 |
| --- | --- | --- |
| 核心测试 | `D:/miniconda3/python.exe -m unittest discover -s tests -v` | **27 passed，16.9s** |
| 受管解释器 | `C:/Users/felix/.workbuddy/binaries/python/versions/3.13.12/python.exe` | 5 errors：`ModuleNotFoundError: No module named 'tkinter'` |
| 工作区状态 | `git status --short` | 干净，无未提交改动 |
| GUI 脚本 | `tests/gui_v2.py` 等 4 个脚本 | 本次未运行（需图形会话）；脚本使用裸 `assert`，未纳入 CI |

**说明**：受管 Python 缺 tkinter 属于环境差异，不是项目缺陷，但印证了“运行时依赖系统 Tcl/Tk”这一分发约束——打包成 EXE 时这一依赖必须被固化。

**现有测试覆盖**：CSV/TSV 两列校验、编码兼容、去重、词性分组与音标清理、导入确认/取消/文件变化、备份恢复、删除作用域与失败写入、迁移兼容、权重与避免连续同词、主题对比度与损坏配置容错、四本词库条数与格式。

---

## 4. 不足与风险（按优先级）

### 4.1 高优先级

| # | 问题 | 证据 | 影响 | 建议 |
| --- | --- | --- | --- | --- |
| H1 | **无桌面交付形态** | `pyproject.toml` 只产 wheel；`docs/development.md` 明确“未提供包含 Python/Tk 的 EXE 安装包” | 用户必须自备 Python+Tk，双击 `start.bat` 依赖 `py` 启动器 | 引入 PyInstaller/Nuitka 打包，产出 EXE/MSI/DMG，做代码签名 |
| H2 | **数据目录策略绑定源码位置** | `app.py:60-65`：`library_dir()` 在项目根存在 `pyproject.toml` 时返回项目旁的 `词库/` | 源码移动/删除即丢词库；与桌面应用“用户数据独立”惯例相悖 | 统一落到平台应用数据目录，提供“迁移旧词库”一次性向导 |
| H3 | **多进程并发无保护** | `docs/validation.md` 多次列出“多实例同时编辑未验证”；代码仅做哈希乐观校验，无文件锁 | 两个实例同时导入/删除可互相覆盖，哈希校验只能事后报错 | 加单实例锁（mutex/锁文件）+ 文件级排他锁 + SQLite WAL |
| H4 | **架构耦合过重** | `app.py` 中 `Store` + `App` 共 660 行；`views.py:23-300` 动态向 `App` 注入 40+ 控件属性 | 改一个控件要跨文件追踪；单元测试难以脱离 Tk；新增功能成本递增 | 拆分为 Controller / Service / Repository / View，控件持有自身状态 |

### 4.2 中优先级

| # | 问题 | 证据 | 影响 | 建议 |
| --- | --- | --- | --- | --- |
| M1 | **性能随词库规模线性劣化** | `Store.choose()` 每次全量 `annotated()` + Python 端计算权重；`refresh()` 两次查全表；`refresh_list()` 全量 casefold 过滤 | 官方上限 50,000 条；大词库下换词和刷新会卡顿 | 把筛选/权重下推到 SQL；增量刷新；为 `events(day,kind)` 建索引 |
| M2 | **事件表无保留策略** | `events` 每 120 秒写一行，无清理/归档；`stats()` 全表 `COUNT(DISTINCT ...)` | 长期运行（一年约 26 万行）后统计与启动变慢 | 增加保留期与按日聚合表，定期归档 |
| M3 | **全局可变状态** | `ui.py:10-22,61-72` 的 `COLORS/THEMES/CURRENT_THEME` 是模块级单例；`repaint_theme` 靠色值字符串映射 | 多窗口/多实例主题串扰；重绘规则脆弱 | 引入 `ThemeService` 实例，控件显式绑定语义 token |
| M4 | **无日志与诊断** | 代码中无 `logging`，异常仅 `messagebox.showerror` | 用户报错无法复现，维护者拿不到上下文 | 结构化本地日志 + 可导出的诊断包（脱敏） |
| M5 | **CI 覆盖偏窄** | `.github/workflows/tests.yml` 只跑 27 项核心测试；GUI 脚本、打包构建、静态检查均未纳入 | UI 回归与打包回归只能靠手工 | CI 增加 headless GUI 冒烟、build、lint/type check、覆盖率门槛 |
| M6 | **无工程规范约束** | 全仓无类型标注、无 ruff/mypy/pytest 配置、无锁文件 | 重构缺少安全网，协作成本高 | 引入 `ruff` + `mypy` + dev 依赖组 + `pytest` |

### 4.3 低优先级 / 观察项

- **数据许可未核实**：`README.md` 与 `docs/development.md` 均写明四份词库材料授权尚未验证，公开发行前需确认；代码 MIT 不覆盖数据。
- **无障碍与国际化**：自绘 Canvas 按钮不暴露给屏幕阅读器；中文文案硬编码，无本地化框架。
- **学习模型较薄**：只有“标熟/重点 + 曝光衰减”，无复习间隔、遗忘曲线、测验与掌握度分级；统计口径为“接触”而非“记住”（README 已诚实说明）。
- **历史目录冗余**：`docs/archive/`、`work/` 含旧版工具与临时脚本，随版本演进会增加认知负担。
- **状态语义歧义**：`word_state` 以英文为键，跨词库同名词条共享标熟/重点状态；是否符合预期需产品层面确认并写入文档。

---

## 5. 距离“桌面级应用”缺少的技术手段

| 桌面能力 | 当前状态 | 需要补齐的技术手段 |
| --- | --- | --- |
| 一键安装 / 卸载 | 仅 wheel + bat | PyInstaller/Nuitka 冻结解释器与 Tcl/Tk；Inno Setup / WiX / DMG 制作安装包；卸载清理 |
| 代码签名与可信分发 | 无 | EV 证书签名、SmartScreen 信誉、HTTPS 更新源 |
| 自动更新 | 无 | 版本检查 + 增量/全量包下载 + 签名校验 + 静默安装 + 回滚 |
| 系统整合 | 无 | 开始菜单/桌面快捷方式、可选开机自启、托盘图标与右键菜单、全局热键、通知中心 |
| 单实例与并发 | 未验证、无保护 | 命名互斥体/锁文件、进程间消息唤醒、文件锁、SQLite WAL + busy_timeout |
| 多显示器与电源状态 | 未验证 | 虚拟桌面坐标持久化、DPI 变更监听、锁屏/睡眠恢复、远程桌面降级策略 |
| 数据治理 | 文件 + SQLite 手工同步 | 平台标准数据目录、schema 版本表与迁移框架、备份轮换与恢复 UI、导出/导入整包 |
| 运行可观测性 | 无日志 | 分级日志、崩溃转储、脱敏诊断导出、可选匿名遥测（需合规评估） |
| 性能保障 | 无基准 | 大词库压测、启动时长/换词延迟指标、CI 性能回归 |
| 安全与合规 | 哈希校验已做 | 数据授权核实、依赖 SBOM、最小权限、更新包签名 |

---

## 6. 结构优化建议（后续迭代参考）

### 6.1 建议的目标分层

```text
src/wordmoment/
  domain/         纯业务：Word, Library, ReviewState, 选词策略
  services/       LibraryService, ProgressService, ThemeService, ImportService
  repositories/   TsvLibraryRepository, SqliteProgressRepository, SettingsRepository
  ui/
    components/   自绘控件（无全局色值依赖，绑定 ThemeService）
    views/        DashboardView, SettingsView, LibraryView, WordListView
    floating/     FloatingCardController, WindowPlatformAdapter
  platform/       windows.py / darwin.py / linux.py（DPI、置顶、锁屏、托盘）
  migrations/     版本化 schema 迁移
  app.py         仅负责组装与生命周期（目标 < 150 行）
```

### 6.2 分阶段路线

**阶段 0 — 工程护栏（低风险、先做）**
- 建立 `dev` 依赖组：`ruff`、`mypy`、`pytest`、`pytest-cov`。
- 把 4 个 GUI 脚本改造成可选 `--headless` 的 CI 步骤；加入 wheel 构建检查。
- 固化验证矩阵：Windows 3.10/3.11/3.13 + macOS/Linux 最小冒烟。

**阶段 1 — 解耦（收益最高）**
- `App` 拆为 `AppController` + 四个 View 类，控件状态不再挂在 `App` 上。
- `ThemeService` 取代模块级 `COLORS/THEMES`，`repaint_theme` 改为 token 订阅。
- `Store` 拆出 `ProgressRepository`，选词策略独立为可注入对象，便于无 Tk 单测。

**阶段 2 — 数据治理**
- 统一数据目录到平台应用数据路径；提供旧 `词库/` 目录迁移向导。
- 引入 `schema_version` 迁移框架（替代散落的 PRAGMA 判断与 `rotation_v2` 标志）。
- 启动同步改为增量；为 `events` 增加按日聚合与保留期；加入文件锁与单实例。

**阶段 3 — 桌面化交付**
- PyInstaller 冻结 + 安装包 + 签名；自动更新器。
- 托盘驻留、全局热键、单实例唤醒、多显示器坐标记忆。
- 本地日志与诊断导出，建立用户反馈闭环。

### 6.3 重构纪律

- 每阶段只动一层，保持现有 27 项核心测试全绿；GUI 脚本作为每次 UI 改动的必跑项。
- 词库文件与 SQLite 的“文件权威”原则必须保留，这是当前数据安全的根基。
- 迁移旧数据时坚持“只增不改、可回滚”，延续项目已有的保守升级风格。

---

## 7. 结论

词刻的**产品功能已经可用且细节考究**（原子写入、双哈希、确认后写、备份恢复、主题即时生效、开启状态持久化），代码质量在个人项目中属于中上水平，文档与验证记录诚实完整。

它当前不是“半成品”，而是**停在脚本交付形态上的成熟功能原型**。补齐桌面级能力不需要重写业务，优先级建议为：**打包分发 → 数据目录与并发安全 → 架构解耦 → 可观测性与 CI 扩展 → 学习模型增强**。

本次审查未修改任何项目文件；报告写入位置为 `.workbuddy/reports/WordMoment-项目审查报告.md`。
