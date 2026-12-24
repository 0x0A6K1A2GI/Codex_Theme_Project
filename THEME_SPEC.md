# ChatGPT Desktop（Owl/Electron）Token 扫描报告与主题规范

> 扫描基线：`chatgpt-desktop 26.1215.41732`（`prod` / `chatgpt`）｜Chromium `159.0.8154.113`｜Tailwind CSS `v4.3.3`  
> 主样式：`webview/assets/4ee1ff793df8.css`（1,766,900 bytes）  
> 扫描时间：2026-12-24（UTC `2026-12-24T04:02Z`）｜工具：[scan_tokens.py](file:///home/akagisan/AAAmySpace/Project/Original/Codex_Theme_Project/scripts/scan_tokens.py)

---

## 1. 数据集索引与复跑命令

本规范所有统计均来自只读扫描 `/usr/lib/chatgpt/resources/webview.asar` 与 `/usr/lib/chatgpt/resources/app.asar` 生成的结构化数据集：

| 文件 | 大小/体量 | 内容 |
| --- | --- | --- |
| [meta.json](file:///home/akagisan/AAAmySpace/Project/Original/Codex_Theme_Project/data/meta.json) | 26 KB | 版本信息、HTML 入口、完整 CSP 指令、`@layer` 字节范围、120 个内嵌字体文件、颜色函数计数 |
| [tokens.json](file:///home/akagisan/AAAmySpace/Project/Original/Codex_Theme_Project/data/tokens.json) | 1.7 MB | 主 CSS **2,109** 个唯一自定义属性（含作用域、值、层、引用次数、分类）、387 个 `data-*` 状态属性、Top 120 枢纽 Token、1,446 个 `async` 独有变量索引 |
| [hardcoded-colors.json](file:///home/akagisan/AAAmySpace/Project/Original/Codex_Theme_Project/data/hardcoded-colors.json) | 104 KB | 非自定义属性声明中的 **341 条规则 / 411 处** 静态颜色出现记录（按层/作用域/属性/色值聚合） |
| [themes-builtin.json](file:///home/akagisan/AAAmySpace/Project/Original/Codex_Theme_Project/data/themes-builtin.json) | 66 KB | Electron/Browser 默认 `chromeTheme`、**29 套**内置外观预设、**64 套** Pierre/Shiki 语法主题、**113 个**运行时注入变量、JS `setProperty` 清单、`app.asar` schema |
| [files-summary.json](file:///home/akagisan/AAAmySpace/Project/Original/Codex_Theme_Project/data/files-summary.json) | 14 KB | 全部 **733 个** CSS 文件变量数、相对主 CSS 的新增变量数、重复/子集副本检测 |

### 复跑与版本升级 diff

```bash
# 重新扫描
python3 scripts/scan_tokens.py --out-dir data

# ChatGPT Desktop 升级后与上一版对比
python3 scripts/scan_tokens.py --out-dir data-next --diff data/tokens.json
```

---

## 2. 主题管线与架构总览

ChatGPT Desktop（Linux 包 `chatgpt-desktop`）的桌面壳基于 OpenAI 定制的 Owl（Electron/Chromium），前端 UI 全部打包在本地 `webview.asar`，外观系统分为**静态 CSS 层 + 运行时 JS 计算注入层**：

```mermaid
flowchart TD
  A["~/.codex/config.toml<br/>[desktop] appearance*"] --> B["app.asar (early-bootstrap.js)<br/>无 ASAR 完整性校验, 加载 webview.asar/webview"]
  B --> C["preload.js<br/>设置 data-codex-window-type / data-theme /<br/>data-contrast / data-codex-os 等属性"]
  C --> D["webview/index.html<br/>预声明 @layer properties, theme, base, components, utilities"]
  D --> E["4ee1ff793df8.css (Tailwind v4.3.3)<br/>@layer components → properties → theme → base → utilities + 64.7KB unlayered"]
  E --> F["250993.*.js (ncZO + VsYN + t7G8)<br/>将 chromeTheme 动态编译为 113 个变量<br/>写入 &lt;style data-codex-app-themes&gt; (@layer theme)"]
  F --> G["独立子窗口同步 (107843 / 686323)<br/>镜像 style[data-codex-app-themes] 与 html 属性/内联 --* 变量"]
  G --> H["自定义主题覆盖层 (推荐: unlayered CSS)<br/>压过全部 @layer, 无需大面积 !important"]
```

### 关键架构发现

1. **主 CSS 解析覆盖率 100%**：主 CSS 正则提取 `2,111` 个 `--*:`，减去 `@container style(--user-message-background-luminance:0)` 与 `@container style(--wallpaper-tint-enabled:true)` 两个容器查询条件后，实际定义共 **2,109 个 Token**，全部解析入库。
2. **核心动态引擎位置**：`webview/assets/async/250993.2b14a1680d.js`（内部模块 `jCYz`、`m8yg`、`c52y`、`VsYN`、`t7G8`、`ncZO`）。每次主题切换或启动时，它把 `chromeTheme`（`accent`/`contrast`/`ink`/`surface`/`opaqueWindows`/`fonts`/`semanticColors`）算出衍生色阶后写入：
   - `<style data-codex-app-themes>`（**包装在 `@layer theme { ... }` 内**）
   - `document.documentElement.dataset`：`data-theme`、`data-accent-source`、`data-appearance-preset`
3. **`7f9aada4f29d.css` 是影子副本**：`webview/assets/async/7f9aada4f29d.css`（1.75 MB，2,105 变量）完全是主 CSS `4ee1ff793df8.css` 的子集，无独立变量。
4. **`webview.asar` 加载逻辑无校验**：`app.asar/.vite/build/early-bootstrap.js` 仅通过 `lstatSync` 检查同级是否存在 `webview.asar` 文件，不存在则回退到 `webview/` 目录。

---

## 3. CSS 层叠顺序、优先级与状态选择器

### 3.1 `@layer` 字节范围与优先级

`webview/index.html` 与 `detached-window.html` 在 `<head>` 最顶部预声明了层顺序：

```css
@layer properties, theme, base, components, utilities;
```

主 CSS `4ee1ff793df8.css` 内各块实际位置：

| 声明顺序（低 → 高） | 字节区间 | 字节数 | 定义 Token 数 | 静态颜色出现 | 备注 |
| --- | --- | ---: | ---: | ---: | --- |
| `properties` | `31,552..34,721` | 3,169 | 109 | 0 | Tailwind `@property` 注册 |
| `theme` | `34,721..271,070` | 236,349 | **1,602** | 0 | **核心 Design Tokens** + 运行时 `style[data-codex-app-themes]` |
| `base` | `271,070..275,858` | 4,788 | 1 | 3 | 全为 `#0000` 透明 reset |
| `components` | `0..31,552` | 31,552 | 27 | 1 | 组件 CSS Modules 与 `#0000` outline |
| `utilities` | `275,858..1,702,186` | 1,426,328 | 456 | **403** | Tailwind 原子类与任意值类名 |
| **`unlayered`** | `1,702,186..1,766,900` | **64,714** | **207** | 4 | 尾部未分层样式（`--app-shell-*`、`--bg-*`、`--border-*`、`--codex-corner-*` 等） |

> [!IMPORTANT]
> **注入优先级黄金法则**：  
> - 运行时 `<style data-codex-app-themes>` 包在 `@layer theme` 里，优先级低于 `base`/`components`/`utilities`，更低于 **unlayered（未分层）CSS**。  
> - 因此，自定义主题样式表只要保持 **unlayered**，即使选择器仅写 `:root` / `[data-theme="dark"]`，也会稳稳压过主 CSS 五个 `@layer` 和运行时 `chromeTheme` 计算结果。  
> - **唯一需要留意同层竞争的地方**是主 CSS 尾部那 **64,714 bytes 的 `unlayered` 区**（207 个 Token，含部分 `--app-color-background-*`、`--app-shell-page-window-fill`、`--bg-*`、`--border-*`、`--codex-chat-*`、`--codex-corner-*`）：确保自定义样式表加载在主 CSS 之后，或提高 1 级选择器权重（如 `:root[data-theme="dark"]`）。

### 3.2 核心状态与环境选择器

`tokens.json` 共扫出 **387 个 `data-*` 状态属性**，主题编写必须掌握的关键开关如下：

| 选择器 / 属性 | 取值 | 作用与注意事项 |
| --- | --- | --- |
| `[data-theme]` | `"light"` \| `"dark"` \| `""` \| 缺失 | 主亮/暗开关；`t7G8` 使用 `:root:not([data-theme]), [data-theme=""], [data-theme="light"]` 和 `[data-theme="dark"]` |
| `.light` / `.dark` | 类名 | 局部强制亮/暗子树（兼容容器） |
| `[data-contrast]` | `"normal"` \| `"high"` | 高对比度覆写：`:root[data-contrast="high"], :root[data-contrast="high"] [data-theme]` |
| `[data-appearance-preset]` | 29 个预设名（见 §5） | 切换预设时影响部分语义色（如 `--color-accent`、`--color-background-accent-solid`、`--app-color-accent-*`） |
| `[data-accent-source]` | `"chatgpt"` \| `"custom"` | 决定是否使用 ChatGPT 账户强调色 |
| `[data-codex-window-type]` | `"electron"` \| `"browser"` \| `"extension"` | 桌面端固定为 `"electron"` |
| `[data-codex-window-chrome]` | `"native"` \| `"application-menu"` | Linux 与 Windows 默认 `"application-menu"` |
| `[data-codex-os]` | `"darwin"` \| `"win32"` \| `"linux"` | 平台差异（如 macOS 独有启动毛玻璃填充） |
| `[data-reduced-motion]` | `"true"` \| `"false"` | 动效减弱开关（主题若加动画必须尊重此属性） |
| `[data-wallpaper-tint-enabled]` | 容器样式变量 | 启用壁纸取色叠加（配合 `--wallpaper-average-color`） |
| `[data-user-message-background-luminance]` | `0` 等容器变量 | 动态决定用户气泡内文字选区反色 |

### 3.3 `light-dark()` 与 `color-scheme` 核心机制

> [!WARNING]
> **最大防炸雷提示：`--gray-*` 在暗色模式下是反转的！**  
> 主 CSS 对大量核心变量使用 CSS 原生 `light-dark(lightValue, darkValue)`，它完全依赖当前元素的 `color-scheme`（由 `[data-theme=light]` / `[data-theme=dark]` 设置 `color-scheme: light/dark`）。  
> - 浅色下 `--gray-0` 是 `#fff`、`--gray-850` 是 `#1c1c1c`；  
> - 暗色下 `--gray-0` 是 `#0d0d0d`、`--gray-850` 是 `#dcdcdc`。  
> - **`--gray-fixed-*` 才是不随明暗反转的固定灰阶**（例如 `--gray-fixed-0: #fff`、`--gray-fixed-900: #181818`）。  
> - 若你直接覆写 `--gray-0: #ffffff;`（未包 `light-dark()` 且未限定 `[data-theme]`），**暗色模式会直接变成惨白闪瞎眼**！正确做法是始终使用 `light-dark(浅, 深)`，或拆成 `:root[data-theme="light"]` 与 `:root[data-theme="dark"]` 两块。

---

## 4. 四级 Token 分层规范与核心对照表

主 CSS `2,109` 个 Token 按分类统计（详见 `data/tokens.json`）：

| 分类 | 数量 | 说明 |
| --- | ---: | --- |
| `palette-primitive` | 334 | `--gray-*`、`--gray-fixed-*`、`--blue-*` 等底层色阶 |
| `color-background` | 180 | `--color-background-*` 表面/按钮/气泡/状态底色 |
| `color-text` | 144 | `--color-text-*` 文字层级 |
| `typography` / `typography-scale` | 193 | 字体族、字号、行高、字重、字距 |
| `layout-spacing` | 158 | `--spacing`（被引用 **3,108 次**）、尺寸与间距 |
| `app-chrome-semantic` | 76 | `--app-color-*`、`--codex-theme-*`（壳层与动态色） |
| `domain-semantic` | 65 | 聊天/头像/图表/用量/文件色 |
| `codex-semantic` | 60 | `--color-codex-*`（Diff/Git/编辑器/语法） |
| `color-other` | 55 | `--color-surface`、`--color-text`、`--color-border`、`--color-accent` 等枢纽 |
| `shadow` / `color-ring` / `radius` / `color-border` | 158 | 阴影（41）、聚焦环（41）、圆角（40）、边框（36） |
| `code-editor-token` | 33 | `--color-token-*`（编辑器与 VS Code 风格兼容变量） |
| `app-shell-layout` / `app-menu` | 34 | 壳层高度、侧栏底色、窗口填充、应用菜单 |
| `motion` / `vendor-library` / `ui-primitive` | 27 | 动效、KaTeX/CodeMirror/Pierre 等 |
| `tailwind-internal` / `component-other` / `border-misc` | 592 | `--tw-*` 等内部变量与局部组件变量（**一般勿全局改**） |

### 4.1 L0：运行时输入基座（`chromeTheme` Schema）

在 `~/.codex/config.toml` 的 `[desktop.appearanceLightChromeTheme]` / `[desktop.appearanceDarkChromeTheme]` 中受支持，并映射为 `--codex-base-*`：

| 字段 | 类型 / 约束 | Electron 默认（Light） | Electron 默认（Dark） | Browser 默认（Light / Dark） |
| --- | --- | --- | --- | --- |
| `accent` | `#RRGGBB` | `#339cff` | `#339cff` | `#3a83f7` / `#3a83f7` |
| `accentSource` | `"chatgpt"` \| `"custom"` | 可选 | 可选 | `"chatgpt"` / `"chatgpt"` |
| `contrast` | 整数 `0..100` | `45` | `60` | `45` / `60` |
| `ink` | `#RRGGBB` | `#1a1c1f` | `#ffffff` | `#0d0d0d` / `#ededed` |
| `surface` | `#RRGGBB` | `#ffffff` | `#181818` | `#fcfcfc` / `#000000` |
| `opaqueWindows` | `boolean` | `false` | `false` | `true` / `true` |
| `fonts` | `{ ui?, uiFace?, code?, codeFace?, content?, contentFace? }` | `{code:null, ui:null}` | `{code:null, ui:null}` | 同左 |
| `semanticColors.diffAdded` | `#RRGGBB` | `#00a240` | `#40c977` | 同 Electron |
| `semanticColors.diffRemoved` | `#RRGGBB` | `#ba2623` | `#fa423e` | 同 Electron |
| `semanticColors.skill` | `#RRGGBB` | `#924ff7` | `#ad7bf9` | 同 Electron |

运行时输入基变量：`--codex-base-accent`、`--codex-base-contrast`、`--codex-base-ink`、`--codex-base-surface`。  
另：`appearanceTheme`（`system` / `light` / `dark`）、`appearanceLightCodeThemeId`、`appearanceDarkCodeThemeId`、`accessibilityHighContrast`。

### 4.2 L1：原始灰阶（`--gray-*` 动态反转对照）

| 变量 | 引用数 | 默认值 `light-dark(浅, 深)` | 说明 |
| --- | ---: | --- | --- |
| `--gray-0` | 10 | `light-dark(#fff,#0d0d0d)` | 最底层画布背景基准 |
| `--gray-25` | 2 | `light-dark(#fcfcfc,#101010)` | 次级微抬高背景 |
| `--gray-50` | 6 | `light-dark(#f9f9f9,#131313)` | `--color-surface-secondary` 浅色基准 |
| `--gray-75` | 6 | `light-dark(#f3f3f3,#161616)` | 侧栏/工具条浅灰 |
| `--gray-100` | 10 | `light-dark(#ededed,#181818)` | `--color-surface-secondary` 暗色基准 |
| `--gray-150` | 7 | `light-dark(#dfdfdf,#1c1c1c)` | 轻分隔/悬浮面 |
| `--gray-200` | 11 | `light-dark(#cdcdcd,#212121)` | `--color-surface` 暗色基准 |
| `--gray-300` | 13 | `light-dark(#afafaf,#303030)` | 按钮/边框灰 |
| `--gray-400` | 10 | `light-dark(#8f8f8f,#414141)` | `--color-text-tertiary` 浅色基准 |
| `--gray-500` | 9 | `#5d5d5d` | 中性锚点（不反转） |
| `--gray-600` | 6 | `light-dark(#414141,#8f8f8f)` | `--color-text-tertiary` 暗色基准 |
| `--gray-700` | 5 | `light-dark(#303030,#afafaf)` | `--color-text-secondary` 暗色基准 |
| `--gray-750` | 2 | `light-dark(#282828,#b9b9b9)` | `--color-text` 浅色基准 |
| `--gray-850` | 3 | `light-dark(#1c1c1c,#dcdcdc)` | `--color-text` 暗色基准 |
| `--gray-900` | 4 | `light-dark(#181818,#ededed)` | 高对比墨色 |
| `--gray-1000` | 6 | `light-dark(#0d0d0d,#fff)` | 极值墨色 |
| `--alpha-10` / `--alpha-12` | 4 / 8 | `light-dark(#0d0d0d1a,#ffffff1a)` / `...1f` | 通用边框透明度 |

### 4.3 L2：语义枢纽 Token（改 1 处影响全局）

| 变量 | 引用数 | 所在层 | 默认值 / 映射 | 影响范围 |
| --- | ---: | --- | --- | --- |
| `--color-text` | **408** | theme, utilities, unlayered | `light-dark(var(--gray-750),var(--gray-850))` | 全站主文字色 |
| `--color-text-secondary` | 48 | theme | `light-dark(var(--gray-500),var(--gray-700))` | 次要文字/时间戳 |
| `--color-text-tertiary` | 62 | theme | `light-dark(var(--gray-400),var(--gray-600))` | 提示/禁用/占位文字 |
| `--color-background-secondary-ghost-hover` | **162** | theme, utilities | 透明幽灵按钮 hover | 列表/工具栏悬停反馈 |
| `--color-surface` | **147** | theme, utilities, unlayered | `light-dark(var(--gray-0),var(--gray-200))` | 主内容区表面 |
| `--color-surface-secondary` | — | theme | `light-dark(var(--gray-50),var(--gray-100))` | 二级表面 |
| `--color-surface-tertiary` | — | theme | `light-dark(var(--gray-75),var(--gray-50))` | 三级凹陷/窗口底色 |
| `--color-border` | **124** | theme, utilities | `light-dark(var(--alpha-10),var(--alpha-12))` | 全站通用分割线/描边 |
| `--color-accent` | 27 | theme, utilities | `var(--blue-400)`（预设可覆盖） | 品牌/强调主色 |
| `--codex-theme-accent-color` | 4 | theme | `var(--codex-base-accent,var(--app-color-accent-blue))` | Codex 强调色桥接 |
| `--color-background-accent-solid` | 6 | theme | 默认中性实色；非 `codex` 预设切到 `var(--color-accent)` | 主强调实心按钮 |
| `--color-background-composer-primary` | 8 | theme | `var(--color-background-primary-solid)` | 输入框主发送按钮 |
| `--color-background-user-message` | 1 | theme | 运行时为 `color-mix(in oklab, var(--color-text) 5%, transparent)` | 用户气泡底色 |
| `--app-color-background-surface` | 6 | theme, unlayered | `light-dark(var(--gray-fixed-0),var(--gray-fixed-900))` | 应用主窗口面 |
| `--app-color-background-surface-under` | — | theme, unlayered | 运行时根据 `surface` 与 `contrast` 计算 | 侧栏/下沉底面 |
| `--app-color-background-elevated-primary` | — | theme, unlayered | `light-dark(var(--gray-fixed-0),var(--gray-fixed-800))` | 弹窗/卡片浮层 |
| `--app-color-background-editor-opaque` | — | theme | `light-dark(var(--gray-fixed-100),var(--gray-fixed-800))` | 代码块/编辑器不透明底 |
| `--app-color-text-foreground` | — | theme | 运行时源自 `chromeTheme.ink` | 应用级前景色 |
| `--app-color-text-accent` | — | theme | 运行时自动对比度计算 | 应用级强调文字 |
| `--app-shell-sidebar-docked-background` | 4 | utilities | `var(--color-surface)` | 停靠侧栏背景 |
| `--app-shell-page-window-fill` | 2 | unlayered | `light-dark(var(--color-surface-secondary),var(--color-surface-tertiary))` | 页面外壳底色 |
| `--app-shell-panel-background` | 3 | utilities | `transparent` | 主面板透明层（毛玻璃关键） |
| `--app-shell-header-height` | 8 | utilities | `calc(var(--spacing) * 9)` | 顶栏高度（36px） |
| `--color-token-bg-primary` | — | theme | `var(--color-token-side-bar-background)` | 兼容编辑器容器背景 |
| `--color-token-border-default` | — | theme | `var(--color-border,var(--app-color-text-foreground))` | 兼容编辑器边框 |
| `--color-token-foreground` | — | theme | `var(--app-color-text-foreground)` | 兼容编辑器前景 |
| `--color-codex-diff-added` / `-deleted` | — | theme | `var(--app-color-editor-added)` / `-deleted` | Diff 增删背景 |
| `--color-codex-git-added` / `-deleted` / `-modified` | — | theme | `var(--app-color-decoration-*)` | Git 状态色 |
| `--color-codex-syntax-*` | — | theme | `light-dark(...)`（如 `--color-codex-syntax-attribute`） | 内联语法高亮 fallback |

> **注意**：`--color-background-primary`、`--color-background-panel`、`--color-border-light`、`--color-border-heavy` 等变量**不在主 CSS 静态定义**，而是由运行时 `ncZO`/`t7G8` 或 `async/*.css` 按需注入（完整 231 个引用但未在主 CSS 定义的变量见 `data/tokens.json → summary.referencedButUndefinedInMainCss`）。

### 4.4 L3：字体、圆角、阴影与几何 Token

#### 字体链（已验证 JS + CSS 完整链路）
- UI 字体：`--font-ui-family` → `--font-sans`（默认回退 `--font-sans-default: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif`）
- 等宽字体：`--font-code-family` → `--font-mono`（默认回退 `--font-mono-default: ui-monospace, "SFMono-Regular", "SF Mono", menlo, consolas, "Liberation Mono", monospace`）
- 正文/文档字体：`--codex-content-font-family` → `--font-content`（默认回退 `var(--font-sans)`）
- 字号与字重：`--font-ui-size`（`var(--text-base)`）、`--font-code-size`（`var(--text-sm)`）、`--font-ui-weight`、`--codex-chat-font-size-override`、`--codex-chat-code-font-size-override`

#### 圆角阶梯（改 `-base` 即可全局切换方角/圆润风）
| Token | 引用数 | 基础变量 | 默认值 |
| --- | ---: | --- | --- |
| `--radius-2xs` / `--radius-xs` | 1 / 5 | `--radius-2xs-base` / `--radius-xs-base` | `0.125rem` / `0.25rem` |
| `--radius-sm` | 12 | `--radius-sm-base` | `0.375rem` |
| `--radius-md` | 42 | `--radius-md-base` | `0.5rem` |
| `--radius-lg` | 34 | `--radius-lg-base` | `0.625rem` |
| `--radius-xl` | 47 | `--radius-xl-base` | `0.75rem` |
| `--radius-2xl` | 39 | `--radius-2xl-base` | `1rem` |
| `--radius-3xl` / `--radius-4xl` | 22 / 4 | `--radius-3xl-base` / `--radius-4xl-base` | `1.25rem` / `1.5rem` |
| `--codex-corner-radius-scale` | 1 | unlayered | `1`（联动缩放圆角倍率） |
| `--codex-corner-shape` | — | unlayered | 超椭圆/圆角形状控制 |

#### 阴影与层级
- Tailwind 阴影：`--shadow-sm`（`0px 1px 2px -1px #00000014`）、`--shadow-md`（`0px 2px 4px -1px #00000014`）、`--shadow-lg`（`0px 4px 8px -2px #0000001a`）、`--shadow-xl`、`--shadow-2xl`、`--shadow-card`
- 海拔体系：`--shadow-color`（默认 `0 0 0`，**三元组格式，不含 `rgb()`**）、`--shadow-alpha-*`、`--elevation-*-geo`、`--shadow-100..400`

---

## 5. 内置 29 套外观预设与 64 套代码高亮主题

内置预设定义于 `250993.2b14a1680d.js`（模块 `c52y`），完整 JSON（含 `palette` 与 `semanticColors`）已导出到 [themes-builtin.json](file:///home/akagisan/AAAmySpace/Project/Original/Codex_Theme_Project/data/themes-builtin.json)。

| 预设 ID | Light `(bg / ink / accent)` | Dark `(bg / ink / accent)` | 绑定语法主题（Light / Dark） |
| --- | --- | --- | --- |
| `codex` | 继承默认 | 继承默认 | `Codex Light` / `Codex Dark` |
| `absolutely` | `#f9f9f7 / #2d2d2b / #cc7d5e` | `#2d2d2b / #f9f9f7 / #cc7d5e` | `Absolutely Light` / `Absolutely Dark` |
| `ayu` | — | `#10141c / #bfbdb6 / #e6b450` | — / `ayu-dark` |
| `catppuccin` | `#eff1f5 / #4c4f69 / #8839ef` | `#1e1e2e / #cdd6f4 / #cba6f7` | `catppuccin-latte` / `catppuccin-mocha` |
| `dracula` | — | `#282a36 / #f8f8f2 / #ff79c6` | — / `dracula` |
| `everforest` | `#fdf6e3 / #5c6a72 / #93b259` | `#2d353b / #d3c6aa / #a7c080` | `everforest-light` / `everforest-dark` |
| `github` | `#ffffff / #1f2328 / #0969da` | `#0d1117 / #e6edf3 / #1f6feb` | `github-light-default` / `github-dark-default` |
| `gruvbox` | `#fbf1c7 / #3c3836 / #458588` | `#282828 / #ebdbb2 / #458588` | `gruvbox-light-medium` / `gruvbox-dark-medium` |
| `linear` | `#fcfcfd / #1b1b1b / #5e6ad2` | `#0f0f11 / #e3e4e6 / #606acc` | `Linear Light` / `Linear Dark` |
| `lobster` | — | `#111827 / #e4e4e7 / #ff5c5c` | — / `Lobster Dark` |
| `material` | — | `#212121 / #eeffff / #80cbc4` | — / `material-theme-darker` |
| `matrix` | — | `#040805 / #b8ffca / #1eff5a` | — / `Matrix Dark` |
| `monokai` | — | `#272822 / #f8f8f2 / #99947c` | — / `monokai` |
| `night-owl` | — | `#011627 / #d6deeb / #44596b` | — / `night-owl` |
| `nord` | — | `#2e3440 / #d8dee9 / #88c0d0` | — / `nord` |
| `notion` | `#ffffff / #37352f / #3183d8` | `#191919 / #d9d9d8 / #3183d8` | `Notion Light` / `Notion Dark` |
| `og` | — | `#343541 / #d1d5db / #10a37f` | — / `OG Dark` |
| `one` | `#fafafa / #383a42 / #526fff` | `#282c34 / #abb2bf / #4d78cc` | `one-light` / `one-dark-pro` |
| `oscurange` | — | `#0b0b0f / #e6e6e6 / #f9b98c` | — / `Oscurange` |
| `proof` | `#f5f3ed / #2f312d / #3d755d` | — | `Proof Light` / — |
| `raycast` | `#ffffff / #030303 / #ff6363` | `#101010 / #fefefe / #ff6363` | `Raycast Light` / `Raycast Dark` |
| `rose-pine` | `#faf4ed / #575279 / #d7827e` | `#232136 / #e0def4 / #ea9a97` | `rose-pine-dawn` / `rose-pine-moon` |
| `sentry` | — | `#2d2935 / #e6dff9 / #7055f6` | — / `Sentry Dark` |
| `solarized` | `#fdf6e3 / #657b83 / #b58900` | `#002b36 / #839496 / #d30102` | `solarized-light` / `solarized-dark` |
| `temple` | — | `#02120c / #c7e6da / #e4f222` | — / `Temple Dark` |
| `tokyo-night` | — | `#1a1b26 / #a9b1d6 / #3d59a1` | — / `tokyo-night` |
| `vercel` | `#ffffff / #171717 / #006aff` | `#000000 / #ededed / #006efe` | `Vercel Light` / `Vercel Dark` |
| `vscode-plus` | `#ffffff / #000000 / #007acc` | `#1e1e1e / #d4d4d4 / #007acc` | `light-plus` / `dark-plus` |
| `xcode` | `#ffffff / #000000 / #0e0eff` | `#1f1f24 / #ffffff / #5482ff` | `Xcode Light` / `Xcode Dark` |

此外，`webview.asar` 内置 **64 套** Pierre/Shiki 语法高亮主题（其中 21 套浅色、43 套深色），完整 ID 见 `data/themes-builtin.json → codeThemes.pierreAllThemeIds`。

---

## 6. 运行时动态注入与 JS `setProperty` 变量

- **运行时 `<style data-codex-app-themes>`**：每次主题状态变化会覆写 **113 个**变量（全量清单见 `data/themes-builtin.json → runtimeGeneratedVars`），核心族包括：
  - `--codex-base-{accent,contrast,ink,surface}`
  - `--app-color-background-{surface,surface-under,accent*,button-*,control,editor-opaque,elevated-*,application-menu}`
  - `--app-color-border{,-light,-heavy,-focus,-application-menu-separator}`
  - `--app-color-decoration-{added,deleted}`、`--app-color-editor-{added,deleted}`
  - `--app-color-icon-{accent,primary,secondary,tertiary}`、`--app-color-text-{accent,on-accent,button-*,foreground*}`
  - `--color-background-{composer-primary,composer-action-bar,callout-surface,mode-toggle-*,panel,user-message,text-selection,attribution-highlight,accent-*}`
  - `--color-text-{composer-primary,user-message,on-accent,mode-toggle-*,accent-*}`
- **Electron 主进程动态注入**：`app.asar` 通过 `webContents.insertCSS` 动态写入 `--wallpaper-average-color`（壁纸自适应 tint）。
- **JS `style.setProperty(...)` 主题相关变量（12 个）**：  
  `--codex-titlebar-tint`、`--diffs-caret-highlight-bg`、`--diffs-edit-prediction-bg`、`--inline-mention-base-color`、`--metric-color`、`--page-bg-color`、`--preview-deck-cover-color`、`--thread-footer-background-offset`、`--valdi-focus-ring-color`、`--valdi-focus-ring-offset`、`--valdi-textfield-placeholder-color`、`--valdi-textview-placeholder-color`。  
  （这类变量直接写在元素 inline `style` 上；如要强制覆盖某一个，需用定向选择器 + `!important`。）

---

## 7. 硬编码颜色与覆盖盲区清单

**好消息**：比粗扫（2,285 处 hex）乐观得多！主 CSS 中 `1,463` 处 hex 位于**自定义属性定义**内，真正绕过 Token 写在普通 CSS 属性里的静态颜色声明仅 **341 条（411 处颜色出现，214 个唯一色值）**，具体分布：

| 层 | 出现次数 | 实际情况 |
| --- | ---: | --- |
| `utilities` | 403 | 全部为 Tailwind 任意值类（如 `.bg-\[\#2F7AF8\]`、`.border-\[\#dadce0\]`、`.border-\[rgba\(13\,13\,13\,0\.1\)\]\!`）；其中 **`#0000` 透明占 104 处**，真正非透明硬编码约 **300 处** |
| `unlayered` | 4 | 2 处 `@keyframes` 内 `#2b1a04` + 2 处 `#0000` |
| `base` | 3 | 全是 `#0000` 透明 reset |
| `components` | 1 | `outline: 2px solid #0000` |

高频非透明静态色 Top 项：`#212121`(9)、`#303030`(6)、`#111`(5)、`#fff`(4)、`#0a84ff`(4)、`#0d0d0d`(4)、`#414141`(4)、`#0000003d`(4)、`#e0e0e0`(4)、`#274b72`(4)、`#0b57d0`(3)、`#f7f7f7`(3)、`#f3f3f3`(3)、`#8f8f8f`(3)、`#2c67c5`(3)。  
高频属性：`background-color`(145)、`background-image`(100，含渐变)、`color`(82)、`border-color`(39)、`box-shadow`(17)、`outline`(8)。

### 其余需要留意的“盲区”

1. **`async/*.css` 中的 StyleX / Octane 哈希变量**：全部 733 个 CSS 文件共 `3,555` 个唯一变量，比主 CSS 多 `1,446` 个，但排名第一的 `async/ceeb68955cf3.css`（290 个新增）属于 Meta StyleX `@layer dil-octane.priority*`，全为 `--x108yve5` 哈希名——不要盲目覆写，仅在肉眼看到未跟色组件时按 DOM 定向覆盖。
2. **`dashboard-data-root` 独立作用域**：`async/955905.*.js` 与 `async/342393.*.js` 内嵌了面向 `.dashboard-data-root` 的作用域样式与 `@layer theme`，若涉及仪表盘页面，自定义主题变量应同时覆盖 `:root` 与 `.dashboard-data-root`（或者直接挂在 `:root` 依赖继承，仅在被它重定义处补 `.dashboard-data-root`）。
3. **带 `!` 尾缀的 Tailwind 任意值类**：例如 `.border-\[rgba\(13\,13\,13\,0\.1\)\]\!` 带 `!important`，只有出现视觉违和时定向 `!important` 覆盖。
4. **独立子窗口 / 弹出窗口**：`107843.*.js` / `686323.*.js` 镜像的是 `style[data-codex-app-themes]` 与 `html` 的 `class`/`style`/`data-theme`/`data-appearance-preset`；如果采用注入器模式，记得也对新开的子窗口/detached window 注入自定义样式表（或通过 CDP Target 事件自动挂载）。

---

## 8. CSP 与资源限制

`webview/index.html` 与 `detached-window.html` 的关键 CSP 指令（完整列表见 `data/meta.json`）：

| 指令 | 允许来源 | 对主题开发的含义 |
| --- | --- | --- |
| `style-src` | `'self' 'unsafe-inline'` | ✅ 允许 `<style>` 内联注入与 `insertCSS`；❌ 禁止外链远程 CSS（如 Google Fonts CSS） |
| `font-src` | `'self' data:` | ✅ 允许系统本地字体、内置字体及 Base64 `data:` 内联字体；❌ 禁止远程字体 URL |
| `img-src` | `'self' app: blob: data: https:` | ✅ 背景图/贴纸可用 `data:`、`blob:`、HTTPS 或 `app:` 协议 |
| `script-src` | `'self' 'sha256-...' 'wasm-unsafe-eval' ...` | 若做 JS 插件需走 CDP 或本地改包，不能直接插入未授权内联 `<script>` |

**内嵌字体资产**：`webview.asar` 自带 **120 个字体文件**（25 个 `.woff2` + 95 个 `.woff`），除 `OpenAI Sans` / `OpenAI Serif` / `KaTeX_*` / `Carlito` 外，还包含 `Inter`、`IBM Plex Sans`、`DM Sans`、`DM Mono`、`Space Grotesk`、`Fraunces`、`Playfair Display`、`Lora`、`Merriweather`、`Roboto`、`Work Sans`、`Poppins`、`Nunito`、`Manrope`、`Cormorant Garamond`、`Bebas Neue`、`Oswald`、`Caveat` 等，主题可直接引用或搭配系统已装中文字体（如 `LXGW WenKai Screen`）。

---

## 9. 自定义主题 CSS 编写规范与最小模板

推荐遵循以下 5 条工程规范：
1. **永远不包在 `@layer` 里**（利用 unlayered 天然压过全部 5 层 + `style[data-codex-app-themes]`）。
2. **禁止裸改 `--gray-*`**，一律使用 `light-dark(浅, 深)` 或分别写在 `[data-theme="light"]` / `[data-theme="dark"]` 中。
3. **三层解耦**：在主题文件开头先定义自己的语义色板变量（如 `--my-bg`、`--my-surface`、`--my-ink`、`--my-accent`），再统一映射到 ChatGPT Desktop Token。
4. **字体、圆角、壳层与动效分开分组**，便于一键切换“纯换色”或“重构质感”；任何动画都包裹在 `@media (prefers-reduced-motion: no-preference)` 与 `:root:not([data-reduced-motion="true"])` 内。
5. **不写死 CSS 哈希文件名**，选择器只依赖语义变量、`data-*` 属性与稳定的 ARIA/角色结构，抗版本更新。

```css
/* =========================================================
 * ChatGPT Desktop 自定义主题最小骨架（unlayered）
 * 建议挂载位置：<head> 末尾（位于 style[data-codex-app-themes] 之后）
 * ========================================================= */

/* 1) 定义主题自有调色板（示例：暗色优先，兼顾亮色） */
:root,
:root[data-theme="light"] {
  --ct-canvas: #faf6f1;
  --ct-surface: #fffdf9;
  --ct-elevated: #ffffff;
  --ct-ink: #2b2623;
  --ct-ink-2: #6b615b;
  --ct-ink-3: #968b84;
  --ct-border: rgb(43 38 35 / 0.12);
  --ct-accent: #c86446;
  --ct-on-accent: #ffffff;
  --ct-added: #2a8a52;
  --ct-removed: #c4443b;
  --ct-shadow-rgb: 43 38 35;
}

:root[data-theme="dark"] {
  --ct-canvas: #14121b;
  --ct-surface: #1b1824;
  --ct-elevated: #242030;
  --ct-ink: #ece8f6;
  --ct-ink-2: #aca4c2;
  --ct-ink-3: #7c7394;
  --ct-border: rgb(236 232 246 / 0.11);
  --ct-accent: #b78cff;
  --ct-on-accent: #14121b;
  --ct-added: #6ee09e;
  --ct-removed: #ff7c8f;
  --ct-shadow-rgb: 0 0 0;
}

/* 2) 映射到核心语义 Token（覆盖静态 @layer theme + 运行时变量） */
:root[data-theme] {
  /* 基座输入 */
  --codex-base-accent: var(--ct-accent);
  --codex-base-ink: var(--ct-ink);
  --codex-base-surface: var(--ct-surface);

  /* 主表面与壳层 */
  --color-surface: var(--ct-surface);
  --color-surface-secondary: var(--ct-canvas);
  --color-surface-tertiary: var(--ct-canvas);
  --app-color-background-surface: var(--ct-surface);
  --app-color-background-surface-under: var(--ct-canvas);
  --app-color-background-elevated-primary: var(--ct-elevated);
  --app-color-background-elevated-primary-opaque: var(--ct-elevated);
  --app-color-background-elevated-secondary: color-mix(in oklab, var(--ct-ink) 4%, transparent);
  --app-color-background-elevated-secondary-opaque: color-mix(in oklab, var(--ct-ink) 6%, var(--ct-surface));
  --app-color-background-editor-opaque: color-mix(in oklab, var(--ct-ink) 5%, var(--ct-surface));
  --app-shell-page-window-fill: var(--ct-canvas);
  --app-shell-sidebar-docked-background: var(--ct-canvas);

  /* 文字与图标 */
  --color-text: var(--ct-ink);
  --color-text-secondary: var(--ct-ink-2);
  --color-text-tertiary: var(--ct-ink-3);
  --app-color-text-foreground: var(--ct-ink);
  --app-color-text-foreground-secondary: var(--ct-ink-2);
  --app-color-text-foreground-tertiary: var(--ct-ink-3);
  --app-color-icon-primary: var(--ct-ink);
  --app-color-icon-secondary: var(--ct-ink-2);
  --app-color-icon-tertiary: var(--ct-ink-3);

  /* 边框与强调色 */
  --color-border: var(--ct-border);
  --app-color-border: var(--ct-border);
  --app-color-border-light: color-mix(in oklab, var(--ct-border) 60%, transparent);
  --app-color-border-heavy: color-mix(in oklab, var(--ct-ink) 20%, transparent);
  --app-color-border-focus: var(--ct-accent);
  --color-accent: var(--ct-accent);
  --codex-theme-accent-color: var(--ct-accent);
  --color-background-accent-solid: var(--ct-accent);
  --color-text-on-accent: var(--ct-on-accent);
  --app-color-text-on-accent: var(--ct-on-accent);
  --app-color-text-accent: var(--ct-accent);
  --app-color-icon-accent: var(--ct-accent);

  /* 交互、气泡与语义色 */
  --color-background-user-message: color-mix(in oklab, var(--ct-accent) 12%, transparent);
  --color-background-text-selection: color-mix(in oklab, var(--ct-accent) 28%, transparent);
  --app-color-decoration-added: var(--ct-added);
  --app-color-decoration-deleted: var(--ct-removed);
  --app-color-editor-added: color-mix(in oklab, var(--ct-added) 18%, transparent);
  --app-color-editor-deleted: color-mix(in oklab, var(--ct-removed) 18%, transparent);

  /* 3) 字体（可选） */
  /* --font-ui-family: "LXGW WenKai Screen", "OpenAI Sans", sans-serif; */
  /* --font-code-family: "JetBrains Mono", "DM Mono", monospace; */
  /* --codex-content-font-family: var(--font-ui-family); */

  /* 4) 圆角与阴影质感（可选） */
  --codex-corner-radius-scale: 1;
  --shadow-color: var(--ct-shadow-rgb);
}
```

---

## 10. 升级维护与验收 Checklist

1. **升级对比**：更新 `chatgpt-desktop` 后跑 `python3 scripts/scan_tokens.py --out-dir data-next --diff data/tokens.json`，重点看新增/删除/语义变化的核心 Token 与 `runtimeGeneratedVars`。
2. **双模式验收**：切换 `light` / `dark` 与 `data-contrast="high"`，确认无 `--gray-*` 反转造成的白底白字或黑底黑字。
3. **关键界面验收清单**：
   - 主侧栏（展开/收起）、顶栏标题栏（`--codex-titlebar-tint`）、设置弹窗、菜单浮层（application-menu）
   - 用户消息气泡与选区高亮（注意 `--user-message-background-luminance` 容器查询）
   - 代码块、Diff 视图（`--color-codex-diff-*`、`--color-codex-git-*`）、行内代码
   - 输入框 composer、发送按钮、模式切换器（`mode-toggle-*`）
   - 弹出/分离窗口（确认样式表也已同步注入）
   - 减弱动效模式（`data-reduced-motion="true"`）
4. **硬编码兜底**：仅在验收中发现未随 Token 变色的具体组件时，再对照 [hardcoded-colors.json](file:///home/akagisan/AAAmySpace/Project/Original/Codex_Theme_Project/data/hardcoded-colors.json) 补最小定向规则。
