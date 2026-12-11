# 测试说明

## 运行环境

项目使用 Python 3.10+，窗口检查需要 Tcl/Tk 和图形桌面会话。测试使用临时词库和数据库。

## 单元测试

```sh
python -m unittest discover -s tests -v
```

| 测试文件 | 检查内容 |
| --- | --- |
| test_backend.py | 配置解析、选词规则、数据库迁移、锁与维护任务 |
| test_branding.py | 应用名称、数据目录和环境变量 |
| test_rollback_compatibility.py | 历史记录与数据库结构兼容 |
| test_rotation.py | 重点及展示次数对选词权重的影响 |
| test_stability.py | 多进程竞争、强制终止恢复、启动故障与资源清理 |
| test_themes.py | 颜色格式、对比度计算和主题加载 |
| test_v2.py | 词库格式、释义整理、导入确认、文件变化校验、删除及备份恢复 |

## 窗口检查

依次运行以下命令：

```sh
python tests/gui_v2.py
python tests/gui_display.py
python tests/gui_fonts.py
python tests/gui_theme_selection.py
python tests/gui_feedback.py
python tests/gui_responsiveness.py
```

| 脚本 | 检查内容 |
| --- | --- |
| gui_v2.py | 默认词库、单条添加、导入确认、标记、多选删除、恢复与导航 |
| gui_display.py | 展示开关、定时与手动换词、弹窗、关闭重开及状态保存 |
| gui_fonts.py | 界面与浮卡字号、即时应用、输入校验及重启保存 |
| gui_theme_selection.py | 主题编辑、切换、取色、列表选择及浮卡拖动 |
| gui_feedback.py | 连续切换、过渡中断、控件销毁清理、反馈替换与关闭、减少动态效果的保存及恢复 |
| gui_responsiveness.py | 5000 词与 50000 条展示记录下的刷新、换词、滚动与选择保持 |

## 本机验证记录

2026-12-11，在 Windows / Python 3.13.9 下执行完整单元测试：47 项通过。上述六组窗口脚本均通过。

## 持续集成

`.github/workflows/tests.yml` 在 Windows 环境配置 Python 3.10、3.11、3.13 的单元测试，推送和 Pull Request 时触发。

## 手动检查

界面或平台相关修改可结合实际环境检查：

- 多显示器、不同缩放比例下的窗口布局与卡片位置。
- 锁屏、睡眠恢复和远程桌面后的显示与操作。
- 持续运行时的换词、记录保存和窗口响应。
- 系统词库备份恢复，以及用户词库目录的保留。
