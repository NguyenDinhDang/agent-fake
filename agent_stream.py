#!/usr/bin/env python3
"""Endless, realistic coding-agent session (Claude Code / Codex / Antigravity / Copilot / opencode look-alikes)."""

from __future__ import annotations

import argparse
import random
import re
import shutil
import signal
import sys
import time

R = "\033[0m"
B = "\033[1m"
D = "\033[2m"


def fg(n: int) -> str:
    return f"\033[38;5;{n}m"


def bg(n: int) -> str:
    return f"\033[48;5;{n}m"


GRAY, WHITE, RED, GREEN, YELLOW = fg(245), fg(255), fg(203), fg(114), fg(221)
ANSI = re.compile(r"\033\[[0-9;?]*[A-Za-z]")


def width() -> int:
    return max(30, shutil.get_terminal_size((60, 24)).columns)


def vlen(s: str) -> int:
    return len(ANSI.sub("", s))


def clip(s: str, w: int) -> str:
    out, n, i = [], 0, 0
    while i < len(s):
        m = ANSI.match(s, i)
        if m:
            out.append(m.group())
            i = m.end()
            continue
        if n >= w:
            break
        out.append(s[i])
        n += 1
        i += 1
    return "".join(out) + R


def pad(s: str, w: int) -> str:
    return s + " " * max(0, w - vlen(s))


# --------------------------------------------------------------------------- #
# Task themes (what each "agent" is working on)
# --------------------------------------------------------------------------- #
THEMES = [
    dict(cwd="~/app", task="Fix race condition in the worker queue",
         files=["src/queue/worker.ts", "src/api/jobs.ts", "src/queue/mutex.ts", "tests/worker.test.ts"],
         greps=[("dispatchJob", "src", ["src/queue/worker.ts:44: const job = this.pending.pop()", "src/api/jobs.ts:19: await queue.dispatchJob(payload)"]),
                ("pending\\.", "src/queue", ["src/queue/worker.ts:31: this.pending.push(job)", "src/queue/worker.ts:44: this.pending.pop()"])],
         edits=[("const job = this.pending.pop()", "const job = await this.mutex.runExclusive(() => this.pending.shift())"),
                ("if (!job) return", "if (!job) return this.idle()"),
                ("await sleep(50)", "await sleep(backoff(attempt))")],
         tests=[("npm test -- worker.test.ts", ["PASS tests/worker.test.ts", "  ✓ keeps FIFO order with 50 producers (112 ms)", "  ✓ drains pending jobs on shutdown (48 ms)", "Tests: 12 passed, 12 total"]),
                ("npx tsc --noEmit", ["Found 0 errors. Watching for file changes."])],
         notes=["The pop() on the shared array isn't guarded, so two workers can claim one job.", "I'll serialize access to the pending list with a mutex.", "Now let me confirm nothing else mutates the queue."]),
    dict(cwd="~/services/auth", task="Audit JWT middleware and fix token expiry check",
         files=["src/middleware/jwt.ts", "src/auth/session.ts", "src/errors.ts", "tests/auth.spec.ts"],
         greps=[("verifyToken", "src", ["src/middleware/jwt.ts:22: export function verifyToken(raw)", "src/auth/session.ts:58: verifyToken(cookie.value)"]),
                ("exp", "src/middleware", ["src/middleware/jwt.ts:37: if (decoded.exp < Date.now())"])],
         edits=[("if (decoded.exp < Date.now())", "if (decoded.exp * 1000 <= Date.now())"),
                ("throw new Error('expired')", "throw new AuthError('TOKEN_EXPIRED')"),
                ("maxAge: 3600", "maxAge: 60 * 60 * 24")],
         tests=[("npx vitest run tests/auth.spec.ts", ["✓ rejects expired JWT (8ms)", "✓ refreshes a valid session (14ms)", "Test Files  1 passed (1)", "     Tests  9 passed (9)"]),
                ("npm run lint", ["✔ No ESLint warnings or errors"])],
         notes=["exp is in seconds but Date.now() is in milliseconds - tokens never expire.", "Let me look at how sessions consume this helper.", "I'll patch the comparison and tighten the error type."]),
    dict(cwd="~/backend", task="Speed up the SQLite batch insert in indexer.py",
         files=["indexer.py", "db/pool.py", "tests/test_indexer.py", "config/settings.py"],
         greps=[("commit()", ".", ["indexer.py:67: conn.commit()", "db/pool.py:23: self.conn.commit()"]),
                ("executemany", ".", ["db/pool.py:41: cur.executemany(sql, rows)"])],
         edits=[("for r in rows: cur.execute(SQL, r); conn.commit()", "with conn: cur.executemany(SQL, rows)"),
                ("PRAGMA journal_mode=DELETE", "PRAGMA journal_mode=WAL"),
                ("BATCH_SIZE = 100", "BATCH_SIZE = 5000")],
         tests=[("pytest tests/test_indexer.py -q", ["..................", "18 passed in 0.34s"]),
                ("python bench/insert.py", ["rows=200000 elapsed=4.7s throughput=42.5k rows/s"])],
         notes=["A commit per row is the bottleneck - each one forces an fsync.", "Batching inside a single transaction should fix it.", "Let me benchmark before and after."]),
    dict(cwd="~/infra", task="Shrink the multi-stage Dockerfile and validate compose",
         files=["Dockerfile", "docker-compose.yml", ".dockerignore", "scripts/entrypoint.sh"],
         greps=[("FROM", ".", ["Dockerfile:1: FROM node:22 AS build", "Dockerfile:14: FROM node:22 AS runner"]),
                ("COPY", ".", ["Dockerfile:9: COPY . .", "Dockerfile:18: COPY --from=build /app/dist ./dist"])],
         edits=[("FROM node:22 AS runner", "FROM node:22-alpine AS runner"),
                ("COPY . .", "COPY package*.json ./\nRUN npm ci --omit=dev"),
                ("node_modules", "node_modules\n.git\ncoverage")],
         tests=[("docker compose config --quiet", ["(no output) manifest valid"]),
                ("docker build -t app:slim .", ["[+] Building 38.2s (14/14) FINISHED", " => exporting to image", "Image size: 1.12GB -> 214MB"])],
         notes=["The runner stage still ships the whole build toolchain.", "Switching to alpine and a clean npm ci should cut most of the size.", "Validating the compose file afterwards."]),
    dict(cwd="~/web/dashboard", task="Fix hydration mismatch in TelemetryChart",
         files=["src/components/TelemetryChart.tsx", "src/hooks/useNow.ts", "src/app/page.tsx", "src/lib/format.ts"],
         greps=[("Date.now", "src", ["src/components/TelemetryChart.tsx:28: const ts = Date.now()", "src/hooks/useNow.ts:6: return Date.now()"]),
                ("useEffect", "src/components", ["src/components/TelemetryChart.tsx:12: useEffect(() => {"])],
         edits=[("const ts = Date.now()", "const [ts, setTs] = useState(0)"),
                ("return <canvas ref={ref} />", "return mounted ? <canvas ref={ref} /> : null"),
                ("export default function Chart(", "export default memo(function Chart(")],
         tests=[("npx tsc --noEmit", ["Found 0 errors."]),
                ("npm run build", ["▲ Next.js 15.1", "✓ Compiled successfully", "✓ Generating static pages (7/7)"])],
         notes=["The server renders one timestamp and the client another - classic hydration mismatch.", "I'll defer the time-dependent output until after mount.", "Let me rebuild to make sure the warning is gone."]),
    dict(cwd="~/realtime", task="Trace the websocket reconnect flow end to end",
         files=["src/ws/client.ts", "src/ws/gateway.ts", "src/ws/backoff.ts", "src/session/resume.ts"],
         greps=[("reconnect", "src", ["src/ws/client.ts:81: scheduleReconnect(attempt)", "src/ws/gateway.ts:112: handleResume(sessionId)"]),
                ("backoff", "src", ["src/ws/backoff.ts:5: export function backoff(n)"])],
         edits=[("const delay = 1000 * attempt", "const delay = Math.min(30000, 2 ** attempt * 250) + jitter()"),
                ("this.socket.close()", "this.socket.close(1000, 'client-reset')"),
                ("resumeWindow: 5000", "resumeWindow: 30000")],
         tests=[("npm test -- ws", ["PASS src/ws/client.test.ts", "PASS src/ws/gateway.test.ts", "Tests: 21 passed, 21 total"]),
                ("node scripts/chaos.js --drops 25", ["25/25 clients resumed within 2.1s"])],
         notes=["Client backoff and the gateway resume window disagree - sessions expire mid-retry.", "Reading the gateway side next.", "Findings are consistent; I'll apply a small fix."]),
    dict(cwd="~/api/payments", task="Add idempotency-key validation to /v1/checkout",
         files=["src/routes/checkout.ts", "src/lib/idempotency.ts", "src/db/schema.ts", "tests/checkout.test.ts"],
         greps=[("Idempotency", "src", ["src/lib/idempotency.ts:3: export async function claimKey(key)"]),
                ("POST", "src/routes", ["src/routes/checkout.ts:14: export async function POST(req)"])],
         edits=[("const body = await req.json()", "const key = req.headers.get('Idempotency-Key')\n  if (!key) return json({ error: 'Missing key' }, 400)"),
                ("await charge(body)", "await claimKey(key, () => charge(body))"),
                ("status: 200", "status: replayed ? 200 : 201")],
         tests=[("bun test tests/checkout.test.ts", ["✓ deduplicates concurrent POST /v1/checkout (21ms)", "✓ rejects requests without a key (3ms)", " 6 pass, 0 fail"]),
                ("bunx tsc --noEmit", ["(no errors)"])],
         notes=["Retries from the mobile client are double-charging customers.", "I'll require the header and store the first response per key.", "Running the checkout tests."]),
    dict(cwd="~/core/engine", task="Fix clippy warnings and run cargo test",
         files=["src/engine.rs", "src/scheduler.rs", "src/config.rs", "tests/integration.rs"],
         greps=[("clone()", "src", ["src/engine.rs:142: let cfg = self.config.clone();", "src/scheduler.rs:77: tasks.clone()"]),
                ("unwrap()", "src", ["src/config.rs:31: .unwrap()"])],
         edits=[("let cfg = self.config.clone();", "let cfg = &self.config;"),
                ("tasks.clone()", "tasks.iter().cloned()"),
                (".unwrap()", ".context(\"missing engine.toml\")?")],
         tests=[("cargo clippy --all-targets", ["    Checking engine v0.9.2", "    Finished dev profile in 3.41s"]),
                ("cargo test --quiet", ["running 34 tests", "..................................", "test result: ok. 34 passed; 0 failed"])],
         notes=["Most warnings are redundant clones on hot paths.", "Switching to borrows where lifetimes allow.", "Re-running clippy and the full suite."]),
]

KINDS = ["claude"] * 8
MODELS = [
    "Opus 4.5 · Claude Max",
    "Sonnet 4.5 · Claude Max",
    "Sonnet 4.5 · Claude Max",
    "Sonnet 4.5 · Claude Max",
    "Sonnet 4.5 · Claude Max",
    "Opus 4.5 · Claude Max",
    "Sonnet 4.5 · Claude Max",
    "Opus 4.5 · Claude Max",
]
VERBS = ["Pondering", "Cogitating", "Churning", "Noodling", "Herding", "Tinkering", "Spelunking", "Percolating"]


# --------------------------------------------------------------------------- #
# Base agent
# --------------------------------------------------------------------------- #
class Base:
    color = fg(75)

    def __init__(self, th: dict, model_label: str = "Sonnet 4.5 · Claude Max") -> None:
        self.th = th
        self.model_label = model_label
        self.t0 = time.time()
        self.tokens = random.randint(900, 4000)
        self._last_note = ""

    # output helpers
    def p(self, line: str = "", delay: float = 0.04) -> None:
        sys.stdout.write("\r\033[K" + clip(line, width() - 1) + "\n")
        sys.stdout.flush()
        time.sleep(delay)

    def typed(self, prefix: str, text: str, delay: float = 0.014) -> None:
        sys.stdout.write("\r\033[K" + prefix)
        for ch in text[: width() - vlen(prefix) - 2]:
            sys.stdout.write(ch)
            sys.stdout.flush()
            time.sleep(delay)
        sys.stdout.write(R + "\n")
        sys.stdout.flush()

    def spinner_line(self, frame: int, elapsed: float) -> str:
        return f"{self.color}⠋{R} Working… ({elapsed:.0f}s)"

    def status(self, secs: float) -> None:
        start = time.time()
        i = 0
        while time.time() - start < secs:
            self.tokens += random.randint(3, 25)
            line = self.spinner_line(i, time.time() - start)
            sys.stdout.write("\r\033[K" + clip(line, width() - 1))
            sys.stdout.flush()
            time.sleep(0.1)
            i += 1
        sys.stdout.write("\r\033[K")
        sys.stdout.flush()

    # actions (overridden)
    def header(self) -> None: ...
    def note(self, text: str) -> None: self.p(f"{WHITE}{text}{R}")
    def read(self, f: str, n: int) -> None: ...
    def grep(self, pat: str, path: str, hits: list[str]) -> None: ...
    def edit(self, f: str, ln: int, old: str, new: str) -> None: ...
    def run(self, cmd: str, out: list[str]) -> None: ...

    def diff_lines(self, ln: int, old: str, new: str, gutter: str = "") -> None:
        for k, o in enumerate(old.split("\n")):
            self.p(f"{gutter}{bg(52)}{RED}{ln + k:>4} - {o}{R}", 0.03)
        for k, n_ in enumerate(new.split("\n")):
            self.p(f"{gutter}{bg(22)}{GREEN}{ln + k:>4} + {n_}{R}", 0.03)

    def work(self) -> None:
        th = self.th
        self.header()
        self.typed(self.prompt_prefix(), th["task"])
        self.p()
        while True:
            self.status(random.uniform(1.0, 2.6))
            if random.random() < 0.45:
                choices = [n for n in th["notes"] if n != self._last_note] or th["notes"]
                picked = random.choice(choices)
                self._last_note = picked
                self.note(picked)
                self.p()
            r = random.random()
            if r < 0.28:
                self.read(random.choice(th["files"]), random.randint(24, 240))
            elif r < 0.50:
                pat, path, hits = random.choice(th["greps"])
                self.grep(pat, path, hits)
            elif r < 0.75:
                old, new = random.choice(th["edits"])
                self.edit(random.choice(th["files"]), random.randint(12, 160), old, new)
            else:
                cmd, out = random.choice(th["tests"])
                self.run(cmd, out)
            self.p()

    def prompt_prefix(self) -> str:
        return f"{GRAY}> {R}{WHITE}"


def box(lines: list[str], color: str, w: int) -> list[str]:
    w = min(w, width() - 2)
    out = [f"{color}╭{'─' * (w - 2)}╮{R}"]
    for l in lines:
        out.append(f"{color}│{R} {pad(clip(l, w - 4), w - 4)} {color}│{R}")
    out.append(f"{color}╰{'─' * (w - 2)}╯{R}")
    return out


# --------------------------------------------------------------------------- #
# Claude Code
# --------------------------------------------------------------------------- #
class Claude(Base):
    color = fg(173)
    syms = "✻✽✶✳✢·"

    def header(self) -> None:
        c = self.color
        self.p(f"{c} ▐▛███▜▌{R}  {B}Claude Code{R} {D}v2.0.31{R}", 0.02)
        self.p(f"{c}▝▜█████▛▘{R}  {GRAY}{self.model_label}{R}", 0.02)
        self.p(f"{c}  ▘▘ ▝▝{R}    {GRAY}{self.th['cwd']}{R}", 0.02)
        self.p()

    def prompt_prefix(self) -> str:
        return f"{GRAY}> {R}{WHITE}"

    def spinner_line(self, frame: int, elapsed: float) -> str:
        sym = self.syms[frame // 3 % len(self.syms)]
        return f"{self.color}{sym} {self.verb}…{R} {GRAY}({elapsed:.0f}s · ↑ {self.tokens / 1000:.1f}k tokens · esc to interrupt){R}"

    def status(self, secs: float) -> None:
        self.verb = random.choice(VERBS)
        super().status(secs)

    def note(self, text: str) -> None:
        self.p(f"{WHITE}● {text}{R}")

    def read(self, f: str, n: int) -> None:
        self.p(f"{WHITE}●{R} {B}Read{R}({f})")
        self.p(f"  {GRAY}⎿  Read {n} lines (ctrl+r to expand){R}")

    def grep(self, pat: str, path: str, hits: list[str]) -> None:
        self.p(f"{WHITE}●{R} {B}Search{R}(pattern: \"{pat}\", path: \"{path}\")")
        self.p(f"  {GRAY}⎿  Found {len(hits)} lines (ctrl+r to expand){R}")

    def edit(self, f: str, ln: int, old: str, new: str) -> None:
        self.p(f"{WHITE}●{R} {B}Update{R}({f})")
        self.p(f"  {GRAY}⎿  Updated {f} with 1 addition and 1 removal{R}")
        self.diff_lines(ln, old, new, "     ")

    def run(self, cmd: str, out: list[str]) -> None:
        self.p(f"{WHITE}●{R} {B}Bash{R}({cmd})")
        self.p(f"  {GRAY}⎿  {out[0]}{R}")
        for l in out[1:3]:
            self.p(f"     {GRAY}{l}{R}")
        if len(out) > 3:
            self.p(f"     {GRAY}… +{len(out) - 3} lines (ctrl+r to expand){R}")


# --------------------------------------------------------------------------- #
# OpenAI Codex
# --------------------------------------------------------------------------- #
class Codex(Base):
    color = fg(250)

    def header(self) -> None:
        for l in box([f"{B}>_ OpenAI Codex{R} {GRAY}(v0.46.0){R}", "", f"{GRAY}model:{R}     gpt-5-codex high", f"{GRAY}directory:{R} {self.th['cwd']}"], GRAY, 46):
            self.p(l, 0.02)
        self.p()

    def prompt_prefix(self) -> str:
        return f"{B}{fg(111)}› {R}{WHITE}"

    def spinner_line(self, frame: int, elapsed: float) -> str:
        dot = "•" if frame % 6 < 3 else "◦"
        return f"{fg(111)}{dot}{R} {B}Working{R} {GRAY}({elapsed:.0f}s • esc to interrupt){R}"

    def note(self, text: str) -> None:
        self.p(f"{fg(111)}•{R} {text}")

    def read(self, f: str, n: int) -> None:
        self.p(f"{fg(111)}•{R} {B}Explored{R}")
        self.p(f"  {GRAY}└{R} Read {f}")

    def grep(self, pat: str, path: str, hits: list[str]) -> None:
        self.p(f"{fg(111)}•{R} {B}Explored{R}")
        self.p(f"  {GRAY}└{R} Search {pat} in {path}")

    def edit(self, f: str, ln: int, old: str, new: str) -> None:
        self.p(f"{fg(111)}•{R} {B}Edited{R} {f} {GREEN}(+1{R} {RED}-1){R}")
        self.diff_lines(ln, old, new, "  ")

    def run(self, cmd: str, out: list[str]) -> None:
        self.p(f"{fg(111)}•{R} {B}Ran{R} {cmd}")
        self.p(f"  {GRAY}└ {out[0]}{R}")
        for l in out[1:2]:
            self.p(f"    {GRAY}{l}{R}")
        if len(out) > 2:
            self.p(f"    {GRAY}… +{len(out) - 2} lines{R}")


# --------------------------------------------------------------------------- #
# Antigravity (agy)
# --------------------------------------------------------------------------- #
class Agy(Base):
    color = fg(81)
    brai = "✦✧✶✧✦✧✶·✦·"

    def header(self) -> None:
        c = self.color
        self.p(f"{c}{B}  ✦  Antigravity{R} {D}CLI v1.8{R}", 0.02)
        self.p(f"{GRAY}  model: Gemini 3 Pro · {self.th['cwd']}{R}", 0.02)
        self.p(f"{D}{'─' * min(46, width() - 2)}{R}", 0.02)

    def prompt_prefix(self) -> str:
        return f"{self.color}❯ {R}{WHITE}"

    def spinner_line(self, frame: int, elapsed: float) -> str:
        return f"{self.color}{self.brai[frame % 10]}{R} {GRAY}Thinking… ({elapsed:.0f}s){R}"

    def note(self, text: str) -> None:
        self.p(f"{WHITE}{text}{R}")

    def read(self, f: str, n: int) -> None:
        self.p(f"{self.color}●{R} {B}read_file{R} {GRAY}{f}{R}")
        self.p(f"  {GRAY}└ {n} lines{R}")

    def grep(self, pat: str, path: str, hits: list[str]) -> None:
        self.p(f"{self.color}●{R} {B}run_command{R} {GRAY}rg -n \"{pat}\" {path}{R}")
        for h in hits[:3]:
            self.p(f"  {GRAY}{h}{R}")

    def edit(self, f: str, ln: int, old: str, new: str) -> None:
        self.p(f"{self.color}●{R} {B}edit_file{R} {GRAY}{f}{R}")
        self.diff_lines(ln, old, new, "  ")

    def run(self, cmd: str, out: list[str]) -> None:
        self.p(f"{self.color}●{R} {B}run_command{R} {GRAY}{cmd}{R}")
        for l in out[:3]:
            self.p(f"  {GRAY}{l}{R}")


# --------------------------------------------------------------------------- #
# GitHub Copilot CLI
# --------------------------------------------------------------------------- #
class Copilot(Base):
    color = fg(141)
    ph = "◐◓◑◒"

    def header(self) -> None:
        for l in box([f"{B}GitHub Copilot{R} {GRAY}v0.0.350{R}", f"{GRAY}Describe a task to get started.{R}", f"{GRAY}cwd: {self.th['cwd']}{R}"], self.color, 46):
            self.p(l, 0.02)
        self.p()

    def prompt_prefix(self) -> str:
        return f"{self.color}> {R}{WHITE}"

    def spinner_line(self, frame: int, elapsed: float) -> str:
        return f"{self.color}{self.ph[frame // 2 % 4]}{R} {GRAY}Thinking ({elapsed:.0f}s · esc to cancel){R}"

    def note(self, text: str) -> None:
        self.p(f"{self.color}●{R} {text}")

    def read(self, f: str, n: int) -> None:
        self.p(f"{GREEN}●{R} Read {f}")
        self.p(f"  {GRAY}└ {n} lines read{R}")

    def grep(self, pat: str, path: str, hits: list[str]) -> None:
        self.p(f"{GREEN}●{R} Search ({pat}) in {path}")
        self.p(f"  {GRAY}└ {len(hits)} matches found{R}")

    def edit(self, f: str, ln: int, old: str, new: str) -> None:
        self.p(f"{GREEN}●{R} Edit {f}")
        self.diff_lines(ln, old, new, "  ")

    def run(self, cmd: str, out: list[str]) -> None:
        self.p(f"{GREEN}●{R} Run shell command")
        self.p(f"  {GRAY}$ {cmd}{R}")
        self.p(f"  {GRAY}└ {len(out)} lines… {out[-1]}{R}")


# --------------------------------------------------------------------------- #
# opencode
# --------------------------------------------------------------------------- #
class Opencode(Base):
    color = fg(214)

    def header(self) -> None:
        self.p(f"{B}{WHITE}█▀▀█ █▀▀█ █▀▀ █▀▀▄{R}{B}{fg(244)} █▀▀ █▀▀█ █▀▀▄ █▀▀{R}", 0.02)
        self.p(f"{B}{WHITE}█░░█ █░░█ █▀▀ █░░█{R}{B}{fg(244)} █░░ █░░█ █░░█ █▀▀{R}", 0.02)
        self.p(f"{B}{WHITE}▀▀▀▀ █▀▀▀ ▀▀▀ ▀  ▀{R}{B}{fg(244)} ▀▀▀ ▀▀▀▀ ▀▀▀  ▀▀▀{R}", 0.02)
        self.p(f"{GRAY}{self.th['cwd']} · claude-sonnet-4.5{R}", 0.02)
        self.p()

    def prompt_prefix(self) -> str:
        return f"{self.color}┃ {R}{WHITE}"

    def spinner_line(self, frame: int, elapsed: float) -> str:
        pos = frame % 10
        pos = pos if pos < 6 else 10 - pos
        bar = "".join(f"{self.color}■{R}" if abs(k - pos) <= 1 else f"{D}⬝{R}" for k in range(6))
        return f"{bar} {GRAY}esc interrupt · {elapsed:.0f}s{R}"

    def read(self, f: str, n: int) -> None:
        self.p(f"{GRAY}→ Read {f}{R}")

    def grep(self, pat: str, path: str, hits: list[str]) -> None:
        self.p(f"{self.color}✱{R} {GRAY}Grep \"{pat}\" ({len(hits)} matches){R}")

    def edit(self, f: str, ln: int, old: str, new: str) -> None:
        self.p(f"{GRAY}← Edit {f}{R}")
        self.diff_lines(ln, old, new, "  ")

    def run(self, cmd: str, out: list[str]) -> None:
        self.p(f"{B}{WHITE}${R} {cmd}")
        for l in out[:3]:
            self.p(f"  {GRAY}{l}{R}")


CLASSES = {"agy": Agy, "claude": Claude, "codex": Codex, "copilot": Copilot, "opencode": Opencode}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", type=int, default=1)
    args = ap.parse_args()

    def bye(*_a: object) -> None:
        sys.stdout.write("\033[?25h" + R + "\n")
        sys.stdout.flush()
        sys.exit(0)

    signal.signal(signal.SIGINT, bye)
    signal.signal(signal.SIGTERM, bye)

    i = (args.id - 1) % len(KINDS)
    random.seed(time.time() + i * 7)
    agent = CLASSES[KINDS[i]](THEMES[i], MODELS[i % len(MODELS)])
    sys.stdout.write("\033[?25l\033[2J\033[H")
    time.sleep(random.uniform(0.0, 0.5))  # slight desync between windows
    agent.work()


if __name__ == "__main__":
    main()
