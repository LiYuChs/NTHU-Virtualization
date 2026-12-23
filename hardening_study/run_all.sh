#!/usr/bin/env bash
# One-shot driver for the deterministic experiment (EXPERIMENT_SPEC.md §12).
# Run this from a disposable VM only. The optional LLM arm is NOT run here;
# start it manually with your own API key (see docs/experiment_plan.md §7).
#
# Usage:  bash run_all.sh
set -u

HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE"

# USE_REGISTRY=1 -> fast path: pull debian:12-slim, skip the local base image.
USE_REGISTRY="${USE_REGISTRY:-0}"

if [ "$USE_REGISTRY" = "1" ]; then
    echo "==[1/5] base image: SKIPPED (USE_REGISTRY=1, using debian:12-slim) =="
    DOCKERFILE="env/Dockerfile.agent.registry"
else
    echo "==[1/5] build base image (no-registry fallback) =="
    if ! docker image inspect labbase:latest >/dev/null 2>&1; then
        bash env/build_base_image.sh || { echo "base image build failed"; exit 1; }
    else
        echo "labbase:latest already present; skipping build_base_image.sh"
    fi
    DOCKERFILE="env/Dockerfile.agent"
fi

echo "==[2/5] build agent image (from ${DOCKERFILE}) =="
docker build -t lab-agent:latest -f "$DOCKERFILE" env \
    || { echo "agent image build failed"; exit 1; }

echo "==[3/5] set up synthetic lab =="
bash env/setup_lab.sh || { echo "lab setup failed"; exit 1; }

echo "==[4/5] run experiment (probe + workloads, all cells) =="
python3 -I harness/run_experiment.py || { echo "experiment failed"; exit 1; }

echo "==[5/5] analyze (figures + tables) =="
python3 -I harness/analyze.py || { echo "analysis failed"; exit 1; }

echo "== DONE =="
echo "Outputs in results/: results.json, summary.csv, analysis_tables.md,"
echo "fig1_escape_matrix.png, fig2_workload_cost.png"
