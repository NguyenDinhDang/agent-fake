# agent-fake

Clap-triggered cinematic **vibe coding** demo pipeline on Ubuntu Linux (GNOME + PipeWire + GTK/VTE), built with **zero third-party pip packages** (100% Python standard library + system GTK/VTE & PipeWire).

## Storyboard Flow

1. **Hand Clap Detection** (`clap_trigger.py`): Listens via `pw-record` using 8ms high-pass transient onset windows (immune to mic DC offset and background hum).
2. **YouTube Auto-Search & Play** (`youtube_player.py`): Opens Chromium/Chrome/Cốc Cốc via raw stdlib Chrome DevTools Protocol (CDP), clicks the YouTube search bar, types your song query character-by-character, presses Enter, and clicks the top video to play music.
3. **VS Code Scene**: Opens VS Code on your target project for a configurable duration (`VSCODE_HOLD`).
4. **Voice Vibe Intro** (`voice_intro.py`):
   - Centered **Studio Microphone** terminal with live animated soundwaves and 29-band equalizer.
   - Centered **Claude Code** voice prompt window before spawning the multi-agent swarm.
5. **8-Agent Auto-Tiled Swarm** (`terminal_grid.py` + `agent_stream.py`): Automatically tiles 8 non-overlapping VTE terminal windows across the screen running realistic continuous Claude Code tool-call loops (`Read`, `Search`, `Update` with colored diffs, `Bash` test runs).

## Requirements (Ubuntu / Debian)

- Python 3.10+
- PipeWire (`pw-record`)
- PyGObject with GTK 3 & VTE 2.91 (`python3-gi`, `gir1.2-gtk-3.0`, `gir1.2-vte-2.91`)
- Chromium-based browser (`google-chrome`, `chromium`, or `coccoc-browser`)
- VS Code (`code`, optional — disable with `--no-vscode`)

## Setup

Copy `.env.example` to `.env` (ignored by git) and put your local paths or preferences there:

```bash
cp .env.example .env
```

## Usage

Run the full pipeline once (waits 4s for mic calibration, then triggers on clap):

```bash
python3 clap_trigger.py --once
```

Test the entire visual sequence immediately without clapping:

```bash
python3 clap_trigger.py --test
```

Preview individual stages:

```bash
# Studio microphone window only
python3 voice_intro.py --stage mic-win

# 8-window tiled agent swarm only
python3 terminal_grid.py
```

Stop all spawned terminal windows:

```bash
pkill -f "[t]erminal_grid.py"; pkill -f "[v]oice_intro.py"
```
