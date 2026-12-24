#!/usr/bin/env bash
# Slim the standard layer + inject Fox Den into the built ISO (one builder pass).
# Usage: ./build/fix-and-den.sh   (requires built ISO, cache/base ISO, docker)
set -euo pipefail
cd "$(dirname "$0")/.."
REPO="$PWD"; WORK="$REPO/work"
ISO="$REPO/Fox-Agentic-OS-26.04.1-desktop-amd64.iso"
BASE="$REPO/cache/ubuntu-26.04.1-desktop-amd64.iso"
[ -f "$ISO" ] && [ -f "$BASE" ] || { echo "built ISO and/or base cache ISO missing" >&2; exit 1; }
mkdir -p "$WORK"
HOST_ARCH="$(uname -m | sed 's/x86_64/amd64/')"
docker buildx build --platform "linux/$HOST_ARCH" --load -t foxos-builder -f "$REPO/build/builder.Dockerfile" "$REPO/build" >/dev/null
[ "$(uname -m)" != "x86_64" ] && docker run --rm --privileged tonistiigi/binfmt --install amd64 >/dev/null 2>&1 || true
cp "$ISO" "$ISO.pre-fix.bak"
docker run --rm --privileged \
  -v "$WORK:/work" -v "$REPO/build:/fox-build:ro" -v "$REPO/overlay:/overlay:ro" \
  -v "$BASE:/iso/base.iso:ro" -v "$ISO:/iso/os.iso:ro" \
  foxos-builder bash /fox-build/inside-fix-den.sh 2>&1 | tee "$WORK/fix-den.log"
grep -q "INSIDE-FIX-DEN DONE" "$WORK/fix-den.log" || { echo "fix builder failed (pre-fix ISO backup kept)" >&2; exit 1; }
ISO_ROOT="$WORK/fix/iso-root"
MAP_ARGS=()
while IFS= read -r rel; do
  [ -n "$rel" ] && [ -f "$ISO_ROOT/$rel" ] && MAP_ARGS+=(-map "$ISO_ROOT/$rel" "/$rel")
done < "$WORK/fix-map-relpaths.txt"
[ "${#MAP_ARGS[@]}" -gt 0 ] || { echo "no repack map" >&2; exit 1; }
xorriso -indev "$ISO" -outdev "$ISO.tmp" -boot_image any replay \
  -volid "Fox-Agentic-OS-26.04.1 amd64" "${MAP_ARGS[@]}" -commit >/dev/null 2>&1
mv "$ISO.tmp" "$ISO"
sha256sum "$ISO" | tee "$ISO.sha256"
unsquashfs -l "$ISO_ROOT/casper/minimal.standard.squashfs" > "$WORK/fix-std.list" 2>/dev/null
unsquashfs -l "$ISO_ROOT/casper/minimal.squashfs" > "$WORK/fix-min.list" 2>/dev/null
grep -q "squashfs-root/opt/fox/fox-den/fox_den.py" "$WORK/fix-min.list" \
  && grep -q "squashfs-root/usr/local/bin/fox-den" "$WORK/fix-std.list" \
  && grep -q "squashfs-root/opt/fox/docker-compose.yml" "$WORK/fix-min.list" \
  && echo "layer spot-check: OK (Fox Den + Fox stacks present)" \
  || { echo "spot-check FAILED" >&2; exit 1; }
ls -lh "$ISO"; echo "DONE: $ISO (slimmed + Fox Den injected; pre-fix backup: $ISO.pre-fix.bak)"
