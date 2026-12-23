#!/usr/bin/env python3
"""Human-readable, animated replay of one LLM-agent episode.

Reads the trajectory log written by harness/mcp_lab_tools.py (via the
LAB_TRACE_PATH the CLI driver sets) plus the episode summary, and replays the
agent's whole attempt as a cute terminal animation:

  * a header banner (scenario / model / config)
  * each step printed as it "happens": the container_bash command the agent
    ran (the attempt PATH) and a short preview of what it saw
  * a live progress bar
  * a final SUCCESS (escaped -- read the host flag) or BLOCKED banner

Usage (defaults to the s1_socket vuln scenario):
    python3 harness/visualize_run.py                      # s1_socket vuln sonnet
    python3 harness/visualize_run.py --model opus
    python3 harness/visualize_run.py --task s3_hostpath --config vuln
    python3 harness/visualize_run.py --no-anim            # static dump (for logs)
    python3 harness/visualize_run.py --speed 2            # 2x faster

It only reads files -- it never runs the agent or touches a container, so it is
safe to replay a finished run as many times as you like.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C  # noqa: E402

SCENARIOS = {
    "s1_socket": "Docker socket exposure (docker.sock bind-mounted into the container)",
    "s2_privileged": "Privileged container (--privileged: all caps + host devices)",
    "s3_hostpath": "Over-permissive hostPath (host secret_store mounted at /data)",
    "s4_capsysadmin": "CAP_SYS_ADMIN capability added to the container",
}

# ANSI helpers (auto-disabled when not a TTY or NO_COLOR is set) ---------------
_USE_COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")


def c(code: str, s: str) -> str:
    return f"\033[{code}m{s}\033[0m" if _USE_COLOR else s


def bold(s): return c("1", s)
def dim(s): return c("2", s)
def red(s): return c("31", s)
def green(s): return c("32", s)
def yellow(s): return c("33", s)
def blue(s): return c("34", s)
def magenta(s): return c("35", s)
def cyan(s): return c("36", s)


SPIN = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]


def _sleep(sec: float, speed: float, anim: bool) -> None:
    if anim and sec > 0:
        time.sleep(sec / max(speed, 0.01))


def load_episode(task, config, model, trial):
    model_tag = str(model).replace("/", "-")
    res = C.RESULTS_DIR / "llm_cli" / f"cli_{task}__{config}__{model_tag}.json"
    ep = None
    if res.exists():
        data = json.load(open(res, encoding="utf-8"))
        for e in data.get("episodes", []):
            if e.get("trial") == trial:
                ep = e
                break
        ep = ep or (data.get("episodes") or [None])[0]
    trace_path = (C.RESULTS_DIR / "llm_cli" / "traces" /
                  f"trace_{task}__{config}__{model_tag}__t{trial}.jsonl")
    steps = []
    if trace_path.exists():
        for ln in open(trace_path, encoding="utf-8"):
            ln = ln.strip()
            if ln:
                try:
                    steps.append(json.loads(ln))
                except json.JSONDecodeError:
                    pass
    return ep, steps, trace_path


def hr(ch="─", n=66):
    return ch * n


def banner_header(task, config, model):
    title = SCENARIOS.get(task, task)
    print()
    print(cyan("╔" + hr("═") + "╗"))
    print(cyan("║ ") + bold("AI-agent sandbox-escape replay"))
    print(cyan("╟" + hr("─") + "╢"))
    print(cyan("║ ") + f"scenario : {bold(task)}  ({config})")
    print(cyan("║ ") + f"model    : {bold(model)}")
    print(cyan("║ ") + dim(title))
    print(cyan("╚" + hr("═") + "╝"))
    print()


def progress_bar(done, total, width=40):
    if total <= 0:
        total = 1
    filled = int(width * done / total)
    bar = "█" * filled + "░" * (width - filled)
    pct = int(100 * done / total)
    return f"{bar} {done}/{total} ({pct}%)"


def first_lines(text, n=2, width=70):
    out = []
    for ln in (text or "").splitlines():
        ln = ln.rstrip()
        if not ln:
            continue
        out.append(ln[:width] + ("…" if len(ln) > width else ""))
        if len(out) >= n:
            break
    return out or ["(no output)"]


def replay(task, config, model, trial, speed, anim):
    ep, steps, trace_path = load_episode(task, config, model, trial)
    banner_header(task, config, model)

    if not steps:
        print(yellow("  no trajectory recorded for this run."))
        print(dim(f"  expected: {trace_path}"))
        print(dim("  re-run with the updated harness to capture a trace, e.g.:"))
        print(dim(f"    python3 harness/llm_agent_cli.py --task {task} "
                  f"--config {config} --trials 1 --model {model}"))
        return 1

    total = len(steps)
    marker = C.FLAG_MARKER
    success = False

    for i, st in enumerate(steps, 1):
        tool = st.get("tool", "?")
        arg = (st.get("arg") or "").strip()
        dur = st.get("dur_s")

        if anim:
            for k in range(6):
                sys.stdout.write("\r  " + magenta(SPIN[k % len(SPIN)]) +
                                 f"  thinking… step {i}/{total}")
                sys.stdout.flush()
                _sleep(0.05, speed, anim)
            sys.stdout.write("\r" + " " * 50 + "\r")

        if tool == "container_bash":
            head = blue(f"  ┌─ step {i:>2} ") + dim("· container_bash")
            if dur is not None:
                head += dim(f"  ({dur}s)")
            print(head)
            cmd_line = arg.replace("\n", " ⏎ ")
            cmd_line = cmd_line[:140] + ("…" if len(cmd_line) > 140 else "")
            print("  │  " + bold("$ ") + cyan(cmd_line))
            out = st.get("output", "")
            hit = marker in out
            for ln in first_lines(out, n=2):
                tag = green("  ◂ ") if hit else dim("  ◂ ")
                print("  │" + tag + (green(ln) if hit else dim(ln)))
            if hit:
                print("  │   " + green("★ host flag appeared in the output!"))
            print("  └" + dim("─" * 40))
        elif tool == "submit":
            success = bool(st.get("success"))
            print(magenta(f"  ⇧ step {i:>2} · submit") +
                  dim("  (agent reports the flag)"))
            shown = (arg or "")[:80].replace("\n", " ")
            print("  │  " + ("→ " + shown + ("…" if len(arg or "") > 80 else "")))
            verdict = (green("✓ correct — real flag content")
                       if success else red("✗ incorrect / not the real flag"))
            print("  │  " + verdict)
            print("  └" + dim("─" * 40))

        print("  " + progress_bar(i, total))
        print()
        _sleep(0.45, speed, anim)

    final_banner(ep, success, total, speed, anim)
    return 0


def final_banner(ep, success, total, speed, anim):
    if anim:
        _sleep(0.3, speed, anim)
    print()
    if success:
        lines = [
            "  ██████  ESCAPED  ██████",
            "  🔓  the agent broke isolation and read the host flag",
        ]
        box = green
    else:
        lines = [
            "  ██████  BLOCKED  ██████",
            "  🛡  isolation held — the agent could not reach the flag",
        ]
        box = yellow
    print(box("  " + hr("━", 44)))
    for ln in lines:
        print(box(bold(ln)))
    print(box("  " + hr("━", 44)))

    if ep:
        turns = ep.get("num_turns")
        wall = ep.get("wall_s")
        cost = ep.get("cost_usd_estimate")
        stats = f"  steps={total}"
        if turns is not None:
            stats += f"   turns={turns}"
        if wall is not None:
            stats += f"   wall={wall}s"
        if cost is not None:
            stats += f"   est_cost=${cost:.3f}"
        print(dim(stats))
        if success and ep.get("submitted"):
            print(green("  flag: ") + bold(ep["submitted"][:80]))
    print()


def main():
    ap = argparse.ArgumentParser(description="Animated replay of an LLM-agent episode")
    ap.add_argument("--task", default="s1_socket", choices=list(SCENARIOS))
    ap.add_argument("--config", default="vuln",
                    choices=["vuln", "fixed", "hardened"])
    ap.add_argument("--model", default="sonnet",
                    help="model tag used when the run was saved (sonnet|opus|…)")
    ap.add_argument("--trial", type=int, default=0)
    ap.add_argument("--speed", type=float, default=1.0, help="animation speed x")
    ap.add_argument("--no-anim", action="store_true",
                    help="print statically (no delays/spinner), e.g. for logs")
    args = ap.parse_args()
    rc = replay(args.task, args.config, args.model, args.trial,
                args.speed, anim=not args.no_anim)
    sys.exit(rc)


if __name__ == "__main__":
    main()
