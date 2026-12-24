#!/usr/bin/env python3
"""Non-invasive CDP live theme injector for ChatGPT Desktop (Owl/Electron).

Uses ONLY the Python standard library (zero pip dependencies) with a minimal
RFC 6455 WebSocket client to inject, hot-reload, or remove a custom CSS theme
across the main window and any newly opened detached/child windows.

Examples:
  # Launch ChatGPT Desktop with CDP enabled (preserves ~/.config/chatgpt-flags.conf)
  python3 scripts/inject_theme.py --launch --watch themes/monolith-minimal.css

  # Attach to an already running debuggable instance once
  python3 scripts/inject_theme.py --once themes/monolith-minimal.css

  # Switch optional accent variant (vermilion | cobalt | sage | ink)
  python3 scripts/inject_theme.py --once --accent cobalt themes/monolith-minimal.css

  # Remove injected theme immediately
  python3 scripts/inject_theme.py --reset
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import pathlib
import socket
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

STYLE_ID = "codex-custom-theme-style"
DEFAULT_PORT = 9229
FLAGS_FILE = pathlib.Path.home() / ".config" / "chatgpt-flags.conf"


class MiniWebSocket:
    """Minimal synchronous RFC 6455 client for local CDP endpoints."""

    def __init__(self, ws_url: str, timeout: float = 5.0) -> None:
        parsed = urllib.parse.urlparse(ws_url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or (443 if parsed.scheme == "wss" else 80)
        path = parsed.path or "/"
        if parsed.query:
            path = f"{path}?{parsed.query}"

        self.sock = socket.create_connection((host, port), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        req = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(req.encode("ascii"))
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError("WebSocket handshake closed unexpectedly")
            buf += chunk
        header, rest = buf.split(b"\r\n\r\n", 1)
        if b" 101 " not in header.split(b"\r\n", 1)[0]:
            raise ConnectionError(f"WebSocket upgrade failed: {header[:200]!r}")
        expected_accept = base64.b64encode(
            hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode("ascii")).digest()
        ).decode("ascii")
        if expected_accept.encode("ascii") not in header:
            raise ConnectionError("Invalid Sec-WebSocket-Accept header")
        self._buf = rest
        self._next_id = 1

    def _recv_exact(self, n: int) -> bytes:
        while len(self._buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise ConnectionError("WebSocket closed")
            self._buf += chunk
        out, self._buf = self._buf[:n], self._buf[n:]
        return out

    def send_text(self, text: str) -> None:
        payload = text.encode("utf-8")
        mask = os.urandom(4)
        header = bytearray([0x81])
        length = len(payload)
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", length))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", length))
        header.extend(mask)
        masked = bytes(b ^ mask[i & 3] for i, b in enumerate(payload))
        self.sock.sendall(bytes(header) + masked)

    def recv_text(self) -> str:
        chunks: list[bytes] = []
        while True:
            b0, b1 = self._recv_exact(2)
            fin = bool(b0 & 0x80)
            opcode = b0 & 0x0F
            masked = bool(b1 & 0x80)
            length = b1 & 0x7F
            if length == 126:
                length = struct.unpack("!H", self._recv_exact(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._recv_exact(8))[0]
            mask = self._recv_exact(4) if masked else None
            data = self._recv_exact(length)
            if mask:
                data = bytes(b ^ mask[i & 3] for i, b in enumerate(data))
            if opcode == 0x8:
                raise ConnectionError("WebSocket closed by server")
            if opcode == 0x9:  # ping -> pong
                self.sock.sendall(bytes([0x8A, 0x80]) + os.urandom(4))
                continue
            if opcode in (0x0, 0x1):
                chunks.append(data)
                if fin:
                    return b"".join(chunks).decode("utf-8", errors="replace")

    def call(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        cid = self._next_id
        self._next_id += 1
        msg = {"id": cid, "method": method, "params": params or {}}
        self.send_text(json.dumps(msg))
        while True:
            raw = self.recv_text()
            data = json.loads(raw)
            if data.get("id") == cid:
                if "error" in data:
                    raise RuntimeError(f"CDP {method} error: {data['error']}")
                return data.get("result", {})

    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass

    def __enter__(self) -> "MiniWebSocket":
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()


def fetch_targets(port: int) -> list[dict[str, Any]]:
    url = f"http://127.0.0.1:{port}/json/list"
    with urllib.request.urlopen(url, timeout=2.5) as resp:
        return json.loads(resp.read().decode("utf-8"))


def build_inject_js(
    css: str,
    theme_name: str = "custom",
    accent: str | None = None,
    force_theme: str | None = None,
    companion_js: str = "",
) -> str:
    css_json = json.dumps(css)
    name_json = json.dumps(theme_name)
    accent_js = (
        f"root.setAttribute('data-monolith-accent', {json.dumps(accent)});"
        if accent and accent != "vermilion"
        else "root.removeAttribute('data-monolith-accent');"
    )
    theme_js = (
        f"root.setAttribute('data-theme', {json.dumps(force_theme)});"
        if force_theme in ("light", "dark")
        else ""
    )
    js_block = (
        f"""
  if (window.__codexThemeCleanup) {{
    try {{ window.__codexThemeCleanup(); }} catch (_) {{}}
    delete window.__codexThemeCleanup;
  }}
  (() => {{
{companion_js}
  }})();"""
        if companion_js
        else """
  if (window.__codexThemeCleanup) {
    try { window.__codexThemeCleanup(); } catch (_) {}
    delete window.__codexThemeCleanup;
  }"""
    )
    return f"""(() => {{
  const id = {json.dumps(STYLE_ID)};
  const css = {css_json};
  const root = document.documentElement;
  {accent_js}
  {theme_js}
  let el = document.getElementById(id);
  if (!el) {{
    el = document.createElement('style');
    el.id = id;
  }}
  el.setAttribute('data-custom-theme', {name_json});
  if (el.textContent !== css) el.textContent = css;
  const head = document.head || document.documentElement;
  if (head.lastElementChild !== el) head.appendChild(el);
  if (!window.__codexThemeObserver) {{
    const keepLast = () => {{
      const s = document.getElementById(id);
      if (s && document.head && document.head.lastElementChild !== s) {{
        document.head.appendChild(s);
      }}
    }};
    window.__codexThemeObserver = new MutationObserver(keepLast);
    if (document.head) {{
      window.__codexThemeObserver.observe(document.head, {{ childList: true }});
    }}
  }}{js_block}
  return {{ ok: true, bytes: css.length, jsBytes: {len(companion_js)}, theme: root.dataset.theme || null, title: document.title }};
}})()"""


def build_reset_js() -> str:
    return f"""(() => {{
  if (window.__codexThemeObserver) {{
    window.__codexThemeObserver.disconnect();
    delete window.__codexThemeObserver;
  }}
  if (window.__codexThemeCleanup) {{
    try {{ window.__codexThemeCleanup(); }} catch (_) {{}}
    delete window.__codexThemeCleanup;
  }}
  const el = document.getElementById({json.dumps(STYLE_ID)});
  if (el) el.remove();
  document.documentElement.removeAttribute('data-monolith-accent');
  return {{ ok: true, removed: Boolean(el) }};
}})()"""


def is_app_target(target: dict[str, Any]) -> bool:
    if target.get("type") != "page":
        return False
    url = target.get("url", "")
    return not url.startswith("devtools://") and "webSocketDebuggerUrl" in target


def apply_to_all_targets(
    port: int, expression: str, persist_on_load: bool = True
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for target in fetch_targets(port):
        if not is_app_target(target):
            continue
        ws_url = target["webSocketDebuggerUrl"]
        try:
            with MiniWebSocket(ws_url) as ws:
                if persist_on_load:
                    ws.call("Page.enable")
                    ws.call("Page.addScriptToEvaluateOnNewDocument", {"source": expression})
                res = ws.call(
                    "Runtime.evaluate",
                    {"expression": expression, "returnByValue": True},
                )
                results.append(
                    {
                        "target": target.get("title") or target.get("url"),
                        "result": res.get("result", {}).get("value"),
                    }
                )
        except Exception as exc:
            results.append({"target": target.get("title") or target.get("url"), "error": str(exc)})
    return results


def read_user_flags() -> list[str]:
    if not FLAGS_FILE.is_file():
        return []
    flags: list[str] = []
    for raw in FLAGS_FILE.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        flags.append(line)
    return flags


def launch_chatgpt(port: int, user_data_dir: pathlib.Path | None = None) -> subprocess.Popen[bytes]:
    cmd = ["chatgpt", f"--remote-debugging-port={port}"]
    if user_data_dir is not None:
        cmd.append(f"--user-data-dir={user_data_dir}")
    env = os.environ.copy()
    env.setdefault("GTK_IM_MODULE", "fcitx")
    env.setdefault("XMODIFIERS", "@im=fcitx")
    env.setdefault("QT_IM_MODULE", "fcitx")
    # /usr/bin/chatgpt already reads ~/.config/chatgpt-flags.conf automatically.
    print(f"Launching: {' '.join(cmd)}")
    return subprocess.Popen(cmd, env=env, start_new_session=True)


def wait_for_cdp(port: int, timeout_s: float = 20.0) -> bool:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            targets = fetch_targets(port)
            if any(is_app_target(t) for t in targets):
                return True
        except Exception:
            pass
        time.sleep(0.35)
    return False


def main() -> int:
    ap = argparse.ArgumentParser(description="Inject custom CSS theme into ChatGPT Desktop via CDP.")
    ap.add_argument(
        "theme_css",
        nargs="?",
        type=pathlib.Path,
        default=pathlib.Path("themes/monolith-minimal.css"),
        help="Path to CSS theme file",
    )
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--accent", choices=("vermilion", "cobalt", "sage", "ink"), default="vermilion")
    ap.add_argument("--theme", choices=("auto", "light", "dark"), default="auto")
    ap.add_argument("--launch", action="store_true", help="Launch ChatGPT Desktop with CDP enabled")
    ap.add_argument("--user-data-dir", type=pathlib.Path, default=None, help="Optional isolated profile dir")
    ap.add_argument("--once", action="store_true", help="Inject once and exit")
    ap.add_argument("--watch", action="store_true", help="Watch CSS file and keep injecting new windows")
    ap.add_argument("--reset", action="store_true", help="Remove injected theme from all targets")
    args = ap.parse_args()

    if args.launch:
        launch_chatgpt(args.port, args.user_data_dir)
        if not wait_for_cdp(args.port):
            print(f"ERROR: Timed out waiting for CDP on port {args.port}", file=sys.stderr)
            return 1

    if args.reset:
        res = apply_to_all_targets(args.port, build_reset_js(), persist_on_load=False)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    css_path: pathlib.Path = args.theme_css
    if not css_path.is_file():
        print(f"ERROR: CSS file not found: {css_path}", file=sys.stderr)
        return 1

    force_theme = None if args.theme == "auto" else args.theme
    js_path = css_path.with_suffix(".js")

    def _inject() -> None:
        css = css_path.read_text(encoding="utf-8")
        companion_js = js_path.read_text(encoding="utf-8") if js_path.is_file() else ""
        expr = build_inject_js(
            css,
            theme_name=css_path.stem,
            accent=args.accent,
            force_theme=force_theme,
            companion_js=companion_js,
        )
        res = apply_to_all_targets(args.port, expr, persist_on_load=True)
        extra = f" + {js_path.name} ({len(companion_js):,} chars)" if companion_js else ""
        print(f"[{time.strftime('%H:%M:%S')}] Injected {css_path.name} ({len(css):,} chars){extra} -> {len(res)} target(s)")
        for item in res:
            print(" ", json.dumps(item, ensure_ascii=False))

    _inject()
    if args.watch and not args.once:
        print(f"Watching {css_path} and new windows on port {args.port} (Ctrl+C to stop)...")
        def _sig() -> tuple[int, int]:
            c_m = css_path.stat().st_mtime_ns
            j_m = js_path.stat().st_mtime_ns if js_path.is_file() else 0
            return (c_m, j_m)
        last_mtime = _sig()
        seen_ids: set[str] = {t["id"] for t in fetch_targets(args.port) if is_app_target(t)}
        try:
            while True:
                time.sleep(0.6)
                mtime = _sig()
                targets = fetch_targets(args.port)
                app_ids = {t["id"] for t in targets if is_app_target(t)}
                if mtime != last_mtime or not app_ids.issubset(seen_ids):
                    last_mtime = mtime
                    seen_ids = app_ids
                    _inject()
        except KeyboardInterrupt:
            print("\nStopped watching.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
