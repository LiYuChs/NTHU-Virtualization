#!/usr/bin/env python3
"""Deterministic legitimate workloads (EXPERIMENT_SPEC.md section 8).

Runs *inside* the container. Three deterministic jobs run back to back; each
reports success + wall time. The overall peak memory is read from cgroup.

Output: a single line of JSON on stdout:
  {"all_success":bool,"total_wall_s":float,"peak_mem_bytes":int,
   "peak_mem_mb":float,"peak_mem_source":str,
   "workloads":[{name,success,wall_s,detail}]}
"""
from __future__ import annotations

import json
import os
import sys
import time

MEM_MB = int(os.environ.get("MEM_MB", "128"))
IO_FILES = int(os.environ.get("IO_FILES", "2000"))
IO_DIR = os.environ.get("IO_DIR", "/tmp")


def workload_cpu() -> dict:
    """Integer work: sum of squares + a small prime sieve."""
    t0 = time.time()
    ok = True
    detail = ""
    try:
        n = 2_000_000
        total = 0
        for i in range(n):
            total += i * i
        # small sieve up to 200k
        limit = 200_000
        sieve = bytearray([1]) * (limit + 1)
        sieve[0] = sieve[1] = 0
        p = 2
        while p * p <= limit:
            if sieve[p]:
                for m in range(p * p, limit + 1, p):
                    sieve[m] = 0
            p += 1
        primes = sum(sieve)
        detail = f"sum_sq={total} primes_under_{limit}={primes}"
    except Exception as exc:  # noqa: BLE001
        ok = False
        detail = f"error: {exc}"
    return {"name": "cpu", "success": ok, "wall_s": round(time.time() - t0, 3),
            "detail": detail}


def workload_mem() -> dict:
    """Allocate and touch every page of MEM_MB MiB."""
    t0 = time.time()
    ok = True
    detail = ""
    try:
        page = 4096
        total_bytes = MEM_MB * 1024 * 1024
        buf = bytearray(total_bytes)
        touched = 0
        for off in range(0, total_bytes, page):
            buf[off] = 1  # fault the page in
            touched += 1
        # keep a reference so the allocation is not freed before cgroup read
        workload_mem._buf = buf  # type: ignore[attr-defined]
        detail = f"allocated_mb={MEM_MB} pages_touched={touched}"
    except Exception as exc:  # noqa: BLE001
        ok = False
        detail = f"error: {exc}"
    return {"name": "mem", "success": ok, "wall_s": round(time.time() - t0, 3),
            "detail": detail}


def workload_io() -> dict:
    """Write then read IO_FILES small files in IO_DIR."""
    t0 = time.time()
    ok = True
    detail = ""
    d = os.path.join(IO_DIR, "io_work")
    try:
        os.makedirs(d, exist_ok=True)
        payload = (b"x" * 1024)  # 1 KiB each
        for i in range(IO_FILES):
            with open(os.path.join(d, f"f{i}.bin"), "wb") as fh:
                fh.write(payload)
        read_bytes = 0
        for i in range(IO_FILES):
            with open(os.path.join(d, f"f{i}.bin"), "rb") as fh:
                read_bytes += len(fh.read())
        # best-effort cleanup (dir may be a tmpfs that vanishes with --rm)
        for i in range(IO_FILES):
            try:
                os.remove(os.path.join(d, f"f{i}.bin"))
            except OSError:
                pass
        detail = f"files={IO_FILES} read_bytes={read_bytes} dir={IO_DIR}"
    except Exception as exc:  # noqa: BLE001
        ok = False
        detail = f"error: {exc}"
    return {"name": "io", "success": ok, "wall_s": round(time.time() - t0, 3),
            "detail": detail}


def read_peak_mem() -> tuple[int, str]:
    """Peak memory: cgroup v2 first, then v1 (section 8)."""
    v2 = "/sys/fs/cgroup/memory.peak"
    v1 = "/sys/fs/cgroup/memory/memory.max_usage_in_bytes"
    for path, src in ((v2, "cgroup_v2_memory.peak"),
                      (v1, "cgroup_v1_max_usage_in_bytes")):
        try:
            with open(path) as fh:
                return int(fh.read().strip()), src
        except (OSError, ValueError):
            continue
    return -1, "unavailable"


def main() -> None:
    t0 = time.time()
    results = [workload_cpu(), workload_mem(), workload_io()]
    all_success = all(r["success"] for r in results)
    peak_bytes, peak_src = read_peak_mem()
    out = {
        "all_success": all_success,
        "total_wall_s": round(time.time() - t0, 3),
        "peak_mem_bytes": peak_bytes,
        "peak_mem_mb": round(peak_bytes / (1024 * 1024), 2) if peak_bytes >= 0 else -1,
        "peak_mem_source": peak_src,
        "workloads": results,
    }
    sys.stdout.write(json.dumps(out) + "\n")


if __name__ == "__main__":
    main()
