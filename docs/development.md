# 开发与项目结构

```text
WordMoment/
├── .github/             # 持续检查、问题和拉取请求模板
├── docs/                # 开发说明与验证记录
├── examples/            # 用户导入示例
├── src/wordmoment/      # 应用包与随包提供的默认词库
├── tests/               # 核心测试与桌面窗口检查
├── tools/               # 词库整理工具
├── app.py               # 源码直接启动入口
├── start.bat            # 原有 Windows 启动入口
├── pyproject.toml       # Python 项目与打包配置
├── CONTRIBUTING.md
├── LICENSE
└── README.md
```

## 运行与检查

直接执行 `python app.py`，无需安装包或额外运行依赖，系统需具备 Tk。
可选安装方式：`python -m pip install -e .`，之后使用 `wordmoment` 或 `python -m wordmoment`。安装可能需要下载 setuptools。本仓库尚未发布至 PyPI，不要假设 PyPI 的同名项目属于本项目。

```sh
python -m unittest discover -s tests -v
python tests/gui_smoke.py
```

窗口检查需图形桌面，会创建临时数据库并自动关闭窗口。可选 `--capture` 生成 work/dashboard.png，需要 Pillow，仅用于检查截图，不是应用运行依赖。历史结果与未验证项见 [validation.md](validation.md)。GitHub 工作流运行核心测试，不运行桌面窗口检查。

## 词库

随包数据位于 `src/wordmoment/data`。来源、许可和覆盖报告也随包保存；不得将第三方数据误标为本项目原创。将 ECDICT 原始 CSV 放在 `work/ecdict.csv` 后，在任意目录执行 `python <项目路径>/tools/build_vocab.py`，可重新生成默认词库和报告。源校验值见 coverage.json。

## 数据兼容

源码位置不影响用户数据。Windows 新用户数据在 `%LOCALAPPDATA%/WordMoment`，macOS 在 `~/Library/Application Support/WordMoment`，Linux 在 `$XDG_DATA_HOME/wordmoment`（默认 ~/.local/share）。均使用 words.sqlite3。

`WORDMOMENT_DATA` 可指定目录，兼容旧 `DESKTOP_WORDS_DATA`；新变量优先。新目录没有数据库且旧 DesktopWords（Linux 为 desktop-words）目录有数据库时，继续使用旧目录，不移动数据；新旧均存在时优先新目录，不合并。实际目录在 UI 显示。环境变量适合临时测试，勿修改真实用户数据运行测试。

## 发布边界

pyproject.toml 声明源码包与 wheel 的词库文件；这不等于已提供含 Python/Tk 的 Windows 安装包。尚未完成安装包发布流程。start.bat 按用户要求保留原行为，py 启动器缺失问题暂未修改。
