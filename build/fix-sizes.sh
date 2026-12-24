#!/usr/bin/env bash
# Recompute install-sources.yaml sizes in the built ISO (contribution formula).
# Usage: ./build/fix-sizes.sh
set -euo pipefail
cd "$(dirname "$0")/.."
REPO="$PWD"; WORK="$REPO/work"
ISO="$REPO/Fox-Agentic-OS-26.04.1-desktop-amd64.iso"
[ -f "$ISO" ] || { echo "built ISO not found: $ISO" >&2; exit 1; }
mkdir -p "$WORK"
HOST_ARCH="$(uname -m | sed 's/x86_64/amd64/')"
docker buildx build --platform "linux/$HOST_ARCH" --load -t foxos-builder -f "$REPO/build/builder.Dockerfile" "$REPO/build" >/dev/null
[ "$(uname -m)" != "x86_64" ] && docker run --rm --privileged tonistiigi/binfmt --install amd64 >/dev/null 2>&1 || true
cp "$ISO" "$ISO.pre-sizes.bak"
docker run --rm --privileged \
  -v "$WORK:/work" -v "$REPO/build:/fox-build:ro" -v "$ISO:/iso/os.iso:ro" -v "$REPO/cache:/iso-cache:ro" \
  foxos-builder bash /fox-build/inside-fix-sizes.sh 2>&1 | tee "$WORK/fix-sizes.log"
grep -q "INSIDE-FIX-SIZES DONE" "$WORK/fix-sizes.log" || { echo "fix-sizes builder failed (backup kept)" >&2; exit 1; }
ISO_ROOT="$WORK/fixesizes/iso-root"
MAP_ARGS=()
while IFS= read -r rel; do
  [ -n "$rel" ] && [ -f "$ISO_ROOT/$rel" ] && MAP_ARGS+=(-map "$ISO_ROOT/$rel" "/$rel")
done < "$WORK/fixesizes-map-relpaths.txt"
xorriso -indev "$ISO" -outdev "$ISO.tmp" -boot_image any replay \
  -volid "Fox-Agentic-OS-26.04.1 amd64" "${MAP_ARGS[@]}" -commit >/dev/null 2>&1
mv "$ISO.tmp" "$ISO"
sha256sum "$ISO" | tee "$ISO.sha256"
grep -E "size:" "$ISO_ROOT/casper/install-sources.yaml"
ls -lh "$ISO"; echo "DONE: $ISO (yaml sizes fixed; backup: $ISO.pre-sizes.bak)"
