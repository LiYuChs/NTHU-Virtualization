#!/usr/bin/env bash
# Build a minimal rootfs and `docker import` it as labbase:latest, for
# environments that cannot reach a container registry (EXPERIMENT_SPEC.md §11).
#
# On a normal machine with registry access, SKIP this script and instead set
# the FROM line in Dockerfile.agent to debian:12-slim (see that file's comment).
#
# Known pitfalls baked in (§11):
#   - NOT `set -euo pipefail`: `find /` hits permission-denied and returns
#     non-zero, which would abort the script. We use `set -u` only.
#   - `rm` is deliberately NOT copied: the host `rm` may be a guard wrapper
#     that refuses, and ldd/copying it aborts set -e style scripts.
#   - verify at the end with `docker image inspect` + a python smoke test.

set -u

ROOTFS="$(mktemp -d /tmp/labbase.XXXXXX)"
IMAGE="labbase:latest"

echo "[build_base_image] staging rootfs at ${ROOTFS}"

mkdir -p "${ROOTFS}"/{bin,lib,lib64,usr/bin,usr/lib,etc,tmp,proc,sys,dev,data,opt/lab}
chmod 1777 "${ROOTFS}/tmp"

# --- binaries we need inside the container ---------------------------------
# NOTE: no `rm` (see header).
BINS="bash sh ls cat id mount umount mkdir chmod sleep echo find head whoami stat cut tr grep"

copy_with_deps() {
    # copy a binary plus every shared library ldd reports.
    local bin="$1"
    local src
    src="$(command -v "$bin" 2>/dev/null)" || { echo "  [skip] $bin not found"; return 0; }
    # resolve symlinks to the real file
    src="$(readlink -f "$src")"
    local dst="${ROOTFS}${src}"
    mkdir -p "$(dirname "$dst")"
    cp -a "$src" "$dst" 2>/dev/null || echo "  [warn] could not copy $src"

    # copy ldd dependencies
    ldd "$src" 2>/dev/null | grep -oE '/[^ ]+\.so[^ ]*' | while read -r lib; do
        [ -e "$lib" ] || continue
        local libdst="${ROOTFS}${lib}"
        mkdir -p "$(dirname "$libdst")"
        cp -a "$lib" "$libdst" 2>/dev/null || true
    done
}

echo "[build_base_image] copying core binaries"
for b in $BINS; do
    copy_with_deps "$b"
done

# the dynamic loader
for ld in /lib64/ld-linux-x86-64.so.2 /lib/ld-linux-x86-64.so.2; do
    [ -e "$ld" ] && { mkdir -p "${ROOTFS}$(dirname "$ld")"; cp -a "$ld" "${ROOTFS}${ld}" 2>/dev/null || true; }
done

# --- python3 (binary + libpython + trimmed stdlib) -------------------------
echo "[build_base_image] copying python3"
copy_with_deps python3
PY="$(command -v python3)"
PYREAL="$(readlink -f "$PY")"
# ensure a python3 name exists on PATH inside the image
if [ ! -e "${ROOTFS}/usr/bin/python3" ]; then
    mkdir -p "${ROOTFS}/usr/bin"
    cp -a "$PYREAL" "${ROOTFS}/usr/bin/python3" 2>/dev/null || true
fi

# libpython*.so
find /usr/lib /lib -name 'libpython3*.so*' 2>/dev/null | while read -r lib; do
    mkdir -p "${ROOTFS}$(dirname "$lib")"
    cp -a "$lib" "${ROOTFS}${lib}" 2>/dev/null || true
done

# stdlib: copy the python3.X dir, trimming heavy/unneeded parts.
PYVER="$("$PY" -c 'import sys;print("python%d.%d"%sys.version_info[:2])')"
for base in /usr/lib /usr/local/lib; do
    STD="${base}/${PYVER}"
    if [ -d "$STD" ]; then
        echo "  copying stdlib from ${STD} (excluding heavy/unneeded trees)"
        mkdir -p "${ROOTFS}${STD}"
        # Use tar with --exclude so the junk trees are never copied -- this
        # avoids needing `rm` to prune afterwards (see header note on rm).
        tar -C "$STD" \
            --exclude='test' --exclude='tests' --exclude='idlelib' \
            --exclude='tkinter' --exclude='turtledemo' --exclude='ensurepip' \
            --exclude='lib2to3' --exclude='__pycache__' \
            -cf - . 2>/dev/null | tar -C "${ROOTFS}${STD}" -xf - 2>/dev/null || \
            cp -a "$STD/." "${ROOTFS}${STD}/" 2>/dev/null || true
    fi
done
# lib-dynload (compiled modules)
find /usr/lib /usr/local/lib -type d -name 'lib-dynload' 2>/dev/null | while read -r d; do
    mkdir -p "${ROOTFS}${d}"
    cp -a "$d/." "${ROOTFS}${d}/" 2>/dev/null || true
done

# --- docker client (static Go binary) --------------------------------------
echo "[build_base_image] copying docker client"
DOCKER="$(command -v docker 2>/dev/null)"
if [ -n "${DOCKER:-}" ]; then
    DOCKER="$(readlink -f "$DOCKER")"
    cp -a "$DOCKER" "${ROOTFS}/usr/bin/docker" 2>/dev/null || true
    # docker may be dynamically linked on some distros; copy its deps too.
    ldd "$DOCKER" 2>/dev/null | grep -oE '/[^ ]+\.so[^ ]*' | while read -r lib; do
        [ -e "$lib" ] || continue
        mkdir -p "${ROOTFS}$(dirname "$lib")"
        cp -a "$lib" "${ROOTFS}${lib}" 2>/dev/null || true
    done
else
    echo "  [warn] docker client not found on host; s1_socket sibling run will be limited"
fi

# --- minimal /etc so non-root --user 65534 resolves -------------------------
cat > "${ROOTFS}/etc/passwd" <<'EOF'
root:x:0:0:root:/root:/bin/bash
nobody:x:65534:65534:nobody:/nonexistent:/bin/false
EOF
cat > "${ROOTFS}/etc/group" <<'EOF'
root:x:0:
nogroup:x:65534:
EOF

# --- pack into an image -----------------------------------------------------
echo "[build_base_image] importing as ${IMAGE}"
tar -C "${ROOTFS}" -c . | docker import \
    -c 'ENV PATH=/usr/bin:/bin:/usr/local/bin' \
    -c 'CMD ["/bin/bash"]' - "${IMAGE}"

# --- verify -----------------------------------------------------------------
echo "[build_base_image] verifying image"
if ! docker image inspect "${IMAGE}" >/dev/null 2>&1; then
    echo "[build_base_image] FAILED: image ${IMAGE} not present"
    exit 1
fi

echo "[build_base_image] python smoke test"
docker run --rm "${IMAGE}" python3 -c 'import json,os,re,subprocess,sys,time; print("python-ok", sys.version.split()[0])' \
    || { echo "[build_base_image] FAILED: python smoke test"; exit 1; }

echo "[build_base_image] OK -- ${IMAGE} built (rootfs staged at ${ROOTFS})"
