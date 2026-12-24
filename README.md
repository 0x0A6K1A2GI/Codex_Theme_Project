# Codex_Theme_Project

Codex Desktop 主题设计仓库。

## 目标

为 Codex Desktop（Linux `chatgpt-desktop` 包内的 Codex shell）设计一套主题。与姊妹仓库 [Theme_Project](../Theme_Project)（Claude 暖纸风格）相互独立，视觉方向另行确定。

## 定制切入点（待验证）

- 配置层：`~/.codex/config.toml` 的 `[desktop]` 段已支持基础外观设置（`appearanceTheme`、`appearanceLightCodeThemeId`、`appearanceDarkCodeThemeId`、`appearance{Light,Dark}ChromeTheme` 的 accent / ink / surface / contrast / fonts / semanticColors）。
- 样式层：参考 `Theme_Project/chatgpt-desktop/` 的 `app.asar` 注入方案，对 Electron 窗口 `insertCSS` 覆盖应用设计令牌（`--app-color-*`、`--color-*`、`--color-token-*`、`--codex-*`）。
- 运行时信息：应用目录 `/usr/lib/chatgpt`，用户数据目录 `~/.config/Codex`。

## 目录结构

尚未加入主题；各主题目录、安装脚本与预览素材在首套主题落地后补充。

## License

本仓库内容采用 GNU General Public License v3.0 only（GPL-3.0-only）授权，详见 [LICENSE](LICENSE)。
