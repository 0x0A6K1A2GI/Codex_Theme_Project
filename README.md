# MONOLITH · 静界 — ChatGPT Desktop 极简主题

面向 `chatgpt-desktop 26.1215.41732`（Owl/Electron，Chromium 159）的现代极简主义 UI 主题与无损热注入工具。  
设计基线与 Token 扫描详情见 [THEME_SPEC.md](THEME_SPEC.md)。

## 视觉规范

- **美学方向**：现代建筑极简（Swiss Grid × 暖瓷石膏 / 阳极氧化石墨）。
- **色彩比例**：95% 暖调低饱和中性色 · 4% `1px` 极细结构线 · 1% 信号强调色（默认 Braun 朱砂 `#D94E28` / `#F06440`）。
- **字体栈**：`OpenAI Sans` + `Sarasa Gothic SC` / `Noto Sans CJK SC`；等宽 `JetBrainsMono Nerd Font` / `Maple Mono NF CN`（自动启用 `tabular-nums`）。
- **几何与层叠**：收紧圆角（`--codex-corner-radius-scale: 0.72`、Composer `14px`、发送钮 `8px`），主题 CSS 保持 **unlayered**，无需修改 `/usr/lib/chatgpt/` 系统包。

## 目录结构

| 路径 | 用途 |
| --- | --- |
| `themes/monolith-minimal.css` | 完整极简主题（双模式 + 高对比度 + 4 款强调色变体） |
| `scripts/inject_theme.py` | 零依赖 Python CDP 热注入 / 监听重载 / 一键还原脚本 |
| `scripts/scan_tokens.py` | ASAR Token 扫描器（升级后 `--diff` 对比差异） |
| `preview/index.html` | 离线交互式预览工作台（支持切换模式与强调色对比） |
| `data/` | 扫描产出的 5 份结构化 JSON 数据集 |
| `THEME_SPEC.md` | 完整 Token 分层与主题编写规范 |

## 快速使用

```bash
# 1) 带 CDP 启动 ChatGPT Desktop 并实时监听热重载（保留 ~/.config/chatgpt-flags.conf）
python3 scripts/inject_theme.py --launch --watch themes/monolith-minimal.css

# 2) 给已开启 CDP (默认 9229) 的实例注入一次
python3 scripts/inject_theme.py --once themes/monolith-minimal.css

# 3) 切换强调色变体：vermilion | cobalt | sage | ink
python3 scripts/inject_theme.py --once --accent cobalt themes/monolith-minimal.css

# 4) 强制浅色或深色（默认 auto 跟随应用）
python3 scripts/inject_theme.py --once --theme dark themes/monolith-minimal.css

# 5) 一键移除注入，恢复原生外观
python3 scripts/inject_theme.py --reset
```

## 升级维护

```bash
python3 scripts/scan_tokens.py --out-dir data-next --diff data/tokens.json
```
