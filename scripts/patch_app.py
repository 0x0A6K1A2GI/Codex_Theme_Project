#!/usr/bin/env python3
"""Patch a ChatGPT Desktop app.asar so every app window loads warm-paper.

The patch appends a small hook to .vite/build/early-bootstrap.js inside
app.asar and invalidates its Owl CJS bytecode cache entry. On every window's
dom-ready event for app:// pages, the hook reads:
  - ~/.config/chatgpt-warm-paper/warm-paper.css (or $CHATGPT_THEME_CSS)
  - ~/.config/chatgpt-warm-paper/warm-paper.js  (or $CHATGPT_THEME_JS)
and injects an unlayered <style id="codex-custom-theme-style"> at the end of
document.head (matching scripts/inject_theme.py's exact cascade order) plus the
companion script inside an IIFE.

Set CHATGPT_NO_THEME=1 in the environment to bypass injection temporarily.

Usage: patch_app.py <source app.asar> <output app.asar>
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile

TARGET_PATH = (".vite", "build", "early-bootstrap.js")
TARGET_KEY = "/".join(TARGET_PATH)
CACHE_META_PATH = (".owl-cjs-cache.json",)
CACHE_BLOB_PATH = (".vite", "build", "early-bootstrap.js.owl-cjs-cache")
MARKER = "// >>> codex-warm-paper-theme >>>"

HOOK = r"""
// >>> codex-warm-paper-theme >>>
try {
  (() => {
    if (process.env.CHATGPT_NO_THEME === "1") return;
    const fs = require("node:fs");
    const os = require("node:os");
    const path = require("node:path");
    const { app } = require("electron");
    const configDir = process.env.XDG_CONFIG_HOME || path.join(os.homedir(), ".config");
    const cssPath = process.env.CHATGPT_THEME_CSS ||
      path.join(configDir, "chatgpt-warm-paper", "warm-paper.css");
    const jsPath = process.env.CHATGPT_THEME_JS ||
      path.join(configDir, "chatgpt-warm-paper", "warm-paper.js");
    const STYLE_ID = "codex-custom-theme-style";
    const THEME_NAME = "warm-paper";

    const readText = (p) => {
      try {
        return fs.readFileSync(p, "utf8");
      } catch {
        return "";
      }
    };

    const buildPayload = (css, js) => {
      const cssJson = JSON.stringify(css);
      const nameJson = JSON.stringify(THEME_NAME);
      const styleIdJson = JSON.stringify(STYLE_ID);
      const jsBlock = js
        ? `
  if (window.__codexThemeCleanup) {
    try { window.__codexThemeCleanup(); } catch (_) {}
    delete window.__codexThemeCleanup;
  }
  (() => {
${js}
  })();`
        : "";
      return `(() => {
  const id = ${styleIdJson};
  const css = ${cssJson};
  const root = document.documentElement;
  if (!root) return false;
  let el = document.getElementById(id);
  if (!el) {
    el = document.createElement("style");
    el.id = id;
  }
  el.setAttribute("data-custom-theme", ${nameJson});
  if (el.textContent !== css) el.textContent = css;
  const head = document.head || root;
  if (head.lastElementChild !== el) head.appendChild(el);
  if (!window.__codexThemeObserver) {
    const keepLast = () => {
      const s = document.getElementById(id);
      if (s && document.head && document.head.lastElementChild !== s) {
        document.head.appendChild(s);
      }
    };
    window.__codexThemeObserver = new MutationObserver(keepLast);
    if (document.head) {
      window.__codexThemeObserver.observe(document.head, { childList: true });
    }
  }${jsBlock}
  return true;
})()`;
    };

    const isAppUrl = (url) =>
      typeof url === "string" && (url.startsWith("app://-/") || url === "app://-");

    const inject = (contents) => {
      try {
        if (contents.isDestroyed()) return;
        const url = contents.getURL();
        if (!isAppUrl(url)) return;
        const css = readText(cssPath);
        if (!css) return;
        const js = readText(jsPath);
        void Promise.resolve(contents.executeJavaScript(buildPayload(css, js))).catch(() => {});
      } catch {}
    };

    app.on("web-contents-created", (_event, contents) => {
      try {
        if (contents.getType() !== "window") return;
        contents.on("dom-ready", () => inject(contents));
      } catch {}
    });
  })();
} catch {}
// <<< codex-warm-paper-theme <<<
"""


def read_asar(path: str):
    with open(path, "rb") as f:
        data = f.read()
    if len(data) < 16:
        raise SystemExit(f"not an asar archive: {path}")
    header_pickle_len = struct.unpack_from("<I", data, 4)[0]
    json_len = struct.unpack_from("<I", data, 12)[0]
    header = json.loads(data[16 : 16 + json_len].decode("utf-8"))
    base = 8 + header_pickle_len
    if base > len(data):
        raise SystemExit("invalid asar header offset")
    return header, data, base


def iter_leaves(node: dict, prefix: tuple[str, ...] = ()):
    for name, child in node.get("files", {}).items():
        path = prefix + (name,)
        if "files" in child:
            yield from iter_leaves(child, path)
        else:
            yield path, child


def get_parent(header: dict, path: tuple[str, ...]) -> dict | None:
    node = header
    for part in path[:-1]:
        node = node.get("files", {}).get(part)
        if node is None:
            return None
    return node.get("files")


def sha256_integrity(blob: bytes) -> dict:
    block_size = 4 * 1024 * 1024
    blocks = [
        hashlib.sha256(blob[i : i + block_size]).hexdigest()
        for i in range(0, len(blob), block_size)
    ] or [hashlib.sha256(b"").hexdigest()]
    return {
        "algorithm": "SHA256",
        "hash": hashlib.sha256(blob).hexdigest(),
        "blockSize": block_size,
        "blocks": blocks,
    }


def patch_entry(text: str) -> str:
    if MARKER in text:
        raise SystemExit("app.asar is already patched")
    patched = text + HOOK
    node = shutil.which("node")
    if node:
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as tmp:
            tmp.write(patched)
            tmp_path = tmp.name
        try:
            res = subprocess.run([node, "--check", tmp_path], capture_output=True, text=True)
            if res.returncode != 0:
                raise SystemExit(f"node --check failed on patched early-bootstrap.js:\n{res.stderr}")
        finally:
            os.unlink(tmp_path)
    return patched


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    src, dst = sys.argv[1], sys.argv[2]
    header, archive, base = read_asar(src)

    leaves = list(iter_leaves(header))
    entry = next((node for path, node in leaves if path == TARGET_PATH), None)
    if entry is None:
        raise SystemExit(f"{TARGET_KEY} not found in app.asar")

    old_offset = base + int(entry["offset"])
    old_blob = archive[old_offset : old_offset + int(entry["size"])]
    patched_blob = patch_entry(old_blob.decode("utf-8")).encode("utf-8")
    entry["size"] = len(patched_blob)
    entry["integrity"] = sha256_integrity(patched_blob)

    # Invalidate Owl's cached bytecode for early-bootstrap.js so our hook always runs.
    replacements: dict[tuple[str, ...], bytes] = {TARGET_PATH: patched_blob}
    dropped: set[tuple[str, ...]] = set()

    cache_meta_node = next((node for path, node in leaves if path == CACHE_META_PATH), None)
    if cache_meta_node is not None and not cache_meta_node.get("unpacked"):
        meta_off = base + int(cache_meta_node["offset"])
        meta_blob = archive[meta_off : meta_off + int(cache_meta_node["size"])]
        meta = json.loads(meta_blob.decode("utf-8"))
        if TARGET_KEY in meta:
            del meta[TARGET_KEY]
            new_meta = json.dumps(meta, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            cache_meta_node["size"] = len(new_meta)
            cache_meta_node["integrity"] = sha256_integrity(new_meta)
            replacements[CACHE_META_PATH] = new_meta

    cache_parent = get_parent(header, CACHE_BLOB_PATH)
    if cache_parent is not None and CACHE_BLOB_PATH[-1] in cache_parent:
        del cache_parent[CACHE_BLOB_PATH[-1]]
        dropped.add(CACHE_BLOB_PATH)

    # Re-pack every remaining packed entry, keeping original data order.
    packed = []
    for path, node in leaves:
        if path in dropped or node.get("unpacked"):
            continue
        old_off = base + int(node["offset"])
        size = int(node["size"])
        blob = replacements.get(path)
        if blob is None:
            blob = archive[old_off : old_off + size]
        packed.append((int(node["offset"]), node, blob))
    packed.sort(key=lambda item: item[0])

    chunks = []
    cursor = 0
    for _, node, blob in packed:
        node["offset"] = str(cursor)
        chunks.append(blob)
        cursor += len(blob)

    header_json = json.dumps(header, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    pad = (-len(header_json)) % 4
    pickle_len = 8 + len(header_json) + pad
    prefix = (
        struct.pack("<I", 4)
        + struct.pack("<I", pickle_len)
        + struct.pack("<I", pickle_len - 4)
        + struct.pack("<I", len(header_json))
        + header_json
        + b"\x00" * pad
    )
    dst = os.path.abspath(dst)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp_dst = dst + ".tmp"
    with open(tmp_dst, "wb") as out:
        out.write(prefix)
        for blob in chunks:
            out.write(blob)
    os.replace(tmp_dst, dst)
    os.chmod(dst, 0o644)
    print(f"patched {dst} ({os.path.getsize(dst)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
