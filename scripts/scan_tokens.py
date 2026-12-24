#!/usr/bin/env python3
"""Reusable Token & Theme Engine scanner for ChatGPT Desktop (Owl/Electron).

Reads /usr/lib/chatgpt/resources/{webview,app}.asar directly (read-only) and
exports structured design token, hardcoded color, runtime theme-engine, and
built-in preset datasets into data/.

Usage:
  python3 scripts/scan_tokens.py
  python3 scripts/scan_tokens.py --out-dir data
  python3 scripts/scan_tokens.py --diff path/to/previous/tokens.json
"""

from __future__ import annotations

import argparse
import collections
import datetime
import json
import pathlib
import re
import struct
import sys
from typing import Any, Iterator

DEFAULT_WEBVIEW_ASAR = pathlib.Path("/usr/lib/chatgpt/resources/webview.asar")
DEFAULT_APP_ASAR = pathlib.Path("/usr/lib/chatgpt/resources/app.asar")
DEFAULT_ROOT = pathlib.Path("/usr/lib/chatgpt")


class AsarArchive:
    """Minimal read-only ASAR archive reader using only the Python stdlib."""

    def __init__(self, path: pathlib.Path) -> None:
        self.path = path
        self._fp = open(path, "rb")
        header = self._fp.read(16)
        if len(header) < 16:
            raise ValueError(f"Invalid ASAR header: {path}")
        _u0, u1, _u2, u3 = struct.unpack("<IIII", header)
        raw_index = self._fp.read(u3)
        self.index: dict[str, Any] = json.loads(raw_index.decode("utf-8"))
        self.base_offset = 8 + u1

    def close(self) -> None:
        self._fp.close()

    def __enter__(self) -> "AsarArchive":
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()

    def walk(self) -> Iterator[tuple[str, dict[str, Any]]]:
        def _walk(node: dict[str, Any], prefix: str) -> Iterator[tuple[str, dict[str, Any]]]:
            for name, info in node.get("files", {}).items():
                rel = f"{prefix}/{name}" if prefix else name
                if "files" in info:
                    yield from _walk(info, rel)
                else:
                    yield rel, info

        yield from _walk(self.index, "")

    def read_bytes(self, relpath: str) -> bytes:
        node: dict[str, Any] = self.index
        for part in relpath.split("/"):
            node = node["files"][part]
        if node.get("unpacked"):
            unpacked = self.path.parent / (self.path.name + ".unpacked") / relpath
            return unpacked.read_bytes()
        self._fp.seek(self.base_offset + int(node["offset"]))
        return self._fp.read(int(node["size"]))

    def read_text(self, relpath: str) -> str:
        return self.read_bytes(relpath).decode("utf-8", errors="replace")


# ---------------------------------------------------------------------------
# Minimal, comment/string-aware CSS block & declaration parser
# ---------------------------------------------------------------------------

def strip_css_comments(css: str) -> str:
    out: list[str] = []
    i = 0
    n = len(css)
    in_str: str | None = None
    while i < n:
        ch = css[i]
        if in_str:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(css[i + 1])
                i += 2
                continue
            if ch == in_str:
                in_str = None
            i += 1
            continue
        if ch == "\\" and i + 1 < n:
            out.append(ch)
            out.append(css[i + 1])
            i += 2
            continue
        if ch in ("'", '"'):
            in_str = ch
            out.append(ch)
            i += 1
            continue
        if ch == "/" and i + 1 < n and css[i + 1] == "*":
            end = css.find("*/", i + 2)
            i = n if end == -1 else end + 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def split_declarations(block_text: str) -> list[tuple[str, str]]:
    """Split CSS declaration list respecting quotes and parentheses."""
    decls: list[tuple[str, str]] = []
    buf: list[str] = []
    depth = 0
    in_str: str | None = None
    i = 0
    n = len(block_text)
    while i < n:
        ch = block_text[i]
        if in_str:
            buf.append(ch)
            if ch == "\\" and i + 1 < n:
                buf.append(block_text[i + 1])
                i += 2
                continue
            if ch == in_str:
                in_str = None
        else:
            if ch == "\\" and i + 1 < n:
                buf.append(ch)
                buf.append(block_text[i + 1])
                i += 2
                continue
            if ch in ("'", '"'):
                in_str = ch
                buf.append(ch)
            elif ch == "(":
                depth += 1
                buf.append(ch)
            elif ch == ")":
                depth = max(0, depth - 1)
                buf.append(ch)
            elif ch == ";" and depth == 0:
                seg = "".join(buf).strip()
                buf.clear()
                if ":" in seg:
                    prop, val = seg.split(":", 1)
                    decls.append((prop.strip(), val.strip()))
            else:
                buf.append(ch)
        i += 1
    seg = "".join(buf).strip()
    if ":" in seg:
        prop, val = seg.split(":", 1)
        decls.append((prop.strip(), val.strip()))
    return decls


def iter_css_rules(css: str) -> Iterator[tuple[list[str], str, list[tuple[str, str]], int]]:
    """Yield (at_rule_stack, selector, declarations, byte_offset) for leaf rules.

    Properly handles CSS nesting, @layer, @media, @supports, @container, and
    declaration-only top-level blocks (e.g., @font-face, @property).
    """
    n = len(css)
    i = 0
    # Each stack frame: [is_at_rule, header, pending_decl_buf_list, start_offset]
    stack: list[list[Any]] = []
    buf: list[str] = []
    buf_start = 0
    in_str: str | None = None
    paren_depth = 0

    def _current_at_stack() -> list[str]:
        return [f[1] for f in stack if f[0]]

    def _current_selector() -> str:
        sels = [f[1] for f in stack if not f[0]]
        if not sels:
            return ""
        return " ".join(sels)

    while i < n:
        ch = css[i]
        if in_str:
            buf.append(ch)
            if ch == "\\" and i + 1 < n:
                buf.append(css[i + 1])
                i += 2
                continue
            if ch == in_str:
                in_str = None
            i += 1
            continue

        if ch == "\\" and i + 1 < n:
            if not buf:
                buf_start = i
            buf.append(ch)
            buf.append(css[i + 1])
            i += 2
            continue

        if ch in ("'", '"'):
            if not buf:
                buf_start = i
            in_str = ch
            buf.append(ch)
            i += 1
            continue

        if ch == "/" and i + 1 < n and css[i + 1] == "*":
            end = css.find("*/", i + 2)
            i = n if end == -1 else end + 2
            continue

        if ch == "(":
            paren_depth += 1
            buf.append(ch)
            i += 1
            continue

        if ch == ")":
            paren_depth = max(0, paren_depth - 1)
            buf.append(ch)
            i += 1
            continue

        if ch == ";" and paren_depth == 0:
            seg = "".join(buf).strip()
            buf.clear()
            buf_start = i + 1
            if seg and stack and not seg.startswith("@"):
                stack[-1][2].append(seg)
            i += 1
            continue

        if ch == "{" and paren_depth == 0:
            header = "".join(buf).strip()
            buf.clear()
            is_at = header.startswith("@")
            stack.append([is_at, header, [], buf_start])
            buf_start = i + 1
            i += 1
            continue

        if ch == "}" and paren_depth == 0:
            trailing = "".join(buf).strip()
            buf.clear()
            if stack:
                is_at, header, pending_decls, start_off = stack.pop()
                if trailing:
                    pending_decls.append(trailing)
                if pending_decls:
                    decls: list[tuple[str, str]] = []
                    for d in pending_decls:
                        if ":" in d:
                            p, v = d.split(":", 1)
                            decls.append((p.strip(), v.strip()))
                    if decls:
                        at_stack = [f[1] for f in stack if f[0]]
                        if is_at:
                            at_stack.append(header)
                            sel = ""
                        else:
                            parent_sels = [f[1] for f in stack if not f[0]]
                            sel = " & ".join(parent_sels + [header]) if parent_sels else header
                        yield at_stack, sel, decls, start_off
            buf_start = i + 1
            i += 1
            continue

        if not buf and ch.isspace():
            buf_start = i + 1
            i += 1
            continue
        buf.append(ch)
        i += 1


def extract_top_level_layers(css: str) -> list[dict[str, Any]]:
    layers: list[dict[str, Any]] = []
    n = len(css)
    i = 0
    depth = 0
    in_str: str | None = None
    start = 0
    current: dict[str, Any] | None = None
    while i < n:
        ch = css[i]
        if in_str:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == in_str:
                in_str = None
        else:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch in ("'", '"'):
                in_str = ch
            elif ch == "/" and i + 1 < n and css[i + 1] == "*":
                end = css.find("*/", i + 2)
                i = n if end == -1 else end + 2
                continue
            elif ch == "{":
                if depth == 0:
                    hdr = css[start:i].strip()
                    if hdr.startswith("@layer"):
                        current = {"header": hdr, "start": start}
                depth += 1
            elif ch == "}":
                if depth > 0:
                    depth -= 1
                    if depth == 0:
                        if current is not None:
                            current["end"] = i + 1
                            current["bytes"] = current["end"] - current["start"]
                            layers.append(current)
                            current = None
                        start = i + 1
            elif ch == ";" and depth == 0:
                hdr = css[start:i].strip()
                if hdr.startswith("@layer"):
                    layers.append({"header": hdr, "start": start, "end": i + 1, "bytes": i + 1 - start, "declaration_only": True})
                start = i + 1
        i += 1
    if current is not None:
        current["end"] = n
        current["bytes"] = n - current["start"]
        current["unclosed_or_eof"] = True
        layers.append(current)
    return layers


# ---------------------------------------------------------------------------
# Token & color classification helpers
# ---------------------------------------------------------------------------

HEX_COLOR_RE = re.compile(r"#[0-9a-fA-F]{3,8}\b")
FUNC_COLOR_RE = re.compile(
    r"\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color)\([^()]*(?:\([^()]*\)[^()]*)*\)",
    re.IGNORECASE,
)
VAR_REF_RE = re.compile(r"var\(\s*(--[a-zA-Z0-9_-]+)")

COLOR_PROPS_HINT = (
    "color", "background", "border", "outline", "fill", "stroke",
    "box-shadow", "text-shadow", "caret-color", "accent-color",
    "text-decoration-color", "column-rule", "stop-color", "flood-color",
)


def extract_layer_from_stack(at_stack: list[str]) -> str:
    for hdr in at_stack:
        if hdr.startswith("@layer "):
            return hdr[7:].strip()
    return "unlayered"


def classify_scope(selector: str, at_stack: list[str]) -> str:
    sel = selector.replace(" ", "")
    at_joined = " ".join(at_stack)
    if "@property" in at_joined:
        return "property_def"
    if "@keyframes" in at_joined:
        return "keyframes"
    if "data-appearance-preset" in sel:
        return "preset"
    if "data-contrast=high" in sel or 'data-contrast="high"' in sel:
        return "high_contrast"
    if "prefers-color-scheme:dark" in at_joined.replace(" ", ""):
        return "media_dark"
    if "prefers-color-scheme:light" in at_joined.replace(" ", ""):
        return "media_light"
    if "data-theme=dark" in sel or 'data-theme="dark"' in sel or re.search(r"(?:^|[,:>~\s])\.dark(?=$|[,:>~\s\[.])", selector):
        return "dark"
    if "data-theme=light" in sel or 'data-theme="light"' in sel or re.search(r"(?:^|[,:>~\s])\.light(?=$|[,:>~\s\[.])", selector):
        return "light"
    if any(r in sel for r in (":root", ":host")) and all(
        tok not in sel for tok in (".", "#")
    ):
        return "root"
    return "component"


def categorize_token(name: str) -> str:
    n = name.lstrip("-")
    if n.startswith("codex-base-"):
        return "runtime-base"
    if n.startswith(("codex-theme-", "app-color-")):
        return "app-chrome-semantic"
    if n.startswith("app-shell-"):
        return "app-shell-layout"
    if n.startswith("app-menu-"):
        return "app-menu"
    if n.startswith(("color-background-", "bg-")):
        return "color-background"
    if n.startswith(("color-text-", "text-")):
        return "color-text" if n.startswith("color-text-") else "typography-scale"
    if n.startswith(("color-border-", "border-")):
        return "color-border" if n.startswith("color-border-") else "border-misc"
    if n.startswith(("color-ring-", "ring-")):
        return "color-ring"
    if n.startswith("color-token-"):
        return "code-editor-token"
    if n.startswith(("color-codex-", "codex-")):
        return "codex-semantic"
    if n.startswith(("color-chat-", "color-avatar-", "color-chart-", "color-usage-", "color-file-", "color-content-")):
        return "domain-semantic"
    if n.startswith(("color-blue-", "color-green-", "color-orange-", "color-purple-", "color-red-", "color-yellow-", "color-gray-",
                     "blue-", "green-", "orange-", "purple-", "red-", "yellow-", "gray-", "brand-", "chatgpt-blue-", "pink-", "alpha-")):
        return "palette-primitive"
    if n.startswith(("color-", "accent-", "link-")):
        return "color-other"
    if n.startswith(("font-", "leading-", "tracking-")):
        return "typography"
    if n.startswith(("radius-", "rounded-")) or n.endswith("-radius"):
        return "radius"
    if n.startswith(("shadow-", "inset-shadow-", "drop-shadow-")):
        return "shadow"
    if n.startswith(("spacing", "size-", "control-size-", "height-", "width-", "sidebar-", "thread-", "header-", "panel-")) or "inset" in n or "padding" in n or "gap" in n:
        return "layout-spacing"
    if n.startswith(("duration-", "ease-", "animation-", "transition-")):
        return "motion"
    if n.startswith("z-"):
        return "z-index"
    if n.startswith("tw-"):
        return "tailwind-internal"
    if n.startswith(("katex-", "cm-", "pierre-", "diffs-", "shiki-")):
        return "vendor-library"
    if n.startswith(("radix-", "cmdk-", "vaul-", "sonner-", "toast-")):
        return "ui-primitive"
    return "component-other"


def is_color_property(prop: str) -> bool:
    p = prop.lower()
    return any(hint in p for hint in COLOR_PROPS_HINT)


def find_static_colors(val: str) -> list[str]:
    found: list[str] = []
    # Skip values that are purely var(...) references without literals
    cleaned = re.sub(r"var\([^()]*\)", "", val)
    for m in HEX_COLOR_RE.finditer(cleaned):
        found.append(m.group(0).lower())
    for m in FUNC_COLOR_RE.finditer(val):
        raw = m.group(0)
        # Skip function calls that rely on CSS custom properties
        if "var(" not in raw and "currentcolor" not in raw.lower():
            found.append(raw)
    return found


def decode_js_single_quoted_string(s: str) -> str:
    """Decode JS single-quoted string literal escapes."""
    out: list[str] = []
    i = 0
    n = len(s)
    simple = {"n": "\n", "r": "\r", "t": "\t", "b": "\b", "f": "\f", "v": "\v", "\\": "\\", "'": "'", '"': '"'}
    while i < n:
        ch = s[i]
        if ch == "\\" and i + 1 < n:
            nxt = s[i + 1]
            if nxt in simple:
                out.append(simple[nxt])
                i += 2
            elif nxt == "x" and i + 3 < n:
                out.append(chr(int(s[i + 2 : i + 4], 16)))
                i += 4
            elif nxt == "u" and i + 5 < n:
                out.append(chr(int(s[i + 2 : i + 6], 16)))
                i += 6
            else:
                out.append(nxt)
                i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def extract_balanced_single_quoted(text: str, start_quote_idx: int) -> str:
    """Extract JS single-quoted literal starting at index of opening quote."""
    i = start_quote_idx + 1
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "'":
            return text[start_quote_idx + 1 : i]
        i += 1
    raise ValueError("Unterminated single-quoted JS string")


def parse_js_object_literal_simple(obj_text: str) -> dict[str, Any]:
    """Parse a flat/nested minified JS object literal with known primitive shapes."""
    s = obj_text
    # Quote bare keys, convert !0/!1 to true/false
    s = re.sub(r"([\{,])\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*:", r'\1"\2":', s)
    s = re.sub(r"(?<=[:\[,])!0(?=[,\]\}])", "true", s)
    s = re.sub(r"(?<=[:\[,])!1(?=[,\]\}])", "false", s)
    return json.loads(s)


def extract_braced_block(text: str, open_brace_idx: int) -> str:
    depth = 0
    in_str: str | None = None
    i = open_brace_idx
    n = len(text)
    while i < n:
        ch = text[i]
        if in_str:
            if ch == "\\":
                i += 2
                continue
            if ch == in_str:
                in_str = None
        else:
            if ch in ("'", '"'):
                in_str = ch
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return text[open_brace_idx : i + 1]
        i += 1
    raise ValueError("Unbalanced brace block")


# ---------------------------------------------------------------------------
# Scanning phases
# ---------------------------------------------------------------------------

def parse_csp(html: str) -> dict[str, list[str]]:
    m = re.search(r'http-equiv="Content-Security-Policy"\s+content="([^"]+)"', html)
    if not m:
        return {}
    directives: dict[str, list[str]] = {}
    for part in m.group(1).split(";"):
        part = part.strip()
        if not part:
            continue
        tokens = part.split()
        directives[tokens[0]] = tokens[1:]
    return directives


def scan_meta(webview: AsarArchive, root_dir: pathlib.Path, main_css_path: str, main_css: str) -> dict[str, Any]:
    meta: dict[str, Any] = {
        "generatedAt": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "webviewAsar": str(webview.path),
        "chromiumVersion": None,
        "appVersion": None,
        "buildFlavor": None,
        "brand": None,
        "mainCssPath": main_css_path,
        "mainCssBytes": len(main_css.encode("utf-8")),
    }
    ver_file = root_dir / "version"
    if ver_file.is_file():
        meta["chromiumVersion"] = ver_file.read_text(encoding="utf-8", errors="ignore").strip()
    pkg_meta = root_dir / "resources" / "linux-package-metadata.json"
    if pkg_meta.is_file():
        pm = json.loads(pkg_meta.read_text(encoding="utf-8"))
        meta["appVersion"] = pm.get("version")
        meta["buildFlavor"] = pm.get("codexBuildFlavor")
        meta["brand"] = pm.get("codexAppBrand")

    html_entries: dict[str, Any] = {}
    for hp in ("webview/index.html", "webview/detached-window.html", "webview/graphics-prewarmer.html"):
        try:
            html = webview.read_text(hp)
        except KeyError:
            continue
        layers_decl = re.findall(r"@layer\s+([^;{}]+);", html)
        startup_vars = sorted(set(re.findall(r"(--startup-[a-zA-Z0-9_-]+)\s*:", html)))
        scripts = re.findall(r'<script[^>]+src="([^"]+)"', html)
        links = re.findall(r'<link[^>]+href="([^"]+)"', html)
        html_entries[hp] = {
            "bytes": len(html.encode("utf-8")),
            "csp": parse_csp(html),
            "layerOrderDeclarations": [l.strip() for l in layers_decl],
            "startupVars": startup_vars,
            "scriptCount": len(scripts),
            "links": links,
        }
    meta["htmlEntries"] = html_entries

    meta["mainCssLayers"] = extract_top_level_layers(main_css)

    font_files = [
        {"path": p, "bytes": int(info.get("size", 0))}
        for p, info in sorted(webview.walk())
        if p.endswith((".woff2", ".woff", ".ttf", ".otf"))
    ]
    font_families = sorted(set(re.findall(r"@font-face\{[^}]*font-family:([^;\}]+)", main_css)))
    meta["fonts"] = {
        "fileCount": len(font_files),
        "fontFaceFamilies": font_families,
        "files": font_files,
    }
    meta["colorFunctionStatsInMainCss"] = {
        "hex": len(HEX_COLOR_RE.findall(main_css)),
        "rgb_rgba": len(re.findall(r"\brgba?\(", main_css, re.I)),
        "hsl_hsla": len(re.findall(r"\bhsla?\(", main_css, re.I)),
        "oklch": len(re.findall(r"\boklch\(", main_css, re.I)),
        "oklab": len(re.findall(r"\boklab\(", main_css, re.I)),
        "color_mix": len(re.findall(r"\bcolor-mix\(", main_css, re.I)),
        "light_dark": len(re.findall(r"\blight-dark\(", main_css, re.I)),
    }
    return meta


def scan_main_css(main_css_path: str, main_css: str) -> tuple[dict[str, Any], dict[str, Any]]:
    var_refs = collections.Counter(VAR_REF_RE.findall(main_css))
    tokens: dict[str, dict[str, Any]] = {}
    hardcoded_entries: list[dict[str, Any]] = []
    hc_by_color = collections.Counter()
    hc_by_prop = collections.Counter()
    hc_by_layer = collections.Counter()
    hc_by_scope = collections.Counter()

    data_attrs = sorted(set(re.findall(r"\[data-[a-zA-Z0-9_-]+(?:=[^\]\s]+)?\]", main_css)))
    appearance_presets = sorted(
        set(re.findall(r"data-appearance-preset=([a-z0-9-]+)", main_css))
    )

    for at_stack, selector, decls, offset in iter_css_rules(main_css):
        layer = extract_layer_from_stack(at_stack)
        scope = classify_scope(selector, at_stack)
        for prop, val in decls:
            if prop.startswith("--"):
                entry = tokens.setdefault(
                    prop,
                    {
                        "name": prop,
                        "category": categorize_token(prop),
                        "refCount": var_refs.get(prop, 0),
                        "definitionCount": 0,
                        "layers": [],
                        "scopes": {},
                    },
                )
                entry["definitionCount"] += 1
                if layer not in entry["layers"]:
                    entry["layers"].append(layer)
                bucket = entry["scopes"].setdefault(scope, [])
                if len(bucket) < 6:
                    rec: dict[str, Any] = {"value": val, "layer": layer, "selector": selector[:200]}
                    if at_stack and not (len(at_stack) == 1 and at_stack[0].startswith("@layer")):
                        rec["at"] = [a[:120] for a in at_stack]
                    if rec not in bucket:
                        bucket.append(rec)
            elif is_color_property(prop):
                colors = find_static_colors(val)
                if colors:
                    hc_by_prop[prop] += len(colors)
                    hc_by_layer[layer] += len(colors)
                    hc_by_scope[scope] += len(colors)
                    for c in colors:
                        hc_by_color[c] += 1
                    hardcoded_entries.append(
                        {
                            "layer": layer,
                            "scope": scope,
                            "selector": selector[:220],
                            "property": prop,
                            "value": val[:240],
                            "colors": colors,
                            "offset": offset,
                        }
                    )

    cat_counts = collections.Counter(t["category"] for t in tokens.values())
    layer_token_counts = collections.Counter()
    for t in tokens.values():
        for ly in t["layers"]:
            layer_token_counts[ly] += 1

    # Highlight hub tokens: referenced >= 5 times
    hub_tokens = [
        {"name": t["name"], "category": t["category"], "refCount": t["refCount"], "layers": t["layers"]}
        for t in sorted(tokens.values(), key=lambda x: (-x["refCount"], x["name"]))
        if t["refCount"] >= 5
    ]

    # Tokens with both light/root and dark values
    dual_theme_count = sum(
        1
        for t in tokens.values()
        if "dark" in t["scopes"] and ("light" in t["scopes"] or "root" in t["scopes"])
    )

    tokens_report = {
        "mainCssPath": main_css_path,
        "summary": {
            "totalUniqueTokens": len(tokens),
            "totalVarReferences": sum(var_refs.values()),
            "unreferencedDefinedTokens": sum(1 for t in tokens.values() if t["refCount"] == 0),
            "referencedButUndefinedInMainCss": sorted(set(var_refs.keys()) - set(tokens.keys())),
            "dualThemeTokens": dual_theme_count,
            "byCategory": dict(cat_counts.most_common()),
            "byLayer": dict(layer_token_counts.most_common()),
            "appearancePresetsInCss": appearance_presets,
            "stateDataAttributesCount": len(data_attrs),
        },
        "stateDataAttributes": data_attrs,
        "hubTokens": hub_tokens[:120],
        "tokens": dict(sorted(tokens.items())),
    }

    hardcoded_report = {
        "mainCssPath": main_css_path,
        "summary": {
            "totalRuleDeclarations": len(hardcoded_entries),
            "totalStaticColorOccurrences": sum(hc_by_color.values()),
            "uniqueStaticColors": len(hc_by_color),
            "byLayer": dict(hc_by_layer.most_common()),
            "byScope": dict(hc_by_scope.most_common()),
            "topProperties": dict(hc_by_prop.most_common(30)),
            "topColors": dict(hc_by_color.most_common(40)),
        },
        "sampleEntriesByLayer": _sample_by_layer(hardcoded_entries),
        "entries": hardcoded_entries,
    }
    return tokens_report, hardcoded_report


def _sample_by_layer(entries: list[dict[str, Any]], limit: int = 12) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for e in entries:
        ly = e["layer"]
        if len(out[ly]) < limit:
            out[ly].append(e)
    return dict(out)


def scan_all_css_files(
    webview: AsarArchive, main_css_path: str, main_tokens: set[str]
) -> tuple[dict[str, Any], dict[str, list[str]]]:
    files_info: list[dict[str, Any]] = []
    extra_token_sources: dict[str, list[str]] = collections.defaultdict(list)
    all_vars_union: set[str] = set()

    css_files = sorted((p, int(info.get("size", 0))) for p, info in webview.walk() if p.endswith(".css"))
    var_def_re = re.compile(r"(--[a-zA-Z0-9_-]+)\s*:")
    style_query_re = re.compile(r"@container\s+style\([^)]*\)")

    for path, size in css_files:
        text = webview.read_text(path)
        vs = set(var_def_re.findall(style_query_re.sub("", text)))
        all_vars_union |= vs
        extra = sorted(vs - main_tokens)
        is_subset_of_main = path != main_css_path and len(vs) > 500 and len(extra) == 0
        for v in extra:
            if len(extra_token_sources[v]) < 5:
                extra_token_sources[v].append(path)
        files_info.append(
            {
                "path": path,
                "bytes": size,
                "uniqueVars": len(vs),
                "extraVarsNotInMain": len(extra),
                "isSubsetOfMain": is_subset_of_main,
                "hasAppearancePreset": "data-appearance-preset" in text,
            }
        )

    summary = {
        "totalCssFiles": len(css_files),
        "filesDefiningVars": sum(1 for f in files_info if f["uniqueVars"] > 0),
        "totalUniqueVarsAcrossAllCss": len(all_vars_union),
        "mainCssVars": len(main_tokens),
        "asyncOnlyUniqueVars": len(all_vars_union - main_tokens),
        "subsetCopiesOfMain": [f["path"] for f in files_info if f["isSubsetOfMain"]],
        "topFilesByExtraVars": sorted(
            [f for f in files_info if f["extraVarsNotInMain"] > 0],
            key=lambda x: (-x["extraVarsNotInMain"], -x["bytes"]),
        )[:40],
        "topFilesBySize": sorted(files_info, key=lambda x: -x["bytes"])[:25],
    }
    return summary, dict(sorted(extra_token_sources.items()))


def scan_js_theme_engine(webview: AsarArchive, app: AsarArchive) -> dict[str, Any]:
    result: dict[str, Any] = {
        "sourceModules": {},
        "defaults": {},
        "presets": {},
        "codeThemes": {},
        "runtimeGeneratedVars": [],
        "runtimeStyleTagEmitter": None,
        "chromeThemeSchema": None,
        "jsSetPropertyVars": {"themeLike": [], "layoutOrState": []},
        "notes": [],
    }

    js_files = [(p, int(info.get("size", 0))) for p, info in webview.walk() if p.endswith(".js")]
    sp_map: dict[str, set[str]] = collections.defaultdict(set)
    sp_re = re.compile(r'setProperty\(\s*["\'`](--[a-zA-Z0-9_-]+)["\'`]')

    for p, sz in js_files:
        if sz > 12_000_000:
            continue
        js = webview.read_text(p)

        for m in sp_re.findall(js):
            sp_map[m].add(p)

        # Runtime theme engine bundle (contains jCYz, m8yg, c52y, t7G8, ncZO)
        if "style[data-codex-app-themes]" in js and "codex-base-surface" in js:
            result["sourceModules"]["themeEngine"] = p
            # Defaults: jCYz (electron) & m8yg (browser)
            mj = re.search(r"jCYz:\(function\([^)]*\)\{i\.d\(t,\{\},\{W:(\{dark:\{.*?\},light:\{.*?\}\})\}\)", js)
            if mj:
                try:
                    result["defaults"]["electron"] = parse_js_object_literal_simple(mj.group(1))
                except Exception as exc:
                    result["notes"].append(f"jCYz parse failed: {exc}")
            mm = re.search(r"m8yg:\(function\([^)]*\)\{.*?let c=(\{light:\{.*?\},dark:\{.*?\}\});", js)
            if mm:
                try:
                    raw = mm.group(1)
                    if "electron" in result["defaults"]:
                        for mode in ("light", "dark"):
                            sem = json.dumps(result["defaults"]["electron"][mode]["semanticColors"])
                            raw = raw.replace(f"o.W.{mode}.semanticColors", sem)
                    else:
                        raw = raw.replace("o.W.light.semanticColors", '"<electron.light.semanticColors>"').replace("o.W.dark.semanticColors", '"<electron.dark.semanticColors>"')
                    result["defaults"]["browser"] = parse_js_object_literal_simple(raw)
                except Exception as exc:
                    result["notes"].append(f"m8yg parse failed: {exc}")

            # Built-in presets JSON in c52y
            mc = re.search(r"c52y:\(function\(", js)
            if mc:
                jp_pos = js.find("JSON.parse('", mc.start())
                if jp_pos != -1 and jp_pos - mc.start() < 2000:
                    try:
                        raw_str = extract_balanced_single_quoted(js, jp_pos + len("JSON.parse("))
                        decoded = decode_js_single_quoted_string(raw_str)
                        result["presets"] = json.loads(decoded)
                    except Exception as exc:
                        result["notes"].append(f"c52y presets parse failed: {exc}")

            # Variables generated by runtime VsYN + ncZO
            m_vars = re.search(r"return\{variables:\(A=Y,j=_,K=.*?,(\{\"--color-background-composer-primary\".*?\})\),surfaceUnder:", js)
            vsyn_vars: list[str] = []
            if m_vars:
                vsyn_vars = sorted(set(re.findall(r'"(--[a-zA-Z0-9_-]+)"', m_vars.group(1))))
            m_nczo = re.search(r"ncZO:\(function\(", js)
            nczo_vars: list[str] = []
            if m_nczo:
                chunk = js[m_nczo.start() : m_nczo.start() + 20000]
                nczo_vars = sorted(set(re.findall(r'"(--[a-zA-Z0-9_-]+)"', chunk)))
            result["runtimeGeneratedVars"] = sorted(set(vsyn_vars) | set(nczo_vars))
            result["runtimeStyleTagEmitter"] = {
                "selector": "style[data-codex-app-themes]",
                "layer": "@layer theme",
                "lightSelector": ':root:not([data-theme]), [data-theme=""], [data-theme="light"]',
                "darkSelector": '[data-theme="dark"]',
                "highContrastSelector": ':root[data-contrast="high"], :root[data-contrast="high"] [data-theme]',
            }

        # Appearance preset enum
        if "SMzt(e,t,n){let r={" in js and "CATPPUCCIN" in js:
            result["sourceModules"]["presetEnum"] = p
            me = re.search(r"SMzt\(e,t,n\)\{let r=(\{[^}]+\})", js)
            if me:
                try:
                    result["codeThemes"]["presetIds"] = parse_js_object_literal_simple(me.group(1))
                except Exception as exc:
                    result["notes"].append(f"presetEnum parse failed: {exc}")

        # Code theme map (preset -> dark/light syntax theme id)
        if 'l("catppuccin-mocha"' in js and 'l("ayu-dark"' in js:
            result["sourceModules"]["codeThemeMap"] = p
            pairs = re.findall(r'\[r\.R\.([A-Z0-9_]+)\]:\{([^}]+)\}', js)
            mapping: dict[str, dict[str, str]] = {}
            for key, body in pairs:
                dark_m = re.search(r'dark:l\("([^"]+)"', body)
                light_m = re.search(r'light:l\("([^"]+)"', body)
                entry: dict[str, str] = {}
                if dark_m:
                    entry["dark"] = dark_m.group(1)
                if light_m:
                    entry["light"] = light_m.group(1)
                mapping[key] = entry
            result["codeThemes"]["presetToSyntaxTheme"] = mapping

        # Shiki / Pierre full syntax theme list
        if '"catppuccin-frappe"' in js and '"github-light-high-contrast"' in js and 'collection:"pierre"' in js:
            result["sourceModules"]["pierreSyntaxThemes"] = p
            m_light = re.search(r'c=\[("ayu-light"[^\]]+)\]', js)
            if m_light:
                result["codeThemes"]["pierreLightThemes"] = json.loads("[" + m_light.group(1) + "]")
            # All lazy-loaded theme names
            all_t = re.findall(r'"([a-z0-9-]+)":\(\)=>[a-zA-Z0-9_]+\.e\(', js)
            if all_t:
                result["codeThemes"]["pierreAllThemeIds"] = sorted(set(all_t))

    # Classify dynamic JS setProperty variables
    for var, sources in sorted(sp_map.items()):
        rec = {"name": var, "sourceCount": len(sources), "sampleSources": sorted(sources)[:3]}
        if any(k in var for k in ("color", "tint", "background", "bg", "accent", "border", "ring", "shadow", "theme", "wallpaper")):
            result["jsSetPropertyVars"]["themeLike"].append(rec)
        else:
            result["jsSetPropertyVars"]["layoutOrState"].append(rec)

    # Check app.asar for chromeTheme schema & webview loader
    for p, info in app.walk():
        if p == ".vite/build/early-bootstrap.js":
            txt = app.read_text(p)
            m_schema = re.search(r"appearanceDarkChromeTheme.{0,120}", txt)
            m_loader = re.search(r'function \w+\(\w+\)\{let \w+=\(0,\w+\.join\)\(\w+,"\.\.","\.\."\).{0,260}webview\.asar.{0,180}\}', txt)
            result["chromeThemeSchema"] = {
                "configKeys": [
                    "appearanceTheme",
                    "appearanceLightChromeTheme",
                    "appearanceDarkChromeTheme",
                    "appearanceLightCodeThemeId",
                    "appearanceDarkCodeThemeId",
                    "accessibilityHighContrast",
                ],
                "fields": {
                    "accent": "hex #RRGGBB",
                    "accentSource": '"chatgpt" | "custom" (optional)',
                    "contrast": "integer 0..100",
                    "ink": "hex #RRGGBB",
                    "surface": "hex #RRGGBB",
                    "opaqueWindows": "boolean",
                    "fonts": "{ ui?, uiFace?, code?, codeFace?, content?, contentFace? }",
                    "semanticColors": "{ diffAdded, diffRemoved, skill } (hex #RRGGBB)",
                },
                "earlyBootstrapMatchFound": bool(m_schema),
                "webviewAsarLoaderSnippet": m_loader.group(0) if m_loader else None,
            }
            break

    return result


def detect_main_css(webview: AsarArchive) -> str:
    # Prefer graphics-prewarmer.html link if present, else largest non-async CSS.
    try:
        gp = webview.read_text("webview/graphics-prewarmer.html")
        m = re.search(r'href="/?(assets/[^"]+\.css)"', gp)
        if m:
            candidate = "webview/" + m.group(1)
            return candidate
    except KeyError:
        pass
    candidates = [
        (int(info.get("size", 0)), p)
        for p, info in webview.walk()
        if p.endswith(".css") and "/async/" not in p
    ]
    if not candidates:
        raise RuntimeError("Could not find main CSS inside webview.asar")
    return max(candidates)[1]


def diff_tokens(old_path: pathlib.Path, new_report: dict[str, Any]) -> None:
    old = json.loads(old_path.read_text(encoding="utf-8"))
    old_t = set(old.get("tokens", {}).keys())
    new_t = set(new_report.get("tokens", {}).keys())
    added = sorted(new_t - old_t)
    removed = sorted(old_t - new_t)
    changed = []
    for k in sorted(old_t & new_t):
        if old["tokens"][k].get("scopes") != new_report["tokens"][k].get("scopes"):
            changed.append(k)
    print(f"=== Token diff vs {old_path} ===")
    print(f"  Old: {len(old_t)}  New: {len(new_t)}")
    print(f"  Added ({len(added)}): {added[:30]}")
    print(f"  Removed ({len(removed)}): {removed[:30]}")
    print(f"  Scope/value changed ({len(changed)}): {changed[:30]}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Scan ChatGPT Desktop design tokens & theme engine.")
    ap.add_argument("--webview-asar", type=pathlib.Path, default=DEFAULT_WEBVIEW_ASAR)
    ap.add_argument("--app-asar", type=pathlib.Path, default=DEFAULT_APP_ASAR)
    ap.add_argument("--chatgpt-root", type=pathlib.Path, default=DEFAULT_ROOT)
    ap.add_argument("--out-dir", type=pathlib.Path, default=pathlib.Path("data"))
    ap.add_argument("--diff", type=pathlib.Path, default=None, help="Compare against a previous tokens.json")
    args = ap.parse_args()

    out_dir: pathlib.Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    with AsarArchive(args.webview_asar) as webview, AsarArchive(args.app_asar) as app:
        main_css_path = detect_main_css(webview)
        main_css = webview.read_text(main_css_path)
        print(f"[1/4] Detected main CSS: {main_css_path} ({len(main_css):,} chars)")

        meta = scan_meta(webview, args.chatgpt_root, main_css_path, main_css)
        print(f"[2/4] Scanned metadata: app={meta['appVersion']}, chromium={meta['chromiumVersion']}, layers={len(meta['mainCssLayers'])}")

        tokens_report, hardcoded_report = scan_main_css(main_css_path, main_css)
        print(
            f"[3/4] Main CSS: {tokens_report['summary']['totalUniqueTokens']} tokens, "
            f"{hardcoded_report['summary']['totalStaticColorOccurrences']} static color occurrences"
        )

        css_summary, extra_tokens = scan_all_css_files(
            webview, main_css_path, set(tokens_report["tokens"].keys())
        )
        tokens_report["asyncOnlyTokens"] = extra_tokens
        tokens_report["summary"]["asyncOnlyUniqueTokens"] = len(extra_tokens)
        tokens_report["summary"]["totalUniqueTokensAllCss"] = css_summary["totalUniqueVarsAcrossAllCss"]

        themes_builtin = scan_js_theme_engine(webview, app)
        print(
            f"[4/4] Theme engine: {len(themes_builtin['presets'])} presets, "
            f"{len(themes_builtin['runtimeGeneratedVars'])} runtime vars, "
            f"notes={len(themes_builtin['notes'])}"
        )
        for note in themes_builtin["notes"]:
            print(f"  WARN: {note}", file=sys.stderr)

    (out_dir / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out_dir / "tokens.json").write_text(json.dumps(tokens_report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out_dir / "hardcoded-colors.json").write_text(json.dumps(hardcoded_report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out_dir / "themes-builtin.json").write_text(json.dumps(themes_builtin, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out_dir / "files-summary.json").write_text(json.dumps(css_summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"Wrote datasets to {out_dir.resolve()}")
    if args.diff is not None:
        diff_tokens(args.diff, tokens_report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
