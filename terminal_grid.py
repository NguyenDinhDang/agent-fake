#!/usr/bin/env python3
"""Launch N VTE terminal windows arranged in a clean non-overlapping grid."""

from __future__ import annotations

import argparse
import math
import os
import signal
import sys

os.environ["GDK_BACKEND"] = "x11"

import gi  # noqa: E402

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")
from gi.repository import Gdk, GLib, Gtk, Pango, Vte  # noqa: E402

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
AGENT_SCRIPT = os.path.join(SCRIPT_DIR, "agent_stream.py")

TITLES = [
    "claude — Claude Code (~/app)",
    "claude — Claude Code (~/services/auth)",
    "claude — Claude Code (~/backend)",
    "claude — Claude Code (~/infra)",
    "claude — Claude Code (~/web/dashboard)",
    "claude — Claude Code (~/realtime)",
    "claude — Claude Code (~/api/payments)",
    "claude — Claude Code (~/core/engine)",
]


def hex_rgba(hex_str: str) -> Gdk.RGBA:
    rgba = Gdk.RGBA()
    rgba.parse(hex_str)
    return rgba


def main() -> None:
    parser = argparse.ArgumentParser(description="Open tiled AI agent terminals")
    parser.add_argument("--count", type=int, default=8, help="Number of windows (default: 8)")
    parser.add_argument("--cols-grid", type=int, default=4, help="Grid columns (default: 4)")
    parser.add_argument("--vscode-delay", type=float, default=0.0, help="Open VS Code N seconds after the grid (0 = off)")
    parser.add_argument("--vscode-folder", default=os.path.expanduser("~"), help="Folder VS Code opens")
    args = parser.parse_args()

    signal.signal(signal.SIGINT, lambda *_: Gtk.main_quit())
    signal.signal(signal.SIGTERM, lambda *_: Gtk.main_quit())

    display = Gdk.Display.get_default()
    monitor = display.get_primary_monitor() or display.get_monitor(0)
    workarea = monitor.get_workarea()

    count = max(1, args.count)
    grid_cols = min(args.cols_grid, count)
    grid_rows = math.ceil(count / grid_cols)

    gap = 4
    cell_w = (workarea.width - gap * (grid_cols + 1)) // grid_cols
    cell_h = (workarea.height - gap * (grid_rows + 1)) // grid_rows

    bg_color = hex_rgba("#24091b")
    fg_color = hex_rgba("#f2f2f2")
    font_desc = Pango.FontDescription.from_string("Monospace 9")

    windows: list[Gtk.Window] = []

    def on_child_exit(_term: Vte.Terminal, _status: int, win: Gtk.Window) -> None:
        win.destroy()

    def on_destroy(_win: Gtk.Window) -> None:
        if all(not w.get_visible() for w in windows):
            Gtk.main_quit()

    for i in range(count):
        col = i % grid_cols
        row = i // grid_cols
        x = workarea.x + gap + col * (cell_w + gap)
        y = workarea.y + gap + row * (cell_h + gap)

        win = Gtk.Window(title=TITLES[i % len(TITLES)])
        win.set_default_size(cell_w, cell_h)
        win.resize(cell_w, cell_h)
        win.move(x, y)

        # Dark headerbar aesthetic matching Ubuntu GNOME
        settings = Gtk.Settings.get_default()
        if settings:
            settings.set_property("gtk-application-prefer-dark-theme", True)

        term = Vte.Terminal()
        term.set_font(font_desc)
        term.set_colors(fg_color, bg_color, None)
        term.set_scrollback_lines(2000)
        term.set_cursor_blink_mode(Vte.CursorBlinkMode.OFF)

        term.spawn_async(
            Vte.PtyFlags.DEFAULT,
            os.path.expanduser("~"),
            [sys.executable, AGENT_SCRIPT, "--id", str(i + 1)],
            None,
            GLib.SpawnFlags.DEFAULT,
            None,
            None,
            -1,
            None,
            None,
            None,
        )

        term.connect("child-exited", on_child_exit, win)
        win.connect("destroy", on_destroy)
        win.add(term)
        windows.append(win)

    for w in windows:
        w.set_keep_above(True)
        w.show_all()
        w.present()

    def release_keep_above() -> bool:
        for w in windows:
            if w.get_visible():
                w.set_keep_above(False)
        return False

    GLib.timeout_add(1800, release_keep_above)

    if args.vscode_delay > 0:
        import subprocess

        def open_vscode() -> bool:
            subprocess.Popen(
                ["code", "--new-window", args.vscode_folder],
                env={k: v for k, v in os.environ.items() if k != "GDK_BACKEND"},
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
            )
            return False

        GLib.timeout_add(int(args.vscode_delay * 1000), open_vscode)

    Gtk.main()


if __name__ == "__main__":
    main()
