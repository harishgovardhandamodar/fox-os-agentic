#!/usr/bin/env bash
# Fix VirtualBox boot failure: split delta so no layer >= 4GiB (ISO9660
# multi-extent) and rebuild the ISO fresh with boot-critical files at low
# offsets. Usage: ./build/fix-layout.sh
set -euo pipefail
cd "$(dirname "$0")/.."
REPO="$PWD"; WORK="$REPO/work"
ISO="$REPO/Fox-Agentic-OS-26.04.1-desktop-amd64.iso"
[ -f "$ISO" ] || { echo "built ISO not found: $ISO" >&2; exit 1; }
mkdir -p "$WORK"
HOST_ARCH="$(uname -m | sed 's/x86_64/amd64/')"
docker buildx build --platform "linux/$HOST_ARCH" --load -t foxos-builder -f "$REPO/build/builder.Dockerfile" "$REPO/build" >/dev/null
[ "$(uname -m)" != "x86_64" ] && docker run --rm --privileged tonistiigi/binfmt --install amd64 >/dev/null 2>&1 || true
cp "$ISO" "$ISO.pre-layout.bak"
docker run --rm --privileged \
  -v "$WORK:/work" -v "$REPO/build:/fox-build:ro" -v "$REPO/overlay:/overlay:ro" \
  -v "$ISO:/iso/os.iso:ro" -v "$REPO/cache:/cache:ro" \
  foxos-builder bash /fox-build/inside-fix-layout.sh 2>&1 | tee "$WORK/fix-layout.log"
grep -q "INSIDE-FIX-LAYOUT DONE" "$WORK/fix-layout.log" || { echo "fix-layout builder failed (backup kept)" >&2; exit 1; }
# builder output is root-owned inside a root-owned subdir: copy out via docker first
docker run --rm -v "$WORK:/work" ubuntu:26.04 bash -c 'cp /work/fixlayout/fixed.iso /work/fixed-final.iso && chmod 644 /work/fixed-final.iso'
mv "$WORK/fixed-final.iso" "$ISO"
sha256sum "$ISO" | tee "$ISO.sha256"
echo "--- toc ---"; xorriso -indev "$ISO" -toc 2>&1 | grep -E "El Torito|Volume id" | head -3
ls -lh "$ISO"; echo "DONE: $ISO (layout fixed; backup: $ISO.pre-layout.bak)"
