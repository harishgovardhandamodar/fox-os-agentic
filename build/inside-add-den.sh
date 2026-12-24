#!/usr/bin/env bash
# Inside the builder container: apply the current repo overlay/ (incl. Fox Den)
# onto both install layers of an already-built Fox-Agentic-OS ISO.
# Mounts: /work, /fox-build (ro), /overlay (ro), /iso/os.iso (ro)
set -euo pipefail
DEN=/work/den; ISO_ROOT="$DEN/iso-root"; CASPER="$ISO_ROOT/casper"
L_MIN="$DEN/layer-minimal"; L_STD="$DEN/layer-standard"; MT="$DEN/merged"
LT="python3 /fox-build/layer_tools.py"
rm -rf "$DEN"; mkdir -p "$ISO_ROOT" "$L_MIN" "$L_STD"
xorriso -osirrox on -indev /iso/os.iso -extract / "$ISO_ROOT" >/dev/null 2>&1
unsquashfs -f -d "$L_MIN" "$CASPER/minimal.squashfs" >/dev/null
unsquashfs -f -d "$L_STD" "$CASPER/minimal.standard.squashfs" >/dev/null
DD_MIN_OLD="$($LT dedup-size "$L_MIN")"; DD_STD_OLD="$($LT dedup-size "$L_STD")"
$LT apply-layer /overlay "$L_MIN"
$LT apply-layer /overlay "$L_STD"
for L in "$L_MIN" "$L_STD"; do
  chmod +x "$L/usr/local/bin/fox-den" "$L/usr/local/bin/fox-chat" "$L/usr/local/bin/fox-setup" \
           "$L/usr/local/bin/fox-status" "$L/usr/local/bin/fox-launch" "$L/usr/local/bin/fox-firstboot" \
           "$L/opt/fox/fox-den/fox_den.py" "$L/opt/fox/fox-agent/fox_agent.py" 2>/dev/null || true
done
# Recompile the dconf system database with the new defaults (best effort;
# fox-firstboot also runs `dconf update` on the installed system).
mkdir -p "$MT"; cp -al "$L_MIN/." "$MT/"
$LT apply-layer "$L_STD" "$MT"
chroot "$MT" /usr/bin/dconf update >/dev/null 2>&1 || echo "WARN: chroot dconf update failed (firstboot will retry)"
for L in "$L_MIN" "$L_STD"; do
  [ -f "$MT/etc/dconf/db/local" ] && cp "$MT/etc/dconf/db/local" "$L/etc/dconf/db/local" || true
done
repack(){ mksquashfs "$1" "$2.new" -noappend -comp xz -b 131072 -quiet && mv "$2.new" "$2"; }
repack "$L_MIN" "$CASPER/minimal.squashfs"
repack "$L_STD" "$CASPER/minimal.standard.squashfs"
printf '%s' "$(( $(cat "$CASPER/minimal.size") + $($LT dedup-size "$L_MIN") - DD_MIN_OLD ))" > "$CASPER/minimal.size"
printf '%s' "$(( $(cat "$CASPER/minimal.standard.size") + $($LT dedup-size "$L_STD") - DD_STD_OLD ))" > "$CASPER/minimal.standard.size"
( cd "$ISO_ROOT" && rm -f md5sum.txt && find . -type f -print0 | xargs -0 md5sum > md5sum.txt 2>/dev/null || true )
cat > /work/den-map-relpaths.txt <<EOF
casper/minimal.squashfs
casper/minimal.standard.squashfs
casper/minimal.size
casper/minimal.standard.size
casper/minimal.manifest.full
casper/minimal.standard.manifest.full
md5sum.txt
EOF
echo "INSIDE-ADD-DEN DONE"
