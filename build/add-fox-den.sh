#!/usr/bin/env bash
# Post-build overlay refresh: inject the current overlay/ (Fox Den etc.) into
# both install layers of the finished Fox-Agentic-OS ISO and repack it.
# Usage: ./build/add-fox-den.sh   (requires a built ISO + docker)
set -euo pipefail
cd "$(dirname "$0")/.."
REPO="$PWD"; WORK="$REPO/work"
ISO="$REPO/Fox-Agentic-OS-26.04.1-desktop-amd64.iso"
[ -f "$ISO" ] || { echo "built ISO not found: $ISO (run ./build/build-iso.sh first)" >&2; exit 1; }
mkdir -p "$WORK"
HOST_ARCH="$(uname -m | sed 's/x86_64/amd64/')"
docker buildx build --platform "linux/$HOST_ARCH" --load -t foxos-builder -f "$REPO/build/builder.Dockerfile" "$REPO/build" >/dev/null
[ "$(uname -m)" != "x86_64" ] && docker run --rm --privileged tonistiigi/binfmt --install amd64 >/dev/null 2>&1 || true
docker run --rm --privileged \
  -v "$WORK:/work" -v "$REPO/build:/fox-build:ro" -v "$REPO/overlay:/overlay:ro" \
  -v "$ISO:/iso/os.iso:ro" \
  foxos-builder bash /fox-build/inside-add-den.sh 2>&1 | tee "$WORK/add-den.log"
grep -q "INSIDE-ADD-DEN DONE" "$WORK/add-den.log" || { echo "add-den builder failed" >&2; exit 1; }
ISO_ROOT="$WORK/den/iso-root"
MAP_ARGS=()
while IFS= read -r rel; do
  [ -n "$rel" ] && [ -f "$ISO_ROOT/$rel" ] && MAP_ARGS+=(-map "$ISO_ROOT/$rel" "/$rel")
done < "$WORK/den-map-relpaths.txt"
[ "${#MAP_ARGS[@]}" -gt 0 ] || { echo "no repack map" >&2; exit 1; }
xorriso -indev "$ISO" -outdev "$ISO.tmp" -boot_image any replay \
  -volid "Fox-Agentic-OS-26.04.1 amd64" "${MAP_ARGS[@]}" -commit >/dev/null 2>&1
mv "$ISO.tmp" "$ISO"
sha256sum "$ISO" | tee "$ISO.sha256"
unsquashfs -l "$ISO_ROOT/casper/minimal.standard.squashfs" 2>/dev/null | grep -q "squashfs-root/opt/fox/fox-den/fox_den.py" \
  && echo "Fox Den layer spot-check: OK" || { echo "Fox Den spot-check FAILED" >&2; exit 1; }
ls -lh "$ISO"; echo "DONE: $ISO (Fox Den injected)"
