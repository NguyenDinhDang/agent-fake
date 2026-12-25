#!/usr/bin/env python3
"""Open YouTube in CocCoc/Chrome, visibly type a search query, press Enter, and click the first video to play."""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import time
import urllib.parse
import urllib.request
from urllib.parse import urlparse

from env_loader import load_dotenv

load_dotenv()


class CDPClient:
    """Minimal pure-stdlib Chrome DevTools Protocol WebSocket client."""

    def __init__(self, ws_url: str, timeout: float = 10.0) -> None:
        u = urlparse(ws_url)
        host = u.hostname or "127.0.0.1"
        port = u.port or 80
        path = u.path + (f"?{u.query}" if u.query else "")

        self.sock = socket.create_connection((host, port), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        handshake = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(handshake.encode("ascii"))

        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise RuntimeError("CDP WebSocket handshake closed early")
            buf += chunk
        header, self._rx_buf = buf.split(b"\r\n\r\n", 1)
        if b"101" not in header.splitlines()[0]:
            raise RuntimeError(f"CDP WebSocket handshake failed: {header!r}")
        self._next_id = 1

    def _read_exact(self, n: int) -> bytes:
        while len(self._rx_buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise RuntimeError("CDP WebSocket closed")
            self._rx_buf += chunk
        out, self._rx_buf = self._rx_buf[:n], self._rx_buf[n:]
        return out

    def _send_frame(self, payload: bytes, opcode: int = 0x1) -> None:
        mask = os.urandom(4)
        header = bytearray([0x80 | opcode])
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
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(bytes(header) + masked)

    def _recv_frame(self) -> bytes:
        while True:
            b0, b1 = self._read_exact(2)
            opcode = b0 & 0x0F
            masked = (b1 & 0x80) != 0
            length = b1 & 0x7F
            if length == 126:
                (length,) = struct.unpack("!H", self._read_exact(2))
            elif length == 127:
                (length,) = struct.unpack("!Q", self._read_exact(8))
            mask = self._read_exact(4) if masked else b""
            data = self._read_exact(length)
            if masked:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            if opcode == 0x9:  # ping -> pong
                self._send_frame(data, opcode=0xA)
                continue
            if opcode == 0x8:  # close
                raise RuntimeError("CDP WebSocket closed by browser")
            if opcode in (0x1, 0x2):
                return data

    def call(self, method: str, params: dict | None = None) -> dict:
        msg_id = self._next_id
        self._next_id += 1
        payload = json.dumps({"id": msg_id, "method": method, "params": params or {}}).encode("utf-8")
        self._send_frame(payload)
        while True:
            raw = self._recv_frame()
            resp = json.loads(raw.decode("utf-8", "ignore"))
            if resp.get("id") == msg_id:
                if "error" in resp:
                    raise RuntimeError(f"CDP error calling {method}: {resp['error']}")
                return resp.get("result", {})

    def eval_js(self, expression: str) -> object:
        res = self.call(
            "Runtime.evaluate",
            {"expression": expression, "returnByValue": True, "awaitPromise": True},
        )
        return res.get("result", {}).get("value")

    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass


def pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def pick_browser(preferred: str | None = None) -> str:
    candidates = [preferred] if preferred else []
    candidates += ["coccoc-browser", "google-chrome", "google-chrome-stable", "chromium"]
    for c in candidates:
        if c and shutil.which(c):
            return c
    raise RuntimeError("Không tìm thấy trình duyệt CocCoc hoặc Chrome")


def fallback_video_id(query: str) -> str | None:
    try:
        url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(query)
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        html = urllib.request.urlopen(req, timeout=5).read().decode("utf-8", "ignore")
        ids = re.findall(r'"videoId":"([A-Za-z0-9_-]{11})"', html)
        return ids[0] if ids else None
    except Exception:
        return None


def wait_for_page_ws(port: int, timeout: float = 10.0) -> str:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            raw = urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=1.0).read()
            targets = json.loads(raw.decode("utf-8", "ignore"))
            pages = [t for t in targets if t.get("type") == "page" and t.get("webSocketDebuggerUrl")]
            for p in pages:
                if "youtube.com" in p.get("url", ""):
                    return p["webSocketDebuggerUrl"]
            if pages:
                return pages[0]["webSocketDebuggerUrl"]
        except Exception:
            pass
        time.sleep(0.12)
    raise RuntimeError("Không kết nối được cổng điều khiển trình duyệt (CDP)")


def play_youtube(
    query: str,
    watch_hold: float = 2.5,
    type_delay: float = 0.045,
    headless: bool = False,
    browser_bin: str | None = None,
) -> subprocess.Popen[bytes]:
    browser = pick_browser(browser_bin or os.environ.get("BROWSER_BIN") or None)
    port = pick_free_port()
    profile_dir = os.path.expanduser(
        os.environ.get("BROWSER_PROFILE_DIR", "~/.cache/agent-fake-yt-profile")
    )
    os.makedirs(profile_dir, exist_ok=True)

    # Clean stale singleton locks if previous browser crashed
    for lock_name in ("SingletonLock", "SingletonCookie", "SingletonSocket"):
        lock_path = os.path.join(profile_dir, lock_name)
        if os.path.lexists(lock_path):
            try:
                os.unlink(lock_path)
            except OSError:
                pass

    cmd = [
        browser,
        f"--remote-debugging-port={port}",
        f"--user-data-dir={profile_dir}",
        "--no-first-run",
        "--no-default-browser-check",
        "--autoplay-policy=no-user-gesture-required",
        "--disable-features=PreloadMediaEngagementData,MediaEngagementBypassAutoplayPolicies",
        "--start-maximized",
    ]
    if headless:
        cmd.append("--headless=new")
    cmd.append("https://www.youtube.com")

    env = {k: v for k, v in os.environ.items() if k != "GDK_BACKEND"}
    proc = subprocess.Popen(
        cmd,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )

    ws_url = wait_for_page_ws(port, timeout=12.0)
    cdp = CDPClient(ws_url)
    try:
        cdp.call("Page.enable")
        cdp.call("Runtime.enable")

        # 1. Wait for YouTube search box to appear and focus it
        deadline = time.monotonic() + 12.0
        box_pos = None
        while time.monotonic() < deadline:
            box_pos = cdp.eval_js(
                """(() => {
                    const el = document.querySelector('input[name="search_query"], input#search');
                    if (!el) return null;
                    const r = el.getBoundingClientRect();
                    if (r.width < 20 || r.height < 10) return null;
                    el.focus();
                    el.value = '';
                    return {x: r.left + r.width / 2, y: r.top + r.height / 2};
                })()"""
            )
            if isinstance(box_pos, dict):
                break
            time.sleep(0.15)

        if isinstance(box_pos, dict):
            # Real mouse click into search bar so focus ring & cursor show up
            x, y = float(box_pos["x"]), float(box_pos["y"])
            cdp.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y})
            cdp.call("Input.dispatchMouseEvent", {"type": "mousePressed", "x": x, "y": y, "button": "left", "clickCount": 1})
            cdp.call("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x, "y": y, "button": "left", "clickCount": 1})
            time.sleep(0.25)

            # 2. Type query character-by-character cleanly (supports Vietnamese UTF-8)
            for ch in query:
                cdp.call("Input.insertText", {"text": ch})
                time.sleep(type_delay)

            time.sleep(0.35)

            # 3. Press Enter to trigger search
            cdp.call(
                "Input.dispatchKeyEvent",
                {
                    "type": "keyDown",
                    "key": "Enter",
                    "code": "Enter",
                    "windowsVirtualKeyCode": 13,
                    "nativeVirtualKeyCode": 13,
                },
            )
            cdp.call(
                "Input.dispatchKeyEvent",
                {
                    "type": "keyUp",
                    "key": "Enter",
                    "code": "Enter",
                    "windowsVirtualKeyCode": 13,
                    "nativeVirtualKeyCode": 13,
                },
            )
            time.sleep(0.4)
            # Backup click on search button if still on home page
            cdp.eval_js(
                """(() => {
                    if (!location.pathname.includes('/results')) {
                        const btn = document.querySelector('button.ytSearchboxComponentSearchButton, button#search-icon-legacy');
                        if (btn) btn.click();
                    }
                })()"""
            )
        else:
            # Fallback direct navigation to search results
            search_url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(query)
            cdp.call("Page.navigate", {"url": search_url})

        # 4. Wait for first organic video result on search page
        deadline = time.monotonic() + 10.0
        target = None
        while time.monotonic() < deadline:
            target = cdp.eval_js(
                """(() => {
                    if (!location.pathname.includes('/results')) return null;
                    const renderers = document.querySelectorAll('ytd-video-renderer');
                    for (const item of renderers) {
                        const a = item.querySelector('a#video-title, a#thumbnail[href*="/watch"]');
                        if (!a || !a.href || !a.href.includes('/watch')) continue;
                        item.scrollIntoView({behavior: 'instant', block: 'center'});
                        const r = a.getBoundingClientRect();
                        if (r.width > 10 && r.height > 10) {
                            item.style.transition = 'outline 0.15s ease';
                            item.style.outline = '2px solid #ff0033';
                            item.style.borderRadius = '12px';
                            return {x: r.left + Math.min(120, r.width / 2), y: r.top + r.height / 2, href: a.href};
                        }
                    }
                    return null;
                })()"""
            )
            if isinstance(target, dict):
                break
            time.sleep(0.15)

        if isinstance(target, dict):
            # Brief visual pause on highlighted result so camera catches the selection, then click!
            tx, ty = float(target["x"]), float(target["y"])
            cdp.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": tx, "y": ty})
            time.sleep(0.45)
            cdp.call("Input.dispatchMouseEvent", {"type": "mousePressed", "x": tx, "y": ty, "button": "left", "clickCount": 1})
            cdp.call("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": tx, "y": ty, "button": "left", "clickCount": 1})
        else:
            vid = fallback_video_id(query)
            if vid:
                cdp.call("Page.navigate", {"url": f"https://www.youtube.com/watch?v={vid}"})

        # 5. Confirm /watch loaded and ensure video plays unmuted
        deadline = time.monotonic() + 8.0
        while time.monotonic() < deadline:
            playing = cdp.eval_js(
                """(() => {
                    if (!location.pathname.includes('/watch')) return false;
                    const skip = document.querySelector('.ytp-skip-ad-button, .ytp-ad-skip-button, .ytp-ad-skip-button-modern');
                    if (skip) skip.click();
                    const v = document.querySelector('video');
                    if (!v) return false;
                    v.muted = false;
                    if (v.volume < 0.5) v.volume = 1.0;
                    if (v.paused) v.play().catch(() => {});
                    return !v.paused && v.readyState >= 2;
                })()"""
            )
            if playing:
                break
            time.sleep(0.2)

        # Hold YouTube visible on screen briefly while music starts
        time.sleep(max(0.0, watch_hold))
    finally:
        cdp.close()

    return proc


def main() -> None:
    ap = argparse.ArgumentParser(description="Search and play a YouTube video visibly via CDP")
    ap.add_argument("--query", default="nắng dưới chân mây remix tiktok")
    ap.add_argument("--watch-hold", type=float, default=2.5, help="Seconds to keep YouTube on screen after play starts")
    ap.add_argument("--type-delay", type=float, default=0.045, help="Seconds per typed character")
    ap.add_argument("--browser", default=None, help="Browser binary override (coccoc-browser, google-chrome)")
    ap.add_argument("--headless", action="store_true", help="Run headless for smoke test")
    args = ap.parse_args()

    play_youtube(
        query=args.query,
        watch_hold=args.watch_hold,
        type_delay=args.type_delay,
        headless=args.headless,
        browser_bin=args.browser,
    )


if __name__ == "__main__":
    main()
