# Codex Theme Project — ChatGPT Desktop 主题合集

面向 `chatgpt-desktop 26.1215.41732`（Owl/Electron，Chromium 159）的自定义 UI 主题合集与无损 CDP 热注入工具。  
设计基线与 Token 扫描详情见 [THEME_SPEC.md](THEME_SPEC.md)。

## 内置主题

| 主题文件 | 风格 | 字体策略 | 特色 |
| --- | --- | --- | --- |
| `themes/warm-paper.css` | **Claude · 暖纸**（仿 `claude-desktop` 暖纸主题） | 保留原生字体（如 `LXGW WenKai Screen`） | 三层纯 Alpha SVG 纸纹（纤维 + 云斑 + 噪点）、**缝线账本纸条工具行**（空心→实心赤陶圆点 + 焊死顶盖 + 常显赤陶箭头 + 图库无缝面板）、赤陶渐变用户气泡框与 `2px` 书签线、无底框赤陶行内代码、立体 `kbd` 键帽、手绘渐变 `hr`、悬浮纸片 Composer |
| `themes/monolith-minimal.css` | **MONOLITH · 静界**（现代建筑极简） | `OpenAI Sans` + `Sarasa Gothic SC` / `JetBrainsMono Nerd Font` | 95/4/1 暖瓷石膏 / 阳极氧化石墨色系、`1px` hairline 分层、收紧圆角、4 款强调色变体（`vermilion \| cobalt \| sage \| ink`） |

## 目录结构

| 路径 | 用途 |
| --- | --- |
| `themes/warm-paper.css` | 温暖纸质感主题（双模式：暖宣纸 Light / 烛光墨纸 Dark） |
| `themes/monolith-minimal.css` | 现代极简主义主题（双模式 + 高对比度 + 4 款强调色） |
| `scripts/inject_theme.py` | 零依赖 Python CDP 热注入 / 监听重载 / 一键还原脚本 |
| `scripts/scan_tokens.py` | ASAR Token 扫描器（升级后 `--diff` 对比差异） |
| `preview/index.html` | 离线交互式预览工作台（支持「暖纸 / 静界」与模式切换） |
| `data/` | 扫描产出的 5 份结构化 JSON 数据集 |
| `THEME_SPEC.md` | 完整 Token 分层与主题编写规范 |

## 快速使用

```bash
# 1) 启动并实时注入「暖纸」主题（保留 ~/.config/chatgpt-flags.conf）
python3 scripts/inject_theme.py --launch --watch themes/warm-paper.css

# 2) 切换到「暖纸」浅色 / 深色（默认 auto 跟随应用）
python3 scripts/inject_theme.py --once --theme light themes/warm-paper.css
python3 scripts/inject_theme.py --once --theme dark themes/warm-paper.css

# 3) 切换到「静界」极简主题（可选强调色：vermilion | cobalt | sage | ink）
python3 scripts/inject_theme.py --once --accent cobalt themes/monolith-minimal.css

# 4) 一键移除注入，恢复原生外观
python3 scripts/inject_theme.py --reset
```

## 升级维护

```bash
python3 scripts/scan_tokens.py --out-dir data-next --diff data/tokens.json
```
