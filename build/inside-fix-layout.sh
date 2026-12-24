#!/usr/bin/env bash
# Inside the builder container: fix the ISO layout for VirtualBox/booters.
#  1. Move large delta groups (ollama libs, npm agent CLIs, Go, Rust) from the
#     minimal layer to the standard layer so NO squashfs file exceeds the
#     ISO9660 4 GiB single-extent limit; drop the cargo registry cache.
#     Minimal-layer dpkg status is pruned of the moved dpkg packages.
#  2. Repack both layers, update .size files + install-sources.yaml sizes.
#  3. Rebuild the ISO fresh (mkisofs, GPT hybrid like stock) with sort
#     weights so boot-critical casper files sit at low offsets (< 8 GB),
#     instead of xorriso-replay appends that pushed files to 8.9 GB.
# Mounts: /work, /fox-build, /iso/os.iso, /cache (stock ISO for efi.img)
set -euo pipefail
FL=/work/fixlayout; ISO_ROOT="$FL/iso-root"; CASPER="$ISO_ROOT/casper"
L_MIN="$FL/layer-minimal"; L_STD="$FL/layer-standard"
LT="python3 /fox-build/layer_tools.py"
rm -rf "$FL"; mkdir -p "$ISO_ROOT" "$L_MIN" "$L_STD"
xorriso -osirrox on -indev /iso/os.iso -extract / "$ISO_ROOT" >/dev/null
unsquashfs -processors 4 -f -d "$L_MIN" "$CASPER/minimal.squashfs" >/dev/null
unsquashfs -processors 4 -f -d "$L_STD" "$CASPER/minimal.standard.squashfs" >/dev/null
DD_MIN_OLD="$($LT dedup-size "$L_MIN")"; DD_STD_OLD="$($LT dedup-size "$L_STD")"
A_MIN_OLD=$(cat "$CASPER/minimal.size"); A_STD_OLD=$(cat "$CASPER/minimal.standard.size")

# --- move large delta groups minimal -> standard; drop cargo cache ---
STAGE="$FL/stage"; mkdir -p "$STAGE"
MOVED=""
for p in usr/local/lib/ollama usr/local/lib/node_modules usr/lib/go usr/lib/go-1.26 \
         usr/lib/rustlib usr/lib/llvm-21 usr/bin/rustc usr/bin/cargo usr/bin/rustdoc; do
  if [ -e "$L_MIN/$p" ] || [ -L "$L_MIN/$p" ]; then
    mkdir -p "$STAGE/$(dirname "$p")"; cp -a "$L_MIN/$p" "$STAGE/$p"
    rm -rf "$L_MIN/$p"; MOVED="$MOVED $p"; echo "moved $p -> standard layer"
  fi
done
rm -rf "$L_MIN/opt/fox/.cargo-home"
$LT apply-layer "$STAGE" "$L_STD"

# --- prune moved dpkg packages from the minimal layer status ---
python3 - "$L_MIN" "$MOVED" <<'PY'
import glob, os, sys
root, moved = sys.argv[1], sys.argv[2].split()
pkgs = set()
for p in moved:
    for lst in glob.glob(f"{root}/var/lib/dpkg/info/*.list"):
        try:
            if any(line.rstrip() == "/" + p or line.startswith("/" + p + "/") for line in open(lst)):
                base = os.path.basename(lst)[:-len(".list")]
                pkgs.add(base.split(":")[0])
        except Exception:
            pass
status = f"{root}/var/lib/dpkg/status"
stanzas, cur = [], []
for line in open(status, errors="replace"):
    if line.strip() or cur: cur.append(line)
    if not line.strip() and cur: stanzas.append(cur); cur = []
if cur: stanzas.append(cur)
def pkg_of(lines):
    for ln in lines:
        if ln.startswith("Package: "): return ln[9:].strip()
    return ""
# .list files for delta packages may be absent in the layer (var/lib/dpkg was
# excluded from the delta), so also prune by package-name prefix for the
# moved groups (golang/rustc/cargo/llvm-21).
for s in stanzas:
    p = pkg_of(s)
    if p.startswith(("golang", "rustc", "cargo", "llvm-21")): pkgs.add(p)
print("pruning dpkg stanzas from minimal layer:", sorted(pkgs))
kept = [s for s in stanzas if pkg_of(s) not in pkgs]
open(status, "w").write("\n".join("".join(s).rstrip("\n") for s in kept) + "\n")
for pkg in pkgs:
    for f in glob.glob(f"{root}/var/lib/dpkg/info/{pkg}.*") + glob.glob(f"{root}/var/lib/dpkg/info/{pkg}:*"):
        os.path.exists(f) and os.remove(f)
PY

repack(){ mksquashfs "$1" "$2.new" -noappend -comp xz -b 131072 -quiet && mv "$2.new" "$2"; }
repack "$L_MIN" "$CASPER/minimal.squashfs"
repack "$L_STD" "$CASPER/minimal.standard.squashfs"
for f in minimal minimal.standard; do
  sz=$(stat -c %s "$CASPER/$f.squashfs")
  echo "$f.squashfs bytes=$sz limit-ok=$([ "$sz" -lt 4294967296 ] && echo yes || echo NO)"
  [ "$sz" -lt 4294967296 ] || { echo "FAIL: $f.squashfs still >= 4GiB" >&2; exit 1; }
done
printf '%s' "$(( A_MIN_OLD + $($LT dedup-size "$L_MIN") - DD_MIN_OLD ))" > "$CASPER/minimal.size"
printf '%s' "$(( A_STD_OLD + $($LT dedup-size "$L_STD") - DD_STD_OLD ))" > "$CASPER/minimal.standard.size"

# --- yaml sizes (contribution formula, stock 26.04.1 constants) ---
A_MIN=$(cat "$CASPER/minimal.size"); A_STD=$(cat "$CASPER/minimal.standard.size"); A_STDEN=$(cat "$CASPER/minimal.standard.en.size")
B_MIN=$(stat -c %s "$CASPER/minimal.squashfs"); B_STD=$(stat -c %s "$CASPER/minimal.standard.squashfs"); B_STDEN=$(stat -c %s "$CASPER/minimal.standard.en.squashfs")
S_MIN_NEW=$A_MIN
S_DESK_NEW=$(( 8270364672 + (A_MIN-6506545152) + (A_STD-3443830784) + (A_STDEN-58970112) ))
VAR_MIN_NEW=$(( 3436847104 + (B_MIN-3432136704) ))
VAR_STD_NEW=$(( 4934475776 + (B_MIN-3432136704) + (B_STD-590053376) + (B_STDEN-2973696) ))
python3 - "$CASPER/install-sources.yaml" "$S_MIN_NEW" "$S_DESK_NEW" "$VAR_MIN_NEW" "$VAR_STD_NEW" <<'PY'
import re, sys
path, s_min, s_desk, v_min, v_std = sys.argv[1], *map(int, sys.argv[2:6])
out, src_path, var_path = [], None, None
for line in open(path).read().splitlines():
    m = re.match(r"^  path: (\S+\.squashfs)\s*$", line)
    if m: src_path = m.group(1)
    m = re.match(r"^      path: (\S+\.squashfs)\s*$", line)
    if m: var_path = m.group(1)
    if re.match(r"^  size: \d+\s*$", line):
        if src_path == "minimal.squashfs": line = f"  size: {s_min}"
        elif src_path == "minimal.standard.squashfs": line = f"  size: {s_desk}"
    elif re.match(r"^      size: \d+\s*$", line):
        if var_path in ("minimal.squashfs", "minimal.enhanced-secureboot.squashfs"): line = f"      size: {v_min}"
        elif var_path in ("minimal.standard.squashfs", "minimal.standard.enhanced-secureboot.squashfs"): line = f"      size: {v_std}"
    out.append(line)
open(path, "w").write("\n".join(out) + "\n")
print("yaml sizes patched")
PY
( cd "$ISO_ROOT" && rm -f md5sum.txt && find . -type f -print0 | xargs -0 md5sum > md5sum.txt 2>/dev/null || true )

# --- fresh ISO (mkisofs, GPT hybrid like stock, boot files early) ---
dd if=/cache/ubuntu-26.04.1-desktop-amd64.iso of="$FL/efi.img" bs=512 skip=12649996 count=10296 status=none
cp "$L_MIN/usr/lib/grub/i386-pc/boot_hybrid.img" "$FL/boot_hybrid.img"
cp "$FL/efi.img" "$ISO_ROOT/boot/grub/efi.img"
xorriso -as mkisofs -r -iso-level 3 -no-pad \
  -volid "Fox-Agentic-OS-26.04.1 amd64" \
  --protective-msdos-label \
  --grub2-mbr "$FL/boot_hybrid.img" \
  -isohybrid-gpt-basdat \
  -append_partition 2 0xef "$FL/efi.img" \
  -appended_part_as_gpt \
  -partition_offset 16 \
  -c boot/catalog -b boot/grub/i386-pc/eltorito.img -no-emul-boot -boot-load-size 4 -boot-info-table \
  -eltorito-alt-boot -e boot/grub/efi.img -no-emul-boot \
  --sort-weight-patterns /fox-build/sort-patterns.txt \
  -o "$FL/fixed.iso" "$ISO_ROOT" 2>&1 | tail -2
echo "INSIDE-FIX-LAYOUT DONE"
ls -lh "$FL/fixed.iso"
