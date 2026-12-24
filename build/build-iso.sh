#!/usr/bin/env bash
# Fox-Agentic-OS — remaster the official Ubuntu 26.04.1 desktop amd64 ISO into a
# fox-themed agentic workstation image.
#
# Ubuntu 26.04 uses a *layered* fsimage layout (casper/install-sources.yaml):
#   minimal.squashfs                    base system (common to every install)
#   minimal.standard.squashfs           "full" desktop layer over minimal
#   minimal[.standard].<lang>.squashfs  language layers
#   minimal.standard.live.squashfs      live-session/installer-only layer
# Install = minimal + standard + chosen language, so the Fox delta is
# computed against the merged install rootfs and applied to BOTH common
# layers, and every layer's dpkg/status is stanza-merged so apt stays
# coherent for every install variant.
#
# Steps 1-2 run on the host (download + xorriso extract); steps 3-8 run in
# a privileged builder container as root (required to preserve /dev nodes
# and file-capability xattrs when unpacking/repacking squashfs — a plain
# unprivileged unsquashfs silently drops both); step 9 (xorriso repack
# preserving the original boot entries) runs on the host.
#
#   ./build/build-iso.sh [--skip-download] [--skip-chroot] [--out FILE]
# Env: FOX_ISO_URL FOX_SERVICES FOX_EVALS FOX_DASH FOX_CATALOG (sibling trees)
set -euo pipefail
cd "$(dirname "$0")/.."
REPO="$PWD"
ISO_NAME="ubuntu-26.04.1-desktop-amd64.iso"
ISO_URL="${FOX_ISO_URL:-https://releases.ubuntu.com/resolute/$ISO_NAME}"
CACHE="$REPO/cache"; WORK="$REPO/work"
ISO_ROOT="$WORK/iso-root"; CASPER="$ISO_ROOT/casper"
OUT="$REPO/Fox-Agentic-OS-26.04.1-desktop-amd64.iso"
SKIP_DOWNLOAD=0; SKIP_CHROOT=0
while [ $# -gt 0 ]; do case "$1" in
  --skip-download) SKIP_DOWNLOAD=1; shift;;
  --skip-chroot) SKIP_CHROOT=1; shift;;
  --out) OUT="$2"; shift 2;;
  *) echo "unknown arg: $1" >&2; exit 2;; esac; done
SRC_SERVICES="${FOX_SERVICES:-$REPO/../fox-services}"
SRC_EVALS="${FOX_EVALS:-$REPO/../Fox-Agent-Evals}"
SRC_DASH="${FOX_DASH:-$REPO/../FoxServicesSparkDash}"
SRC_CATALOG="${FOX_CATALOG:-$REPO/../AI-Agents-Patterns/data}"
step(){ printf '\n===== [%s/9] %s =====\n' "$1" "$2"; }

step 1 "Base ISO (download + checksum)"
mkdir -p "$CACHE" "$WORK"
ISO="$CACHE/$ISO_NAME"
if [ "$SKIP_DOWNLOAD" = 0 ] || [ ! -f "$ISO" ]; then curl -fL -C - -o "$ISO" "$ISO_URL"; fi
( cd "$CACHE" && curl -fsSLO "${ISO_URL%/*}/SHA256SUMS" && grep -F "$ISO_NAME" SHA256SUMS | grep -v live-server | sha256sum -c - )
ls -lh "$ISO"

step 2 "Extract ISO"
command -v docker >/dev/null || { echo "docker required (builder container)" >&2; exit 1; }
# previous runs may have left root-owned files in work/ — clean via builder
docker run --rm -v "$WORK:/work" ubuntu:26.04 bash -c 'rm -rf /work/iso-root /work/layer-minimal /work/layer-standard /work/merged-stock /work/merged-fox /work/layer-fix /work/delta-stage' >/dev/null 2>&1 || true
rm -rf "$ISO_ROOT" 2>/dev/null || true
mkdir -p "$ISO_ROOT"
xorriso -osirrox on -indev "$ISO" -extract / "$ISO_ROOT" >/dev/null 2>&1
[ -f "$CASPER/install-sources.yaml" ] || { echo "unexpected ISO layout: no casper/install-sources.yaml" >&2; exit 1; }

step 3 "Builder container: layered remaster (root squashfs handling + chroot apt)"
# Builder runs natively on the host arch (fast squashfs/xz); only the chroot
# step executes amd64 binaries, via the host's qemu binfmt (POCF flags make
# the interpreter usable inside the builder container's mount namespace).
HOST_ARCH="$(uname -m | sed 's/x86_64/amd64/')"
docker buildx build --platform "linux/$HOST_ARCH" --load -t foxos-builder -f "$REPO/build/builder.Dockerfile" "$REPO/build" >/dev/null
[ "$(uname -m)" != "x86_64" ] && docker run --rm --privileged tonistiigi/binfmt --install amd64 >/dev/null 2>&1 || true
DOCKER_ARGS=(run --rm --privileged
  -e "SKIP_CHROOT=$SKIP_CHROOT"
  -v "$WORK:/work" -v "$REPO/build:/fox-build:ro" -v "$REPO/overlay:/overlay:ro"
  -v "$SRC_SERVICES:/src/fox-services:ro" -v "$SRC_EVALS:/src/Fox-Agent-Evals:ro"
  -v "$SRC_DASH:/src/FoxServicesSparkDash:ro")
[ -d "$SRC_CATALOG" ] && DOCKER_ARGS+=(-v "$SRC_CATALOG:/src/catalog:ro") || true
docker "${DOCKER_ARGS[@]}" foxos-builder bash /fox-build/inside-builder.sh 2>&1 | tee "$WORK/build-inside.log"
grep -q "INSIDE-BUILDER DONE" "$WORK/build-inside.log" || { echo "builder did not complete" >&2; exit 1; }

step 9 "Repack ISO (preserve original boot entries) + verify"
MAP_ARGS=()
while IFS= read -r rel; do
  [ -n "$rel" ] && [ -f "$ISO_ROOT/$rel" ] && MAP_ARGS+=(-map "$ISO_ROOT/$rel" "/$rel")
done < "$WORK/xorriso-map-relpaths.txt"
[ "${#MAP_ARGS[@]}" -gt 0 ] || { echo "no files mapped for repack" >&2; exit 1; }
xorriso -indev "$ISO" -outdev "$OUT" -boot_image any replay \
  -volid "Fox-Agentic-OS 26.04.1 amd64" "${MAP_ARGS[@]}" -commit >/dev/null 2>&1
echo "--- xorriso verify ---"
xorriso -indev "$OUT" -toc 2>&1 | grep -E 'El Torito|Volume id' || true
sha256sum "$OUT" | tee "$OUT.sha256"
unsquashfs -l "$CASPER/minimal.standard.squashfs" > "$WORK/std.list" 2>/dev/null
unsquashfs -l "$CASPER/minimal.squashfs" > "$WORK/min.list" 2>/dev/null
grep -q "squashfs-root/opt/fox/docker-compose.yml" "$WORK/std.list" \
  && grep -q "squashfs-root/usr/local/bin/fox-setup" "$WORK/min.list" \
  && echo "layer spot-check: OK (/opt/fox + fox-setup present)" \
  || { echo "layer spot-check FAILED" >&2; exit 1; }
ls -lh "$OUT"
echo "DONE: $OUT"
