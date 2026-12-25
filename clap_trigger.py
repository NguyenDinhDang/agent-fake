#!/usr/bin/env python3
"""Full cinematic clap pipeline:
Clap -> YouTube ('nắng dưới chân mây remix tiktok') -> VS Code (5s)
     -> ASCII Microphone terminal ('Tao muốn vibe code')
     -> Single fake Claude Code terminal (~4s, 'Làm tôi 1 app triệu đô')
     -> Auto-tiled 8 AI-agent terminals running endlessly.
"""

from __future__ import annotations

import argparse
import math
import os
import signal
import struct
import subprocess
import sys
import time
from collections import deque

from env_loader import load_dotenv

load_dotenv()

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
GRID_SCRIPT = os.path.join(SCRIPT_DIR, "terminal_grid.py")

RATE = 16000
WIN = 128  # 8 ms analysis window -> claps are impulsive, speech/music are not
WIN_BYTES = WIN * 2


def spawn_agents(count: int, cols_grid: int) -> None:
    env = os.environ.copy()
    env["GDK_BACKEND"] = "x11"
    subprocess.Popen(
        [
            sys.executable,
            GRID_SCRIPT,
            "--count",
            str(count),
            "--cols-grid",
            str(cols_grid),
            "--vscode-delay",
            "0",
        ],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def open_vscode(folder: str) -> None:
    env = {k: v for k, v in os.environ.items() if k != "GDK_BACKEND"}
    cmd = ["code", "--new-window", folder]
    extra_files = [p.strip() for p in os.environ.get("VSCODE_FILES", "").split(",") if p.strip()]
    for rel in extra_files:
        candidate = rel if os.path.isabs(rel) else os.path.join(folder, rel)
        if os.path.isfile(candidate):
            cmd.append(candidate)
    subprocess.Popen(
        cmd,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def run_scene(args: argparse.Namespace) -> None:
    """Execute the 5-beat cinematic sequence."""
    if not args.no_youtube and args.music:
        print(f"🎵 [1/5] Mở YouTube, gõ tìm '{args.music}' và bấm phát...")
        try:
            from youtube_player import play_youtube

            play_youtube(query=args.music, watch_hold=args.yt_hold)
        except Exception as exc:
            print(f"[CẢNH BÁO] Lỗi tự động YouTube ({exc}), chuyển tiếp sang VS Code...", file=sys.stderr)

    if not args.no_vscode:
        print(f"💻 [2/5] Mở VS Code ({args.vscode_folder}) trong {args.vscode_hold:.1f}s...")
        open_vscode(args.vscode_folder)
        time.sleep(max(0.0, args.vscode_hold))

    if not args.no_intro:
        print(
            f"🎙️  [3/5] Mở Terminal Micro ASCII ({args.mic_hold:.1f}s -> diễn: 'Tao muốn vibe code')\n"
            f"✻  [4/5] Mở Claude Code đơn ({args.claude_hold:.1f}s -> diễn: 'Làm tôi 1 app triệu đô')..."
        )
        from voice_intro import run_voice_intro

        run_voice_intro(
            mic_hold=args.mic_hold,
            claude_hold=args.claude_hold,
            no_transcript=args.no_transcript,
        )

    print(f"🤖 [5/5] BÙM! Bung lưới {args.count} terminal AI agent!")
    spawn_agents(args.count, args.cols_grid)


def spawn_scene_detached(args: argparse.Namespace) -> None:
    cmd = [
        sys.executable,
        os.path.abspath(__file__),
        "--run-scene",
        "--count",
        str(args.count),
        "--cols-grid",
        str(args.cols_grid),
        "--music",
        args.music,
        "--yt-hold",
        str(args.yt_hold),
        "--vscode-hold",
        str(args.vscode_hold),
        "--vscode-folder",
        args.vscode_folder,
        "--mic-hold",
        str(args.mic_hold),
        "--claude-hold",
        str(args.claude_hold),
    ]
    if args.no_youtube:
        cmd.append("--no-youtube")
    if args.no_vscode:
        cmd.append("--no-vscode")
    if args.no_intro:
        cmd.append("--no-intro")
    if args.no_transcript:
        cmd.append("--no-transcript")
    subprocess.Popen(cmd, start_new_session=True)


def analyze(data: bytes, prev: int) -> tuple[int, float, int]:
    n = len(data) // 2
    s = struct.unpack(f"<{n}h", data[: n * 2])
    hp_peak, acc = 0, 0
    for x in s:
        d = x - prev
        prev = x
        hp_peak = max(hp_peak, abs(d))
        acc += d * d
    return hp_peak, math.sqrt(acc / n), prev


def listen(args: argparse.Namespace) -> None:
    proc = subprocess.Popen(
        ["pw-record", "--format", "s16", "--rate", str(RATE), "--channels", "1", "-"],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )

    def stop(*_a: object) -> None:
        proc.terminate()
        sys.exit(0)

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)

    warmup = int(4.0 * RATE / WIN)  # 4s: mic opens saturated / AGC settles
    history: deque[float] = deque(maxlen=int(1.0 * RATE / WIN))  # ~1s of 8ms windows
    prev, idx, last = 0, 0, 0.0
    armed = False
    if not args.quiet:
        print("⏳ Đang ổn định micro 4 giây - ĐỪNG vỗ tay vội...")

    assert proc.stdout is not None
    while True:
        data = proc.stdout.read(WIN_BYTES)
        if len(data) < WIN_BYTES:
            print("[LỖI] pw-record dừng bất ngờ", file=sys.stderr)
            return
        hp_peak, hp_rms, prev = analyze(data, prev)
        idx += 1
        history.append(hp_rms)
        if idx <= warmup:
            continue
        if not armed:
            armed = True
            if not args.quiet:
                print(
                    f"🎙️  SẴN SÀNG - hãy vỗ tay! (hp_peak >= {args.threshold}, đột biến >= {args.ratio}x nền)\n"
                    f"    1) YouTube: '{args.music}'\n"
                    f"    2) VS Code: {args.vscode_hold:.1f}s\n"
                    f"    3) Micro ASCII: {args.mic_hold:.1f}s ('Tao muốn vibe code')\n"
                    f"    4) Claude Code: {args.claude_hold:.1f}s ('Làm tôi 1 app triệu đô')\n"
                    f"    5) Bung lưới {args.count} AI Agents!\n"
                )

        ordered = sorted(history)
        base = max(ordered[len(ordered) // 2], 600.0)
        onset = hp_rms / base
        clap = hp_peak >= args.threshold and onset >= args.ratio and hp_rms >= 3500
        now = time.monotonic()

        if args.debug and (hp_peak >= args.threshold * 0.6 or clap):
            print(
                f"  peak={hp_peak:5d} rms={hp_rms:6.0f} nền={base:5.0f} "
                f"đột biến={onset:4.1f}x {'<== CLAP' if clap else ''}"
            )
        elif not args.quiet and not args.debug and idx % 6 == 0:
            bars = min(30, int(hp_peak / 40000 * 30))
            sys.stdout.write(
                f"\rMic [{'█' * bars}{'·' * (30 - bars)}] {hp_peak:5d}/{args.threshold}  nền={base:5.0f}  "
            )
            sys.stdout.flush()

        if clap and now - last >= args.cooldown:
            last = now
            if not args.quiet:
                print(f"\n\n👏 VỖ TAY! peak={hp_peak} ({onset:.1f}x nền) -> Bắt đầu kịch bản!")
            if args.once:
                proc.terminate()
                run_scene(args)
                return
            spawn_scene_detached(args)


def main() -> None:
    ap = argparse.ArgumentParser(description="Full clap-triggered vibe-coding video pipeline")
    ap.add_argument("--count", type=int, default=8)
    ap.add_argument("--cols-grid", type=int, default=4)
    ap.add_argument(
        "--threshold",
        type=int,
        default=int(os.environ.get("CLAP_THRESHOLD", "29000")),
        help="độ sắc tối thiểu của tiếng vỗ (mặc định 29000)",
    )
    ap.add_argument(
        "--ratio",
        type=float,
        default=float(os.environ.get("CLAP_RATIO", "3.5")),
        help="độ vọt so với tiếng nền (mặc định 3.5)",
    )
    ap.add_argument("--cooldown", type=float, default=20.0)
    ap.add_argument(
        "--music",
        default=os.environ.get("YOUTUBE_QUERY", "lofi coding beats"),
        help="Từ khóa tìm trên YouTube",
    )
    ap.add_argument(
        "--yt-hold",
        type=float,
        default=float(os.environ.get("YOUTUBE_HOLD", "2.5")),
        help="Số giây giữ màn hình YouTube sau khi nhạc phát",
    )
    default_project = os.path.expanduser(os.environ.get("VSCODE_FOLDER", "~"))
    if not os.path.isdir(default_project):
        default_project = os.path.expanduser("~")
    ap.add_argument(
        "--vscode-hold",
        type=float,
        default=float(os.environ.get("VSCODE_HOLD", "8.5")),
        help="Số giây hiển thị VS Code (mặc định 8.5s)",
    )
    ap.add_argument("--vscode-folder", default=default_project, help="Thư mục mở trong VS Code")
    ap.add_argument(
        "--mic-hold",
        type=float,
        default=float(os.environ.get("MIC_HOLD", "3.8")),
        help="Số giây hiện Micro ASCII để nói câu 1",
    )
    ap.add_argument(
        "--claude-hold",
        type=float,
        default=float(os.environ.get("CLAUDE_HOLD", "4.0")),
        help="Số giây hiện Claude Code đơn để nói câu 2",
    )
    ap.add_argument("--no-transcript", action="store_true", help="Không tự gõ lại câu thoại lên màn hình")
    ap.add_argument("--no-youtube", action="store_true", help="Bỏ qua bước mở YouTube")
    ap.add_argument("--no-vscode", action="store_true", help="Bỏ qua bước mở VS Code")
    ap.add_argument("--no-intro", action="store_true", help="Bỏ qua bước Micro ASCII + Claude Code đơn")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--test", action="store_true", help="Chạy thử ngay full kịch bản, không cần vỗ tay")
    ap.add_argument("--run-scene", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--debug", action="store_true", help="in số đo khi có âm thanh lớn để chỉnh ngưỡng")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()

    if a.test or a.run_scene:
        run_scene(a)
        return
    listen(a)


if __name__ == "__main__":
    main()
