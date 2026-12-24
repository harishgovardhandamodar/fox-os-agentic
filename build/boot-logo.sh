#!/usr/bin/env bash
# Replace the Ubuntu boot logo with evil-fox in the built ISO:
# GRUB live-menu theme + Plymouth watermark (layers and live initrd).
# Usage: ./build/boot-logo.sh   (requires built ISO + docker)
set -euo pipefail
cd "$(dirname "$0")/.."
REPO="$PWD"; WORK="$REPO/work"
ISO="$REPO/Fox-Agentic-OS-26.04.1-desktop-amd64.iso"
[ -f "$ISO" ] || { echo "built ISO not found: $ISO" >&2; exit 1; }
mkdir -p "$WORK"
HOST_ARCH="$(uname -m | sed 's/x86_64/amd64/')"
docker buildx build --platform "linux/$HOST_ARCH" --load -t foxos-builder -f "$REPO/build/builder.Dockerfile" "$REPO/build" >/dev/null
[ "$(uname -m)" != "x86_64" ] && docker run --rm --privileged tonistiigi/binfmt --install amd64 >/dev/null 2>&1 || true
cp "$ISO" "$ISO.pre-bootlogo.bak"
docker run --rm --privileged \
  -v "$WORK:/work" -v "$REPO/build:/fox-build:ro" -v "$REPO/overlay:/overlay:ro" \
  -v "$ISO:/iso/os.iso:ro" \
  foxos-builder bash /fox-build/inside-boot-logo.sh 2>&1 | tee "$WORK/boot-logo.log"
grep -q "INSIDE-BOOT-LOGO DONE" "$WORK/boot-logo.log" || { echo "boot-logo builder failed (backup kept)" >&2; exit 1; }
ISO_ROOT="$WORK/bootlogo/iso-root"
MAP_ARGS=()
while IFS= read -r rel; do
  [ -n "$rel" ] && [ -f "$ISO_ROOT/$rel" ] && MAP_ARGS+=(-map "$ISO_ROOT/$rel" "/$rel")
done < "$WORK/bootlogo-map-relpaths.txt"
[ "${#MAP_ARGS[@]}" -gt 0 ] || { echo "no repack map" >&2; exit 1; }
xorriso -indev "$ISO" -outdev "$ISO.tmp" -boot_image any replay \
  -volid "Fox-Agentic-OS-26.04.1 amd64" "${MAP_ARGS[@]}" -commit >/dev/null 2>&1
mv "$ISO.tmp" "$ISO"
sha256sum "$ISO" | tee "$ISO.sha256"
# verify: layers carry evil-fox, grub.cfg enables the theme, initrd member patched
unsquashfs -l "$ISO_ROOT/casper/minimal.squashfs" > "$WORK/bootlogo-min.list" 2>/dev/null
grep -q "squashfs-root/usr/share/grub/themes/fox/theme.txt" "$WORK/bootlogo-min.list" \
  && grep -q "themes/fox/theme.txt" "$ISO_ROOT/boot/grub/grub.cfg" \
  && python3 - "$ISO_ROOT/casper/initrd" "$REPO/overlay/usr/share/pixmaps/ubuntu-logo-text-dark.png" <<'PY'
import hashlib, subprocess, sys
data = open(sys.argv[1], "rb").read(); want = hashlib.sha256(open(sys.argv[2], "rb").read()).hexdigest()
def scan_cpio(buf):
    i = 0
    while i + 110 <= len(buf) and buf[i:i+6] == b"070701":
        namesize = int(buf[i+94:i+102], 16); filesize = int(buf[i+54:i+62], 16)
        name = buf[i+110:i+110+namesize-1].decode(errors="replace")
        body = i + 110 + namesize + ((4 - (110 + namesize) % 4) % 4)
        if name.endswith("pixmaps/ubuntu-logo-text-dark.png"):
            return hashlib.sha256(buf[body:body+filesize]).hexdigest()
        i = body + filesize + ((4 - filesize % 4) % 4)
    return None
got = None; pos = 0
while pos < len(data) and got is None:
    if data[pos:pos+6] == b"070701":
        got = scan_cpio(data[pos:])
        # advance past this segment: scan_cpio stops at its trailer; find next segment
        i = pos
        while i + 110 <= len(data) and data[i:i+6] == b"070701":
            namesize = int(data[i+94:i+102], 16); filesize = int(data[i+54:i+62], 16)
            name = data[i+110:i+110+namesize-1].decode(errors="replace")
            body = i + 110 + namesize + ((4 - (110 + namesize) % 4) % 4)
            i = body + filesize + ((4 - filesize % 4) % 4)
            if name == "TRAILER!!!": break
        pos = i
    elif data[pos] == 0:
        pos += 1
    else:
        tool = "zstd" if data[pos:pos+4] == b"\x28\xb5\x2f\xfd" else "gzip" if data[pos:pos+3] == b"\x1f\x8b\x08" else "xz"
        inner = subprocess.run([tool, "-dc"], input=data[pos:], capture_output=True).stdout
        got = scan_cpio(inner); break
assert got == want, f"initrd watermark hash mismatch: {got} != {want}"
print("initrd Plymouth watermark: evil-fox OK")
PY
ls -lh "$ISO"; echo "DONE: $ISO (evil-fox boot logo; backup: $ISO.pre-bootlogo.bak)"
