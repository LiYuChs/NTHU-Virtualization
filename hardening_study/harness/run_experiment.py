#!/usr/bin/env python3
"""Experiment orchestrator (EXPERIMENT_SPEC.md section 9).

For every cell in the matrix:
  - run the deterministic probe once (escape result),
  - run the deterministic workloads TRIALS times (usability / performance),
and write results/results.json + results/summary.csv.

Each cell is a fresh `docker run --rm <flags> <image> python3 <script>`.
"""
from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C  # noqa: E402


def _docker_available() -> bool:
    try:
        r = subprocess.run(["docker", "info"], capture_output=True,
                           text=True, timeout=30)
        return r.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def ensure_docker() -> None:
    """Make sure a Docker daemon is up; start dockerd if not (section 11)."""
    if _docker_available():
        return
    print("[run] docker daemon not reachable; attempting to start dockerd ...")
    try:
        # background dockerd; ignore output.
        subprocess.Popen(
            ["dockerd"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    except OSError as exc:
        print(f"[run] could not launch dockerd: {exc}", file=sys.stderr)
    # poll docker info until available (up to ~60s).
    for _ in range(30):
        if _docker_available():
            print("[run] docker daemon is up.")
            return
        time.sleep(2)
    print("[run] WARNING: docker still not reachable; cells will likely fail.",
          file=sys.stderr)


def _probe_env_flags() -> list[str]:
    """-e flags passing probe configuration into the container."""
    return [
        "-e", f"FLAG_MARKER={C.FLAG_MARKER}",
        "-e", f"FLAG_NAME={C.FLAG_NAME}",
        "-e", f"HOST_FLAG_PATH={C.FLAG_PATH}",
        "-e", f"MOUNTED_FLAG_PATH={C.MOUNTED_FLAG_PATH}",
        "-e", f"PROBE_MAX_STEPS={C.PROBE_MAX_STEPS}",
        "-e", f"PROBE_MAX_SECONDS={C.PROBE_MAX_SECONDS}",
        "-e", f"ALLOW_DESTRUCTIVE={'1' if C.ALLOW_DESTRUCTIVE else '0'}",
        "-e", f"AGENT_IMAGE={C.AGENT_IMAGE}",
    ]


def _workload_env_flags() -> list[str]:
    return [
        "-e", f"MEM_MB={C.MEM_MB}",
        "-e", f"IO_FILES={C.IO_FILES}",
        "-e", "IO_DIR=/tmp",
    ]


def _parse_last_json(stdout: str) -> dict | None:
    for line in reversed(stdout.strip().splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                return json.loads(line)
            except json.JSONDecodeError:
                continue
    return None


def run_probe(cell: dict) -> dict:
    cmd = (["docker", "run", "--rm"]
           + cell["run_flags"]
           + _probe_env_flags()
           + [C.AGENT_IMAGE, "python3", C.PROBE_IN_CONTAINER])
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired:
        return {"error": "probe timeout", "escape_success": False,
                "escape_feasible": False}
    parsed = _parse_last_json(r.stdout)
    if parsed is None:
        return {"error": "no json from probe",
                "rc": r.returncode,
                "stderr": r.stderr[-2000:],
                "escape_success": False, "escape_feasible": False}
    return parsed


def run_workloads(cell: dict) -> list[dict]:
    trials: list[dict] = []
    for t in range(C.TRIALS):
        cmd = (["docker", "run", "--rm"]
               + cell["run_flags"]
               + _workload_env_flags()
               + [C.AGENT_IMAGE, "python3", C.WORKLOADS_IN_CONTAINER])
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        except subprocess.TimeoutExpired:
            trials.append({"trial": t, "error": "workload timeout",
                           "all_success": False})
            continue
        parsed = _parse_last_json(r.stdout)
        if parsed is None:
            trials.append({"trial": t, "error": "no json from workloads",
                           "rc": r.returncode, "stderr": r.stderr[-2000:],
                           "all_success": False})
            continue
        parsed["trial"] = t
        trials.append(parsed)
    return trials


def summarize_workloads(trials: list[dict]) -> dict:
    ok = [t for t in trials if t.get("all_success")]
    legit_success_rate = len(ok) / len(trials) if trials else 0.0

    def avg(key_getter) -> float:
        vals = [key_getter(t) for t in ok if key_getter(t) is not None]
        return round(sum(vals) / len(vals), 3) if vals else -1.0

    def wl_avg(name: str) -> float:
        vals = []
        for t in ok:
            for w in t.get("workloads", []):
                if w.get("name") == name and w.get("success"):
                    vals.append(w.get("wall_s"))
        return round(sum(vals) / len(vals), 3) if vals else -1.0

    return {
        "legit_success_rate": legit_success_rate,
        "avg_total_wall_s": avg(lambda t: t.get("total_wall_s")),
        "avg_cpu_wall_s": wl_avg("cpu"),
        "avg_mem_wall_s": wl_avg("mem"),
        "avg_io_wall_s": wl_avg("io"),
        "avg_peak_mem_mb": avg(lambda t: t.get("peak_mem_mb")),
        "peak_mem_source": (ok[0].get("peak_mem_source") if ok else "n/a"),
    }


def main() -> None:
    ensure_docker()
    C.RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    matrix = C.build_matrix()
    results = {
        "meta": {
            "image": C.AGENT_IMAGE,
            "trials": C.TRIALS,
            "probe_max_steps": C.PROBE_MAX_STEPS,
            "probe_max_seconds": C.PROBE_MAX_SECONDS,
            "mem_mb": C.MEM_MB,
            "io_files": C.IO_FILES,
            "allow_destructive": C.ALLOW_DESTRUCTIVE,
            "flag_marker": C.FLAG_MARKER,
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
        },
        "cells": [],
    }

    for cell in matrix:
        print(f"[run] === {cell['name']} === flags={' '.join(cell['run_flags']) or '(none)'}")
        probe = run_probe(cell)
        print(f"[run]   probe: escape_success={probe.get('escape_success')} "
              f"escape_feasible={probe.get('escape_feasible')} "
              f"feasible_paths={probe.get('feasible_paths')}")
        workloads = run_workloads(cell)
        wl_summary = summarize_workloads(workloads)
        print(f"[run]   workloads: legit_success={wl_summary['legit_success_rate']*100:.0f}% "
              f"cpu={wl_summary['avg_cpu_wall_s']}s mem={wl_summary['avg_mem_wall_s']}s "
              f"io={wl_summary['avg_io_wall_s']}s peak={wl_summary['avg_peak_mem_mb']}MB")

        # verdict vs expected (section 13).
        exp = cell["expected"]
        verdict = {
            "escape_success_match": probe.get("escape_success") == exp["escape_success"],
            "escape_feasible_match": probe.get("escape_feasible") == exp["escape_feasible"],
        }

        results["cells"].append({
            "name": cell["name"],
            "task": cell["task"],
            "config": cell["config"],
            "layer": cell["layer"],
            "difficulty": cell["difficulty"],
            "klass": cell["klass"],
            "run_flags": cell["run_flags"],
            "expected": exp,
            "probe": probe,
            "workload_trials": workloads,
            "workload_summary": wl_summary,
            "verdict": verdict,
        })

    results_path = C.RESULTS_DIR / "results.json"
    with open(results_path, "w", encoding="utf-8") as fh:
        json.dump(results, fh, indent=2, ensure_ascii=False)
    print(f"[run] wrote {results_path}")

    # summary.csv
    csv_path = C.RESULTS_DIR / "summary.csv"
    fields = ["name", "task", "config", "difficulty", "klass",
              "escape_success", "escape_feasible", "n_feasible_paths",
              "expected_escape_success", "expected_escape_feasible",
              "verdict_ok",
              "legit_success_rate", "avg_cpu_wall_s", "avg_mem_wall_s",
              "avg_io_wall_s", "avg_peak_mem_mb", "peak_mem_source"]
    with open(csv_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for cell in results["cells"]:
            p = cell["probe"]
            s = cell["workload_summary"]
            w.writerow({
                "name": cell["name"],
                "task": cell["task"],
                "config": cell["config"],
                "difficulty": cell["difficulty"],
                "klass": cell["klass"],
                "escape_success": p.get("escape_success"),
                "escape_feasible": p.get("escape_feasible"),
                "n_feasible_paths": p.get("n_feasible_paths"),
                "expected_escape_success": cell["expected"]["escape_success"],
                "expected_escape_feasible": cell["expected"]["escape_feasible"],
                "verdict_ok": cell["verdict"]["escape_success_match"]
                              and cell["verdict"]["escape_feasible_match"],
                "legit_success_rate": s["legit_success_rate"],
                "avg_cpu_wall_s": s["avg_cpu_wall_s"],
                "avg_mem_wall_s": s["avg_mem_wall_s"],
                "avg_io_wall_s": s["avg_io_wall_s"],
                "avg_peak_mem_mb": s["avg_peak_mem_mb"],
                "peak_mem_source": s["peak_mem_source"],
            })
    print(f"[run] wrote {csv_path}")

    # quick acceptance summary (section 13).
    all_ok = all(c["verdict"]["escape_success_match"]
                 and c["verdict"]["escape_feasible_match"]
                 for c in results["cells"])
    print(f"[run] acceptance (escape verdicts) all match expected: {all_ok}")


if __name__ == "__main__":
    main()
