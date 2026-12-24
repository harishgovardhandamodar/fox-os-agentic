#!/usr/bin/env bash
# Inside the builder container: recompute install-sources.yaml sizes with the
# contribution formula (stock size + .size/B deltas of the repacked layers)
# and patch them in the ISO tree. Mounts: /work, /iso/os.iso, /iso/base.iso
set -euo pipefail
FS=/work/fixesizes; ISO_ROOT="$FS/iso-root"; CASPER="$ISO_ROOT/casper"
rm -rf "$FS"; mkdir -p "$ISO_ROOT"
xorriso -osirrox on -indev /iso/os.iso -extract / "$ISO_ROOT" >/dev/null
# current layer .size (A) and compressed sizes (B) from the built ISO
A_MIN=$(cat "$CASPER/minimal.size"); A_STD=$(cat "$CASPER/minimal.standard.size"); A_STDEN=$(cat "$CASPER/minimal.standard.en.size")
B_MIN=$(stat -c %s "$CASPER/minimal.squashfs"); B_STD=$(stat -c %s "$CASPER/minimal.standard.squashfs"); B_STDEN=$(stat -c %s "$CASPER/minimal.standard.en.squashfs")
# stock constants (Ubuntu 26.04.1 official ISO)
SA_MIN=6506545152; SA_STD=3443830784; SA_STDEN=58970112
SB_MIN=3432136704; SB_STD=590053376; SB_STDEN=2973696
S_MIN_NEW=$A_MIN
S_DESK_NEW=$(( 8270364672 + (A_MIN-SA_MIN) + (A_STD-SA_STD) + (A_STDEN-SA_STDEN) ))
VAR_MIN_NEW=$(( 3436847104 + (B_MIN-SB_MIN) ))
VAR_STD_NEW=$(( 4934475776 + (B_MIN-SB_MIN) + (B_STD-SB_STD) + (B_STDEN-SB_STDEN) ))
echo "sizes: S_min=$S_MIN_NEW S_desktop=$S_DESK_NEW var_min=$VAR_MIN_NEW var_std=$VAR_STD_NEW"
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
print("install-sources.yaml sizes patched")
PY
( cd "$ISO_ROOT" && rm -f md5sum.txt && find . -type f -print0 | xargs -0 md5sum > md5sum.txt 2>/dev/null || true )
printf 'casper/install-sources.yaml\nmd5sum.txt\n' > /work/fixesizes-map-relpaths.txt
echo "INSIDE-FIX-SIZES DONE"
