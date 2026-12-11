# 全局主题与配色

顶部主题栏使用主色和对比文字；侧栏、导航和页面底色使用相应的主题色。正文卡片保持白底与深色文字，按钮、选中行、输入焦点和卡片边框随主题调整。删除操作使用红色。

| ID | 名称 | 主色 |
| --- | --- | --- |
| black | 经典黑 | #18181B |
| gray | 石墨灰 | #52525B |
| blue | 深海蓝 | #005CB9 |
| indigo | 英伦靛紫 | #23085A |
| purple | 明亮紫 | #7716BD |
| red | 活力红 | #EA0034 |

悬停、边线和浅底颜色由主色计算生成。自定义主题根据亮度选择黑色或白色文字，浅色主题使用较深的强调色与边框。

`ui.py` 中的 `THEMES`、`COLORS` 和 `set_theme()` 管理主题配置，`repaint_theme()` 更新现有控件。主题 ID 保存到 `settings.theme`，启动时读取，无效值回退为 black。

## 自定义主题与独立图标

“＋ 自定义主题”支持 1–16 字名称，以及 #RRGGBB、RRGGBB 或三位简写颜色。名称保持唯一，最多保存 50 个自定义主题。保存并应用后可编辑当前主题。

自定义主题保存在 `settings.custom_themes`，包含 id、name、color。调色板调用系统颜色选择器；Windows 取色笔支持点击屏幕取色和 Esc 取消。

`assets/icon.png` 用于侧栏及窗口图标，Windows 窗口使用 `assets/icon.ico`。图标独立于主题配色。

## 实现位置

- `ui.py`：配色计算、主题状态和控件重绘。
- `theme_dialog.py`：主题编辑、调色板和屏幕取色。
- `views.py`：主题入口及设置页面。
- `tests/test_themes.py`：颜色校验、对比度计算和配置加载检查。
- `tests/gui_theme_selection.py`：主题切换、保存及列表交互检查。
