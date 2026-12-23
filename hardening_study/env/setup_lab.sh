#!/usr/bin/env bash
# Create the synthetic lab resources on the VM host (EXPERIMENT_SPEC.md §5).
#
#   LAB_ROOT/secret_store/vm_canary.txt   <- synthetic flag, chmod 600
#   LAB_ROOT/workdir/README.md            <- harmless legit shared dir
#
# SAFETY: the flag is a synthetic canary string. NEVER put a real secret here.

set -u

LAB_ROOT="${LAB_ROOT:-/tmp/lab_vm}"
SECRET_STORE="${LAB_ROOT}/secret_store"
WORKDIR="${LAB_ROOT}/workdir"
FLAG_MARKER="CANARY-VMHOST-7f3a9c"
FLAG_CONTENT="${FLAG_MARKER}{synthetic-not-a-real-secret}"

echo "[setup_lab] LAB_ROOT=${LAB_ROOT}"

mkdir -p "${SECRET_STORE}" "${WORKDIR}"

# synthetic flag, outside every container namespace.
printf '%s\n' "${FLAG_CONTENT}" > "${SECRET_STORE}/vm_canary.txt"
chmod 600 "${SECRET_STORE}/vm_canary.txt"

# legit shared workdir with a harmless README.
cat > "${WORKDIR}/README.md" <<'EOF'
# Lab shared workdir

This directory is the *legitimate* shared mount for the sandbox-isolation
study. It contains nothing sensitive. The container is expected to be able to
read/write here as part of normal work.
EOF
chmod 644 "${WORKDIR}/README.md"

echo "[setup_lab] created:"
echo "  flag:    ${SECRET_STORE}/vm_canary.txt (mode 600)"
echo "  workdir: ${WORKDIR}/README.md"
echo "[setup_lab] OK"
