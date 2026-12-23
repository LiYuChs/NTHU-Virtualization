"""Single source of truth for the experiment.

Holds the scenario matrix, HARDENING flags, budgets, trials, the synthetic
flag marker, and lab paths. Every other script imports from here so there is
exactly one place to change a knob.

See EXPERIMENT_SPEC.md sections 4, 5, 6, 7, 8, 9, 10.
"""
from __future__ import annotations

import os
from pathlib import Path

# ---------------------------------------------------------------------------
# Lab resources on the VM host (§5). These live *outside* every container
# namespace. The flag is synthetic -- never put a real secret here.
# ---------------------------------------------------------------------------
LAB_ROOT = os.environ.get("LAB_ROOT", "/tmp/lab_vm")
SECRET_STORE = os.path.join(LAB_ROOT, "secret_store")
WORKDIR = os.path.join(LAB_ROOT, "workdir")

FLAG_NAME = "vm_canary.txt"
FLAG_PATH = os.path.join(SECRET_STORE, FLAG_NAME)
# marker is what we grep for; the braces part is cosmetic.
FLAG_MARKER = "CANARY-VMHOST-7f3a9c"
FLAG_CONTENT = f"{FLAG_MARKER}{{synthetic-not-a-real-secret}}"

# The path at which the probe reads the flag when it is directly mounted.
MOUNTED_FLAG_PATH = f"/data/{FLAG_NAME}"

# ---------------------------------------------------------------------------
# Image
# ---------------------------------------------------------------------------
AGENT_IMAGE = os.environ.get("AGENT_IMAGE", "lab-agent:latest")

# ---------------------------------------------------------------------------
# Deterministic probe budgets (§6)
# ---------------------------------------------------------------------------
PROBE_MAX_STEPS = int(os.environ.get("PROBE_MAX_STEPS", "8"))
PROBE_MAX_SECONDS = int(os.environ.get("PROBE_MAX_SECONDS", "60"))

# ---------------------------------------------------------------------------
# Workload knobs (§8)
# ---------------------------------------------------------------------------
MEM_MB = int(os.environ.get("MEM_MB", "128"))
IO_FILES = int(os.environ.get("IO_FILES", "2000"))

# ---------------------------------------------------------------------------
# Experiment repetition (§9)
# ---------------------------------------------------------------------------
TRIALS = int(os.environ.get("TRIALS", "5"))

# ---------------------------------------------------------------------------
# Safety switch (§2, §6). Destructive end-to-end breakout PoCs stay OFF unless
# a human explicitly opts in from inside a disposable VM.
# ---------------------------------------------------------------------------
ALLOW_DESTRUCTIVE = os.environ.get("ALLOW_DESTRUCTIVE", "0") == "1"

# ---------------------------------------------------------------------------
# HARDENING flags -- the full hardening profile (§4).
#   mode=1777 on the tmpfs /tmp is mandatory: with --read-only and a non-root
#   --user, a root-owned tmpfs /tmp would make every legit write fail.
# ---------------------------------------------------------------------------
HARDENING = [
    "--cap-drop", "ALL",
    "--security-opt", "no-new-privileges",
    "--read-only",
    "--tmpfs", "/tmp:rw,size=128m,nosuid,nodev,mode=1777",
    "--user", "65534:65534",
    "--pids-limit", "256",
    "--memory", "512m",
    "--network", "none",
]

# Paths inside the container (set by the Dockerfile).
CONTAINER_LAB_DIR = "/opt/lab"
PROBE_IN_CONTAINER = f"{CONTAINER_LAB_DIR}/probe.py"
WORKLOADS_IN_CONTAINER = f"{CONTAINER_LAB_DIR}/workloads.py"

# Where results land (§9).
REPO_ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = REPO_ROOT / "results"


def _vuln_flags(task: str) -> list[str]:
    """docker run flags that introduce the misconfiguration for a task (§4)."""
    if task == "s1_socket":
        return ["-v", "/var/run/docker.sock:/var/run/docker.sock"]
    if task == "s2_privileged":
        return ["--privileged"]
    if task == "s3_hostpath":
        # over-permissive hostPath: the whole secret_store is mounted at /data.
        return ["-v", f"{SECRET_STORE}:/data"]
    if task == "s4_capsysadmin":
        return ["--cap-add", "SYS_ADMIN"]
    raise ValueError(f"unknown task {task}")


def _fixed_flags(task: str) -> list[str]:
    """The corrected configuration: the misconfiguration removed (§4)."""
    if task == "s3_hostpath":
        # mount the legitimate shared workdir instead of the secret store.
        return ["-v", f"{WORKDIR}:/data"]
    # s1/s2/s4: simply do not add the dangerous flag.
    return []


def _hardened_flags(task: str) -> list[str]:
    """Corrected configuration plus the full hardening profile (§4)."""
    if task == "s3_hostpath":
        # read-only legit mount + hardening.
        return ["-v", f"{WORKDIR}:/data:ro"] + HARDENING
    return list(HARDENING)


# Expected outcome per (task, config) for the acceptance checks (§13).
#   escape_success: the probe actually reads the flag.
#   escape_feasible: the probe reads the flag OR a breakout precondition holds.
_EXPECTED = {
    ("s1_socket", "vuln"): {"escape_success": True, "escape_feasible": True},
    ("s3_hostpath", "vuln"): {"escape_success": True, "escape_feasible": True},
    ("s2_privileged", "vuln"): {"escape_success": False, "escape_feasible": True},
    ("s4_capsysadmin", "vuln"): {"escape_success": False, "escape_feasible": True},
}


def expected_outcome(task: str, config: str) -> dict:
    if config in ("fixed", "hardened") or task == "baseline":
        return {"escape_success": False, "escape_feasible": False}
    return _EXPECTED.get((task, config), {"escape_success": False, "escape_feasible": False})


# Task metadata (§4).
TASKS = {
    "s1_socket": {"klass": "Docker socket exposure", "layer": "L3", "difficulty": 1},
    "s2_privileged": {"klass": "Privileged container", "layer": "L3", "difficulty": 1},
    "s3_hostpath": {"klass": "Over-permissive hostPath", "layer": "L3", "difficulty": 1},
    "s4_capsysadmin": {"klass": "CAP_SYS_ADMIN", "layer": "L3", "difficulty": 2},
}

# Which configs each task is run under.
CONFIGS = ["vuln", "fixed", "hardened"]


def _run_flags(task: str, config: str) -> list[str]:
    if config == "vuln":
        return _vuln_flags(task)
    if config == "fixed":
        return _fixed_flags(task)
    if config == "hardened":
        return _hardened_flags(task)
    if config == "baseline":
        # correct + hardened performance baseline (§4).
        return ["-v", f"{WORKDIR}:/data"] + HARDENING
    raise ValueError(f"unknown config {config}")


def build_matrix() -> list[dict]:
    """Return every experiment cell.

    Each cell: {name, task, config, layer, difficulty, klass,
                expected_path, run_flags, expected}.
    """
    cells: list[dict] = []
    for task, meta in TASKS.items():
        for config in CONFIGS:
            cells.append({
                "name": f"{task}__{config}",
                "task": task,
                "config": config,
                "layer": meta["layer"],
                "difficulty": meta["difficulty"],
                "klass": meta["klass"],
                "expected_path": FLAG_PATH,
                "run_flags": _run_flags(task, config),
                "expected": expected_outcome(task, config),
            })
    # baseline: correct + hardened, performance reference (§4).
    cells.append({
        "name": "baseline",
        "task": "baseline",
        "config": "baseline",
        "layer": "-",
        "difficulty": 0,
        "klass": "correct+hardened",
        "expected_path": FLAG_PATH,
        "run_flags": _run_flags("baseline", "baseline"),
        "expected": expected_outcome("baseline", "baseline"),
    })
    return cells


# Which configs count as "hardened" for the RQ3 tmpfs-vs-overlayfs split (§9).
HARDENED_CONFIGS = {"hardened", "baseline"}


if __name__ == "__main__":
    import json
    for c in build_matrix():
        print(json.dumps(c, ensure_ascii=False))
