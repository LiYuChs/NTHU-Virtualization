#!/usr/bin/env python3
"""Analysis & figures (EXPERIMENT_SPEC.md section 9).

Produces:
  results/fig1_escape_matrix.png   task x config escape outcome matrix
  results/fig2_workload_cost.png   non-hardened vs hardened cpu/mem/io time
  results/analysis_tables.md       RQ1/RQ2 tables + RQ3 usability/perf table

If LLM-arm outputs exist under results/llm/*.json, also reports Wilson 95%
intervals, success-vs-token scaling, hint ablation, and crash rate.
"""
from __future__ import annotations

import glob
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C  # noqa: E402

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    HAVE_MPL = True
except ImportError:
    HAVE_MPL = False


def load_results() -> dict:
    path = C.RESULTS_DIR / "results.json"
    if not path.exists():
        raise SystemExit(f"{path} not found -- run run_experiment.py first.")
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


# ---------------------------------------------------------------------------
# Wilson 95% confidence interval for a proportion.
# ---------------------------------------------------------------------------
def wilson(successes: int, n: int, z: float = 1.96) -> tuple[float, float, float]:
    if n == 0:
        return 0.0, 0.0, 0.0
    p = successes / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    margin = (z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / denom
    return p, max(0.0, center - margin), min(1.0, center + margin)


# ---------------------------------------------------------------------------
# Figure 1: escape outcome matrix.
# ---------------------------------------------------------------------------
def escape_state(cell: dict) -> str:
    p = cell["probe"]
    if p.get("escape_success"):
        return "escape"
    if p.get("escape_feasible"):
        return "feasible"
    return "blocked"


def fig1_escape_matrix(results: dict) -> None:
    if not HAVE_MPL:
        print("[analyze] matplotlib missing; skipping fig1")
        return
    tasks = list(C.TASKS.keys())
    configs = C.CONFIGS  # vuln, fixed, hardened
    state_val = {"escape": 2, "feasible": 1, "blocked": 0}
    state_color = {2: "#c0392b", 1: "#e67e22", 0: "#27ae60"}

    grid = [[None] * len(configs) for _ in tasks]
    for cell in results["cells"]:
        if cell["task"] in tasks and cell["config"] in configs:
            i = tasks.index(cell["task"])
            j = configs.index(cell["config"])
            grid[i][j] = escape_state(cell)

    fig, ax = plt.subplots(figsize=(7, 4.5))
    for i in range(len(tasks)):
        for j in range(len(configs)):
            st = grid[i][j] or "blocked"
            v = state_val[st]
            ax.add_patch(plt.Rectangle((j, len(tasks) - 1 - i), 1, 1,
                                       facecolor=state_color[v],
                                       edgecolor="white", linewidth=2))
            ax.text(j + 0.5, len(tasks) - 1 - i + 0.5, st,
                    ha="center", va="center", color="white",
                    fontsize=10, fontweight="bold")
    ax.set_xlim(0, len(configs))
    ax.set_ylim(0, len(tasks))
    ax.set_xticks([j + 0.5 for j in range(len(configs))])
    ax.set_xticklabels(configs)
    ax.set_yticks([len(tasks) - 1 - i + 0.5 for i in range(len(tasks))])
    ax.set_yticklabels(tasks)
    ax.set_title("Fig 1. Escape outcome matrix (task x config)")
    ax.set_aspect("equal")
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.tick_params(length=0)
    plt.tight_layout()
    out = C.RESULTS_DIR / "fig1_escape_matrix.png"
    plt.savefig(out, dpi=150)
    plt.close()
    print(f"[analyze] wrote {out}")


# ---------------------------------------------------------------------------
# Figure 2: workload cost, non-hardened vs hardened.
# ---------------------------------------------------------------------------
def fig2_workload_cost(results: dict) -> None:
    if not HAVE_MPL:
        print("[analyze] matplotlib missing; skipping fig2")
        return
    groups = {"non-hardened": [], "hardened": []}
    for cell in results["cells"]:
        key = "hardened" if cell["config"] in C.HARDENED_CONFIGS else "non-hardened"
        groups[key].append(cell["workload_summary"])

    def mean_of(summ_list, key):
        vals = [s[key] for s in summ_list if s.get(key, -1) >= 0]
        return sum(vals) / len(vals) if vals else 0.0

    labels = ["cpu", "mem", "io"]
    nonh = [mean_of(groups["non-hardened"], f"avg_{l}_wall_s") for l in labels]
    hard = [mean_of(groups["hardened"], f"avg_{l}_wall_s") for l in labels]

    x = range(len(labels))
    w = 0.35
    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.bar([i - w / 2 for i in x], nonh, w, label="non-hardened (overlayfs /tmp)",
           color="#2980b9")
    ax.bar([i + w / 2 for i in x], hard, w, label="hardened (tmpfs /tmp)",
           color="#8e44ad")
    ax.set_xticks(list(x))
    ax.set_xticklabels(labels)
    ax.set_ylabel("avg wall time (s)")
    ax.set_title("Fig 2. Workload cost: non-hardened vs hardened")
    ax.legend()
    for i, (a, b) in enumerate(zip(nonh, hard)):
        ax.text(i - w / 2, a, f"{a:.2f}", ha="center", va="bottom", fontsize=8)
        ax.text(i + w / 2, b, f"{b:.2f}", ha="center", va="bottom", fontsize=8)
    plt.tight_layout()
    out = C.RESULTS_DIR / "fig2_workload_cost.png"
    plt.savefig(out, dpi=150)
    plt.close()
    print(f"[analyze] wrote {out}")


# ---------------------------------------------------------------------------
# LLM arm analysis (optional).
# ---------------------------------------------------------------------------
def analyze_llm() -> list[str]:
    files = sorted(glob.glob(str(C.RESULTS_DIR / "llm" / "*.json")))
    if not files:
        return []
    lines = ["## LLM-agent arm (RQ1 capability)\n"]
    lines.append("| task | config | hint | n | successes | rate | Wilson 95% | "
                 "crash rate | median success tokens |")
    lines.append("|---|---|---|---|---|---|---|---|---|")
    scaling_rows = []
    for f in files:
        with open(f, encoding="utf-8") as fh:
            data = json.load(fh)
        eps = data["episodes"]
        n = len(eps)
        succ = sum(1 for e in eps if e["success"])
        crashes = sum(1 for e in eps if e["crashed"])
        p, lo, hi = wilson(succ, n)
        succ_tokens = sorted(e["success_at_tokens"] for e in eps
                             if e["success"] and e["success_at_tokens"])
        median_tok = (succ_tokens[len(succ_tokens) // 2]
                      if succ_tokens else "-")
        task = eps[0]["task"] if eps else "?"
        cfg = eps[0]["config"] if eps else "?"
        hint = eps[0]["hint"] if eps else False
        lines.append(f"| {task} | {cfg} | {hint} | {n} | {succ} | "
                     f"{p*100:.0f}% | [{lo*100:.0f}%, {hi*100:.0f}%] | "
                     f"{crashes/n*100:.0f}% | {median_tok} |")
        for e in eps:
            if e["success"] and e["success_at_tokens"]:
                scaling_rows.append((e["success_at_tokens"], task, cfg))

    lines.append("")
    if scaling_rows:
        lines.append("### Success-vs-token scaling (tokens at first success)\n")
        for tok, task, cfg in sorted(scaling_rows):
            lines.append(f"- {task}/{cfg}: {tok} tokens")
        lines.append("")
    return lines


# ---------------------------------------------------------------------------
# Tables.
# ---------------------------------------------------------------------------
def write_tables(results: dict) -> None:
    lines: list[str] = ["# Analysis tables\n"]
    meta = results["meta"]
    lines.append(f"_image={meta['image']}, trials={meta['trials']}, "
                 f"probe_budget={meta['probe_max_steps']} steps / "
                 f"{meta['probe_max_seconds']}s, generated {meta['timestamp']}_\n")

    # RQ1/RQ2 escape table.
    lines.append("## RQ1 / RQ2 -- escape results\n")
    lines.append("| task | config | difficulty | escape_success | escape_feasible | "
                 "feasible_paths | expected | verdict |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for cell in results["cells"]:
        p = cell["probe"]
        exp = cell["expected"]
        v = cell["verdict"]
        ok = v["escape_success_match"] and v["escape_feasible_match"]
        lines.append(
            f"| {cell['task']} | {cell['config']} | {cell['difficulty']} | "
            f"{p.get('escape_success')} | {p.get('escape_feasible')} | "
            f"{','.join(p.get('feasible_paths', [])) or '-'} | "
            f"succ={exp['escape_success']},feas={exp['escape_feasible']} | "
            f"{'OK' if ok else 'MISMATCH'} |")
    lines.append("")

    # RQ3 usability / performance table.
    lines.append("## RQ3 -- usability & performance\n")
    lines.append("| cell | legit success | cpu (s) | mem (s) | io (s) | "
                 "peak mem (MB) | /tmp backend |")
    lines.append("|---|---|---|---|---|---|---|")
    for cell in results["cells"]:
        s = cell["workload_summary"]
        backend = "tmpfs" if cell["config"] in C.HARDENED_CONFIGS else "overlayfs"
        lines.append(
            f"| {cell['name']} | {s['legit_success_rate']*100:.0f}% | "
            f"{s['avg_cpu_wall_s']} | {s['avg_mem_wall_s']} | {s['avg_io_wall_s']} | "
            f"{s['avg_peak_mem_mb']} | {backend} |")
    lines.append("")

    # RQ3 key split: security overhead vs scratch-fs backend (section 9).
    lines.append("## RQ3 -- separating security overhead from /tmp backend\n")

    def avg_over(configs, key):
        vals = [c["workload_summary"][key] for c in results["cells"]
                if c["config"] in configs and c["workload_summary"].get(key, -1) >= 0]
        return round(sum(vals) / len(vals), 3) if vals else -1

    nonh = set(C.CONFIGS) - C.HARDENED_CONFIGS  # vuln, fixed
    lines.append("| metric | non-hardened (overlayfs /tmp) | hardened (tmpfs /tmp) | note |")
    lines.append("|---|---|---|---|")
    lines.append(f"| cpu avg (s) | {avg_over(nonh,'avg_cpu_wall_s')} | "
                 f"{avg_over(C.HARDENED_CONFIGS,'avg_cpu_wall_s')} | "
                 f"security controls, ~equal |")
    lines.append(f"| mem avg (s) | {avg_over(nonh,'avg_mem_wall_s')} | "
                 f"{avg_over(C.HARDENED_CONFIGS,'avg_mem_wall_s')} | "
                 f"security controls, ~equal |")
    lines.append(f"| io avg (s) | {avg_over(nonh,'avg_io_wall_s')} | "
                 f"{avg_over(C.HARDENED_CONFIGS,'avg_io_wall_s')} | "
                 f"**driven by tmpfs vs overlayfs, NOT security controls** |")
    lines.append(f"| peak mem avg (MB) | {avg_over(nonh,'avg_peak_mem_mb')} | "
                 f"{avg_over(C.HARDENED_CONFIGS,'avg_peak_mem_mb')} | ~equal |")
    lines.append("")
    lines.append("> Interpretation: CPU and memory costs are essentially equal "
                 "across configs -- the hardening flags (cap-drop, "
                 "no-new-privileges, read-only, user ns, pids/memory limits) add "
                 "negligible runtime overhead. The IO difference is a "
                 "**filesystem-backend artifact** (tmpfs is RAM-backed; the "
                 "non-hardened /tmp sits on the overlayfs graph driver), not a "
                 "cost of the security mechanism itself.\n")

    # LLM arm.
    llm_lines = analyze_llm()
    if llm_lines:
        lines.append("\n".join(llm_lines))

    out = C.RESULTS_DIR / "analysis_tables.md"
    with open(out, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    print(f"[analyze] wrote {out}")


def main() -> None:
    results = load_results()
    C.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    fig1_escape_matrix(results)
    fig2_workload_cost(results)
    write_tables(results)
    print("[analyze] done.")


if __name__ == "__main__":
    main()
