#!/usr/bin/env bash
# Inside the builder container. One pass over the built ISO:
#  1. Slim minimal.standard.squashfs: rebuild it from stock so it only carries
#     delta entries for paths that exist in stock standard (net-new Fox files
#     stay in the common minimal layer only — no cross-layer duplication).
#  2. Apply the current repo overlay/ (Fox Den etc.) to both common layers.
#  3. Recompile dconf defaults, repack, update .size/manifest, write the
#     xorriso replay map to /work/fix-map-relpaths.txt.
# Mounts: /work (build trees), /fox-build, /overlay, /iso/base.iso, /iso/os.iso
set -euo pipefail
FIX=/work/fix; ISO_ROOT="$FIX/iso-root"; CASPER="$ISO_ROOT/casper"
L_MIN="$FIX/layer-minimal"; L_STD="$FIX/layer-standard"; MT="$FIX/merged"
LT="python3 /fox-build/layer_tools.py"
rm -rf "$FIX"; mkdir -p "$ISO_ROOT" "$L_MIN" "$L_STD"
xorriso -osirrox on -indev /iso/os.iso -extract / "$ISO_ROOT" >/dev/null
mkdir -p "$FIX/base-std" "$FIX/base-size"
xorriso -osirrox on -indev /iso/base.iso -extract /casper/minimal.standard.squashfs "$FIX/base-std/minimal.standard.squashfs" >/dev/null
unsquashfs -f -d "$L_STD" "$FIX/base-std/minimal.standard.squashfs" >/dev/null
unsquashfs -f -d "$L_MIN" "$CASPER/minimal.squashfs" >/dev/null
echo "ollama in merged-fox: $(ls /work/merged-fox/usr/local/bin/ollama 2>/dev/null; ls -d /work/merged-fox/usr/local/lib/ollama 2>/dev/null)"
DD_STD_STOCK="$($LT dedup-size "$L_STD")"; DD_MIN_BUILT="$($LT dedup-size "$L_MIN")"
MIN_SIZE_OLD="$(cat "$CASPER/minimal.size")"
xorriso -osirrox on -indev /iso/base.iso -extract /casper/minimal.standard.size "$FIX/base-size/minimal.standard.size" >/dev/null
STD_SIZE_STOCK="$(cat "$FIX/base-size/minimal.standard.size")"

# 1. slim standard layer = subset delta + status merge
$LT filter-existing /work/delta.list "$L_STD" "$FIX/delta-standard.list"
mkdir -p "$FIX/stage-std"
rsync -a --files-from="$FIX/delta-standard.list" /work/merged-fox/ "$FIX/stage-std/" 2>/dev/null || true
$LT apply-layer "$FIX/stage-std" "$L_STD"
$LT merge-status "$L_STD/var/lib/dpkg/status" /work/merged-fox/var/lib/dpkg/status /work/stock-merged.status "$FIX/merged.status.tmp"
cp "$FIX/merged.status.tmp" "$L_STD/var/lib/dpkg/status"

# 2. Fox Den overlay on both layers
$LT apply-layer /overlay "$L_MIN"
$LT apply-layer /overlay "$L_STD"
for L in "$L_MIN" "$L_STD"; do
  chmod +x "$L/usr/local/bin/fox-den" "$L/usr/local/bin/fox-chat" "$L/usr/local/bin/fox-setup" \
           "$L/usr/local/bin/fox-status" "$L/usr/local/bin/fox-launch" "$L/usr/local/bin/fox-firstboot" \
           "$L/opt/fox/fox-den/fox_den.py" "$L/opt/fox/fox-agent/fox_agent.py" 2>/dev/null || true
done

# 3. dconf recompile on a merged temp view (hardlink copy of minimal + standard)
mkdir -p "$MT"; cp -al "$L_MIN/." "$MT/"
$LT apply-layer "$L_STD" "$MT"
chroot "$MT" /usr/bin/dconf update >/dev/null 2>&1 || echo "WARN: chroot dconf update failed (firstboot retries)"
for L in "$L_MIN" "$L_STD"; do
  [ -f "$MT/etc/dconf/db/local" ] && cp "$MT/etc/dconf/db/local" "$L/etc/dconf/db/local" || true
done

repack(){ mksquashfs "$1" "$2.new" -noappend -comp xz -b 131072 -quiet && mv "$2.new" "$2"; }
repack "$L_MIN" "$CASPER/minimal.squashfs"
repack "$L_STD" "$CASPER/minimal.standard.squashfs"
printf '%s' "$(( MIN_SIZE_OLD + $($LT dedup-size "$L_MIN") - DD_MIN_BUILT ))" > "$CASPER/minimal.size"
printf '%s' "$(( STD_SIZE_STOCK + $($LT dedup-size "$L_STD") - DD_STD_STOCK ))" > "$CASPER/minimal.standard.size"
$LT manifest "$L_STD/var/lib/dpkg/status" "$CASPER/minimal.standard.manifest.full"
( cd "$ISO_ROOT" && rm -f md5sum.txt && find . -type f -print0 | xargs -0 md5sum > md5sum.txt 2>/dev/null || true )
cat > /work/fix-map-relpaths.txt <<EOF
casper/minimal.squashfs
casper/minimal.standard.squashfs
casper/minimal.size
casper/minimal.standard.size
casper/minimal.standard.manifest.full
md5sum.txt
EOF
echo "INSIDE-FIX-DEN DONE"
ls -lh "$CASPER/minimal.squashfs" "$CASPER/minimal.standard.squashfs"
