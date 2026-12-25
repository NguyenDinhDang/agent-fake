#!/usr/bin/env python3
"""Two-stage center-screen terminal intro before the 8-agent grid:
1) Studio Microphone terminal ("listening" while actor says "Tao muốn vibe code")
2) Single fake Claude Code terminal (waiting ~4s while actor says "Làm tôi 1 app triệu đô")
"""

from __future__ import annotations

import argparse
import math
import os
import random
import signal
import sys
import time

from env_loader import load_dotenv

load_dotenv()

R = "\033[0m"
B = "\033[1m"
D = "\033[2m"


def fg(n: int) -> str:
    return f"\033[38;5;{n}m"


CYAN = fg(51)
TEAL = fg(44)
GREEN = fg(46)
RED = fg(196)
ORANGE = fg(173)
SILVER = fg(252)
DARK_METAL = fg(240)
GRAY = fg(245)
WHITE = fg(255)

WAVE_PATTERNS_L = [
    "       ",
    "     │ ",
    "   │ ┃ ",
    " │ ┃ █ ",
    " ┃ █ █ ",
]

WAVE_PATTERNS_R = [
    "       ",
    " │     ",
    " ┃ │   ",
    " █ ┃ │ ",
    " █ █ ┃ ",
]

EQ_BLOCKS = "▁▂▃▄▅▆▇█"


def render_mic_frame(elapsed: float, frame: int) -> str:
    led_on = (frame % 8) < 5
    rec_badge = f"{RED}{B}● REC{R}" if led_on else f"{DARK_METAL}○ REC{R}"
    mic_led = f"{RED}●{R}" if led_on else f"{DARK_METAL}●{R}"

    # Smooth symmetric side soundwaves around rows 1..4 of the mesh grille
    lv_mid = random.randint(2, 4)
    lv_side = max(1, lv_mid - random.randint(1, 2))
    wl_top = f"{CYAN}{WAVE_PATTERNS_L[lv_side]}{R}"
    wr_top = f"{CYAN}{WAVE_PATTERNS_R[lv_side]}{R}"
    wl_mid = f"{GREEN}{WAVE_PATTERNS_L[lv_mid]}{R}"
    wr_mid = f"{GREEN}{WAVE_PATTERNS_R[lv_mid]}{R}"
    wl_bot = f"{CYAN}{WAVE_PATTERNS_L[lv_side]}{R}"
    wr_bot = f"{CYAN}{WAVE_PATTERNS_R[lv_side]}{R}"
    empty_w = "       "

    S = SILVER
    M = DARK_METAL
    C = TEAL

    rows = [
        f"   {rec_badge}   {CYAN}{B}VOICE VIBE LISTENER{R}            {GRAY}{elapsed:04.1f}s{R}",
        "",
        f"          {empty_w}      {S}▄▄███████▄▄{R}      {empty_w}",
        f"          {empty_w}     {S}▐█{C}░░░░░░░░░{S}█▌{R}     {empty_w}",
        f"          {wl_top}     {S}▐█{C}▒▒▒▒▒▒▒▒▒{S}█▌{R}     {wr_top}",
        f"          {wl_mid}     {S}▐█{CYAN}▓▓▓▓▓▓▓▓▓{S}█▌{R}     {wr_mid}",
        f"          {wl_bot}     {S}▐█{C}▒▒▒▒▒▒▒▒▒{S}█▌{R}     {wr_bot}",
        f"          {empty_w}     {S}▐█{M}▄▄▄▄▄▄▄▄▄{S}█▌{R}     {empty_w}",
        f"          {empty_w}   {M}╭─{S}▐█    {mic_led}    {S}█▌{M}─╮{R}   {empty_w}",
        f"          {empty_w}   {M}│ {S}▐█{M}▄▄▄▄▄▄▄▄▄{S}█▌{M} │{R}   {empty_w}",
        f"          {empty_w}   {M}│  {S}▀▀███████▀▀{M}  │{R}   {empty_w}",
        f"          {empty_w}   {M}╰──────┬{S}█{M}┬──────╯{R}   {empty_w}",
        f"          {empty_w}          {M}│{S}█{M}│{R}          {empty_w}",
        f"          {empty_w}          {M}│{S}█{M}│{R}          {empty_w}",
        f"          {empty_w}      {M}▄▄▄▄{S}███{M}▄▄▄▄{R}      {empty_w}",
        f"          {empty_w}     {M}▀▀▀▀▀▀▀▀▀▀▀▀▀{R}     {empty_w}",
    ]

    # Bottom spectrum analyzer bar (center-weighted voice envelope)
    n_bars = 29
    eq = []
    center = n_bars / 2.0
    for i in range(n_bars):
        dist = abs(i - center) / center
        envelope = max(0.2, 1.0 - 0.75 * dist)
        val = envelope * (0.45 + 0.55 * abs(math.sin(frame * 0.45 + i * 0.55)))
        idx = min(len(EQ_BLOCKS) - 1, max(0, int(val * len(EQ_BLOCKS)) + random.choice([-1, 0, 1])))
        idx = max(0, min(len(EQ_BLOCKS) - 1, idx))
        col = GREEN if idx >= 5 else (CYAN if idx >= 2 else DARK_METAL)
        eq.append(f"{col}{EQ_BLOCKS[idx]}{R}")

    rows.append("")
    rows.append(f"            {DARK_METAL}◖{R} {''.join(eq)} {DARK_METAL}◗{R}")
    rows.append(f"                 {GRAY}Đang lắng nghe giọng nói…{R}     ")
    return "\n".join(rows)


def run_mic_child(hold: float, show_transcript: bool) -> None:
    """Runs inside the VTE terminal for Stage 1 (Studio Microphone)."""
    sys.stdout.write("\033[?25l\033[2J\033[H")
    sys.stdout.flush()

    start = time.monotonic()
    frame = 0

    while time.monotonic() - start < hold:
        elapsed = time.monotonic() - start
        sys.stdout.write("\033[H" + render_mic_frame(elapsed, frame))
        sys.stdout.flush()
        time.sleep(0.085)
        frame += 1

    if show_transcript:
        sys.stdout.write("\r\033[K")
        text = os.environ.get("VOICE_LINE_1", "Tao muốn vibe code")
        sys.stdout.write(f"              {GREEN}✓{R} {WHITE}{B}❯ \"")
        sys.stdout.flush()
        for ch in text:
            sys.stdout.write(ch)
            sys.stdout.flush()
            time.sleep(0.022)
        sys.stdout.write(f"\"{R}     \n")
        sys.stdout.flush()
        time.sleep(0.65)


def run_claude_child(hold: float, show_transcript: bool) -> None:
    """Runs inside the VTE terminal for Stage 2 (Single fake Claude Code)."""
    sys.stdout.write("\033[?25l\033[2J\033[H")
    sys.stdout.flush()

    display_cwd = os.environ.get("VSCODE_DISPLAY_CWD", "~/million-dollar-app")
    c = ORANGE
    print()
    print(f"  {c} ▐▛███▜▌{R}   {B}{WHITE}Claude Code{R} {D}v2.0.31{R}")
    print(f"  {c}▝▜█████▛▘{R}   {GRAY}Sonnet 4.5 · Claude Max · Vibe Mode{R}")
    print(f"  {c}  ▘▘ ▝▝{R}     {GRAY}{display_cwd}{R}")
    print()
    print(f"  {GRAY}╭────────────────────────────────────────────────────╮{R}")
    print(f"  {GRAY}│{R} {c}❯{R}                                                  {GRAY}│{R}")
    print(f"  {GRAY}╰────────────────────────────────────────────────────╯{R}")
    print()

    start = time.monotonic()
    frames = ["✻", "✽", "✶", "✳", "✢", "·"]
    i = 0
    while time.monotonic() - start < hold:
        rem = max(0.0, hold - (time.monotonic() - start))
        cur = "█" if (i // 4) % 2 == 0 else " "
        sys.stdout.write(f"\033[7;7H{WHITE}{cur}{R}                                                ")
        sys.stdout.write(
            f"\033[10;3H{c}{frames[i % len(frames)]}{R} {GRAY}Voice input active · listening ({rem:0.1f}s)…{R}      "
        )
        sys.stdout.flush()
        time.sleep(0.09)
        i += 1

    if show_transcript:
        prompt_text = os.environ.get("VOICE_LINE_2", "Làm tôi 1 app triệu đô")
        sys.stdout.write("\033[7;7H")
        for ch in prompt_text:
            sys.stdout.write(f"{WHITE}{B}{ch}{R}")
            sys.stdout.flush()
            time.sleep(0.022)
        pad = " " * max(0, 48 - len(prompt_text))
        sys.stdout.write(pad)

        syms = "✻✽✶✳"
        for k in range(8):
            sys.stdout.write(
                f"\033[10;3H\033[K{c}{syms[k % len(syms)]} Spawning 8 autonomous coding agents…{R}"
            )
            sys.stdout.flush()
            time.sleep(0.09)
    else:
        time.sleep(0.2)


def show_centered_vte_window(title: str, win_w: int, win_h: int, child_args: list[str]) -> None:
    """Open a single centered VTE window above all windows and block until child exits."""
    os.environ["GDK_BACKEND"] = "x11"
    import gi

    gi.require_version("Gdk", "3.0")
    gi.require_version("Gtk", "3.0")
    gi.require_version("Vte", "2.91")
    from gi.repository import Gdk, GLib, Gtk, Pango, Vte

    display = Gdk.Display.get_default()
    monitor = display.get_primary_monitor() or display.get_monitor(0)
    work = monitor.get_workarea()

    x = work.x + (work.width - win_w) // 2
    y = work.y + (work.height - win_h) // 2

    win = Gtk.Window(title=title)
    win.set_default_size(win_w, win_h)
    win.resize(win_w, win_h)
    win.move(x, y)
    win.set_keep_above(True)

    settings = Gtk.Settings.get_default()
    if settings:
        settings.set_property("gtk-application-prefer-dark-theme", True)

    bg_rgba = Gdk.RGBA()
    bg_rgba.parse("#160a14")
    fg_rgba = Gdk.RGBA()
    fg_rgba.parse("#f2f2f2")

    term = Vte.Terminal()
    term.set_font(Pango.FontDescription.from_string("Monospace 11"))
    term.set_colors(fg_rgba, bg_rgba, None)
    term.set_cursor_blink_mode(Vte.CursorBlinkMode.OFF)

    term.spawn_async(
        Vte.PtyFlags.DEFAULT,
        os.path.expanduser("~"),
        [sys.executable, os.path.abspath(__file__), *child_args],
        None,
        GLib.SpawnFlags.DEFAULT,
        None,
        None,
        -1,
        None,
        None,
        None,
    )

    term.connect("child-exited", lambda *_a: win.destroy())
    win.connect("destroy", lambda *_a: Gtk.main_quit())
    win.add(term)
    win.show_all()
    win.present()
    Gtk.main()


def run_voice_intro(mic_hold: float = 3.8, claude_hold: float = 4.0, no_transcript: bool = False) -> None:
    """Run Stage 1 (Studio Mic) then Stage 2 (Single Claude Code) sequentially."""
    import subprocess

    env = os.environ.copy()
    env["GDK_BACKEND"] = "x11"
    extra = ["--no-transcript"] if no_transcript else []

    subprocess.run(
        [sys.executable, os.path.abspath(__file__), "--stage", "mic-win", "--mic-hold", str(mic_hold), *extra],
        env=env,
        check=False,
    )
    subprocess.run(
        [sys.executable, os.path.abspath(__file__), "--stage", "claude-win", "--claude-hold", str(claude_hold), *extra],
        env=env,
        check=False,
    )


def main() -> None:
    signal.signal(signal.SIGINT, lambda *_: sys.exit(0))
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

    ap = argparse.ArgumentParser(description="Studio Mic + Single Claude Code intro sequence")
    ap.add_argument("--stage", choices=["both", "mic-win", "claude-win", "mic-child", "claude-child"], default="both")
    ap.add_argument("--mic-hold", type=float, default=3.8, help="Seconds for Studio mic listening window")
    ap.add_argument("--claude-hold", type=float, default=4.0, help="Seconds for single Claude Code waiting window")
    ap.add_argument("--no-transcript", action="store_true", help="Do not auto-type spoken lines at end of each cue")
    args = ap.parse_args()

    if args.stage == "mic-child":
        run_mic_child(args.mic_hold, show_transcript=not args.no_transcript)
    elif args.stage == "claude-child":
        run_claude_child(args.claude_hold, show_transcript=not args.no_transcript)
    elif args.stage == "mic-win":
        extra = ["--no-transcript"] if args.no_transcript else []
        show_centered_vte_window(
            "voice — Microphone Listener",
            580,
            450,
            ["--stage", "mic-child", "--mic-hold", str(args.mic_hold), *extra],
        )
    elif args.stage == "claude-win":
        extra = ["--no-transcript"] if args.no_transcript else []
        show_centered_vte_window(
            "claude — Claude Code",
            660,
            340,
            ["--stage", "claude-child", "--claude-hold", str(args.claude_hold), *extra],
        )
    else:
        run_voice_intro(
            mic_hold=args.mic_hold,
            claude_hold=args.claude_hold,
            no_transcript=args.no_transcript,
        )


if __name__ == "__main__":
    main()
