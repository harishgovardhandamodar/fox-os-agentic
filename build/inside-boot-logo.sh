#!/usr/bin/env bash
# Inside the builder container: evil-fox boot logo pass over the built ISO.
#  - GRUB live menu: fox gfxmenu theme (boot/grub/themes/fox) + gfxterm in grub.cfg
#  - Plymouth: evil-fox replaces ubuntu-logo-text*.png in both install layers
#    and inside the live initrd (cpio member patch, byte-preserving elsewhere)
#  - Installed system: grub theme + GRUB_THEME default shipped in the layers
# Mounts: /work, /fox-build, /overlay, /iso/os.iso
set -euo pipefail
BL=/work/bootlogo; ISO_ROOT="$BL/iso-root"; CASPER="$ISO_ROOT/casper"
L_MIN="$BL/layer-minimal"; L_STD="$BL/layer-standard"
LT="python3 /fox-build/layer_tools.py"
rm -rf "$BL"; mkdir -p "$ISO_ROOT" "$L_MIN" "$L_STD"
xorriso -osirrox on -indev /iso/os.iso -extract / "$ISO_ROOT" >/dev/null
unsquashfs -f -d "$L_MIN" "$CASPER/minimal.squashfs" >/dev/null
unsquashfs -f -d "$L_STD" "$CASPER/minimal.standard.squashfs" >/dev/null
DD_MIN_OLD="$($LT dedup-size "$L_MIN")"; DD_STD_OLD="$($LT dedup-size "$L_STD")"
MIN_SIZE_OLD="$(cat "$CASPER/minimal.size")"; STD_SIZE_OLD="$(cat "$CASPER/minimal.standard.size")"

# stage only the boot-logo paths from the overlay
STAGE="$BL/stage"; mkdir -p "$STAGE"
for p in usr/share/grub/themes/fox boot/grub/themes/fox usr/share/pixmaps/ubuntu-logo-text-dark.png usr/share/pixmaps/ubuntu-logo-text.png etc/default/grub.d/fox.cfg; do
  mkdir -p "$STAGE/$(dirname "$p")"; cp -a "/overlay/$p" "$STAGE/$p"
done
$LT apply-layer "$STAGE" "$L_MIN"
$LT apply-layer "$STAGE" "$L_STD"
repack(){ mksquashfs "$1" "$2.new" -noappend -comp xz -b 131072 -quiet && mv "$2.new" "$2"; }
repack "$L_MIN" "$CASPER/minimal.squashfs"
repack "$L_STD" "$CASPER/minimal.standard.squashfs"
printf '%s' "$(( MIN_SIZE_OLD + $($LT dedup-size "$L_MIN") - DD_MIN_OLD ))" > "$CASPER/minimal.size"
printf '%s' "$(( STD_SIZE_OLD + $($LT dedup-size "$L_STD") - DD_STD_OLD ))" > "$CASPER/minimal.standard.size"

# ISO GRUB theme + gfxterm activation
mkdir -p "$ISO_ROOT/boot/grub/themes"
cp -a /overlay/usr/share/grub/themes/fox "$ISO_ROOT/boot/grub/themes/fox"
python3 - "$ISO_ROOT/boot/grub/grub.cfg" <<'PY'
import sys
p = sys.argv[1]; s = open(p).read()
gfx = ("insmod gfxterm\ninsmod png\n"
       "set theme=$prefix/themes/fox/theme.txt\nexport theme\nterminal_output gfxterm\n")
if "themes/fox/theme.txt" not in s:
    s = s.replace("loadfont unicode\n", "loadfont unicode\n" + gfx, 1)
    open(p, "w").write(s)
print("grub.cfg: evil-fox gfxmenu enabled")
PY

# live initrd Plymouth watermark patch
python3 /fox-build/patch-initrd.py "$CASPER/initrd" "$BL/initrd.new" --allow-missing \
  "usr/share/pixmaps/ubuntu-logo-text-dark.png=/overlay/usr/share/pixmaps/ubuntu-logo-text-dark.png" \
  "usr/share/pixmaps/ubuntu-logo-text.png=/overlay/usr/share/pixmaps/ubuntu-logo-text.png"
mv "$BL/initrd.new" "$CASPER/initrd"

( cd "$ISO_ROOT" && rm -f md5sum.txt && find . -type f -print0 | xargs -0 md5sum > md5sum.txt 2>/dev/null || true )
{ echo casper/minimal.squashfs; echo casper/minimal.standard.squashfs
  echo casper/minimal.size; echo casper/minimal.standard.size; echo casper/initrd
  echo boot/grub/grub.cfg; find "$ISO_ROOT/boot/grub/themes/fox" -type f | sed "s#$ISO_ROOT/##"
  echo md5sum.txt; } > /work/bootlogo-map-relpaths.txt
echo "INSIDE-BOOT-LOGO DONE"
