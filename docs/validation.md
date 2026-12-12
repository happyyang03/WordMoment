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
| test_v2.py | 词库格式、释义整理、导入确认、文件变化校验、个人词库删除及默认词库只读 |
| test_library_export.py | 导出回读、失败写入、覆盖拦截、只读保护及个人副本兼容 |
| test_all_libraries.py | 跨词库来源、词条归属、标记及历史词条排除 |
| test_geometry.py | 左、上、右副屏坐标、超大卡片及移除屏幕后的位置约束 |
| test_history_cache.py | 统计增量更新、外部写入失效、跨日、清理、失败写入及新旧事件结构 |
| test_upgrades.py | 固定数据位置、词库位置迁移、设置及记录延续、迁移冲突、重复启动与高版本数据保护 |

## 窗口检查

依次运行以下命令：

```sh
python tests/gui_v2.py
python tests/gui_display.py
python tests/gui_fonts.py
python tests/gui_theme_selection.py
python tests/gui_feedback.py
python tests/gui_responsiveness.py
python tests/gui_all_libraries.py
python tests/gui_stress.py
python tests/gui_card_geometry.py
python tests/gui_masking.py
python tests/gui_upgrade.py
```

| 脚本 | 检查内容 |
| --- | --- |
| gui_v2.py | 默认词库只读与导出、个人词库单条添加、导入确认、标记、多选删除与导航 |
| gui_display.py | 展示开关、定时与手动换词、弹窗、关闭重开及状态保存 |
| gui_fonts.py | 界面与浮卡字号、即时应用、输入校验及重启保存 |
| gui_theme_selection.py | 主题编辑、切换、取色、列表选择及浮卡拖动 |
| gui_feedback.py | 连续切换、过渡中断、控件销毁清理、反馈替换与关闭、减少动态效果的保存及恢复 |
| gui_responsiveness.py | 5000 词与 50000 条展示记录下的刷新、换词、滚动与选择保持 |
| gui_all_libraries.py | 全部词库搜索、来源详情、相同及不同释义、标记和删除范围 |
| gui_stress.py | 连续换词、主题与标记切换、词库写入和导出、计时器与数据库重启检查 |
| gui_card_geometry.py | 模拟多屏负坐标、拖动缩放、最小尺寸、复位、保存与重启 |
| gui_masking.py | 英文及释义独立遮盖、点击显示、下一词重新遮盖、尺寸适配与设置保存 |
| gui_upgrade.py | 设置、换词间隔、个人词库、标记与展示记录经过两次界面启动保持 |

## 本机验证记录（2026-12-11）

Windows / Python 3.13.9：72 项单元测试及上述十一组窗口脚本通过。多屏边界使用模拟数据验证，未进行多台物理显示器的完整实机验收。连续操作测试不替代长期挂机验收。

5000 个词、200000 条展示记录，5 次连续操作采样：“选词、记录、统计”中位数由 125.52 毫秒降至 16.62 毫秒；重复统计查询由 84.36 毫秒降至 0.20 毫秒。缓存首次构建及数据变化后的重建不属于重复命中场景。

本轮代码、数据、报告与构建检查见[项目复查记录](review.md)。

## 持续集成

`.github/workflows/tests.yml` 在 Windows 环境配置 Python 3.10、3.11、3.13 的单元测试，推送和 Pull Request 时触发。

## 手动检查

界面或平台相关修改可结合实际环境检查：

- 多显示器、不同缩放比例下的窗口布局与卡片位置。
- 锁屏、睡眠恢复和远程桌面后的显示与操作。
- 持续运行时的换词、记录保存和窗口响应。
- 默认词库只读、导出结果与个人词库目录的保留。
