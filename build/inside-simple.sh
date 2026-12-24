#!/usr/bin/env bash
# Inside the builder container: build the SIMPLE Fox-Agentic-OS ISO.
# Near-stock Ubuntu 26.04.1 layers + tiny Fox overlay (branding, evil-fox boot
# logo, fox-den/agent scripts) + Fox sources bundled at /opt/fox-src.
# No toolchain is baked in — fox-postinstall installs it after install.
# Fresh mkisofs output (GPT hybrid like stock, boot files at low offsets,
# no file >= 4 GiB) -> /work/simple/out.iso
# Mounts: /work, /fox-build, /overlay, /src/{fox-services,Fox-Agent-Evals,FoxServicesSparkDash,catalog}, /cache
set -euo pipefail
SIM=/work/simple; ISO_ROOT="$SIM/iso-root"; CASPER="$ISO_ROOT/casper"
L_MIN="$SIM/layer-minimal"; L_STD="$SIM/layer-standard"
LT="python3 /fox-build/layer_tools.py"
rm -rf "$SIM"; mkdir -p "$ISO_ROOT" "$L_MIN" "$L_STD"
xorriso -osirrox on -indev /cache/ubuntu-26.04.1-desktop-amd64.iso -extract / "$ISO_ROOT" >/dev/null
unsquashfs -processors 4 -f -d "$L_MIN" "$CASPER/minimal.squashfs" >/dev/null
unsquashfs -processors 4 -f -d "$L_STD" "$CASPER/minimal.standard.squashfs" >/dev/null
DD_MIN_OLD="$($LT dedup-size "$L_MIN")"; DD_STD_OLD="$($LT dedup-size "$L_STD")"
A_MIN_OLD=$(cat "$CASPER/minimal.size"); A_STD_OLD=$(cat "$CASPER/minimal.standard.size"); A_STDEN_OLD=$(cat "$CASPER/minimal.standard.en.size")
B_MIN_OLD=$(stat -c %s "$CASPER/minimal.squashfs"); B_STD_OLD=$(stat -c %s "$CASPER/minimal.standard.squashfs"); B_STDEN_OLD=$(stat -c %s "$CASPER/minimal.standard.en.squashfs")

# --- stage: overlay + bundled Fox sources (/opt/fox-src) ---
STAGE="$SIM/stage"; mkdir -p "$STAGE/opt/fox-src"
rsync -a --exclude=.git --exclude=.env --exclude=data/ --exclude=__pycache__/ \
  --exclude='*.pyc' --exclude='*.db' --exclude=.trail --exclude=.claude --exclude=.gemini \
  /src/fox-services/ "$STAGE/opt/fox-src/fox-services/"
rsync -a --exclude=.git --exclude=.env --exclude=target/ --exclude=__pycache__/ \
  --exclude=.trail --exclude=.claude --exclude=data/ \
  /src/Fox-Agent-Evals/ "$STAGE/opt/fox-src/Fox-Agent-Evals/"
rsync -a --exclude=.git --exclude=.env --exclude=node_modules/ --exclude=.trail \
  --exclude=.claude --exclude=.gemini --exclude=.cursor --exclude=usage/ --exclude='config/*' \
  --exclude=__pycache__/ \
  /src/FoxServicesSparkDash/ "$STAGE/opt/fox-src/FoxServicesSparkDash/"
mkdir -p "$STAGE/opt/fox-src/Fox-Agent-Evals/data" "$STAGE/opt/fox-src/FoxServicesSparkDash/config" \
         "$STAGE/opt/fox-src/AI-Agents-Patterns/data"
cp -n /src/Fox-Agent-Evals/agents.json "$STAGE/opt/fox-src/Fox-Agent-Evals/data/agents.json" 2>/dev/null || true
touch "$STAGE/opt/fox-src/FoxServicesSparkDash/config/.gitkeep"
[ -d /src/catalog ] && rsync -a /src/catalog/ "$STAGE/opt/fox-src/AI-Agents-Patterns/data/" || true
cp -a /overlay/. "$STAGE/"
LEAK="$(find "$STAGE/opt/fox-src" "$STAGE/opt/fox" \( -name '.env' -o -name '.secrets-key' -o -name '*-secrets.json' -o -name 'fox-services-tokens.json' \) -print)"
[ -z "$LEAK" ] || { echo "SECRET FILES IN SIMPLE STAGE:"; echo "$LEAK"; exit 1; }
echo "simple stage payload: $(du -sh "$STAGE/opt" | cut -f1) (no secrets)"
$LT apply-layer "$STAGE" "$L_MIN"
$LT apply-layer "$STAGE" "$L_STD"
for L in "$L_MIN" "$L_STD"; do
  OSREL="$L/etc/os-release"
  [ -L "$OSREL" ] && OSREL="$(dirname "$OSREL")/$(readlink "$OSREL")" || true
  [ -f "$OSREL" ] || OSREL="$L/usr/lib/os-release"
  sed -i 's/^NAME=.*/NAME="Fox-Agentic-OS"/; s/^PRETTY_NAME=.*/PRETTY_NAME="Fox-Agentic-OS 26.04 LTS"/' "$OSREL" || true
  chmod +x "$L/usr/local/bin/fox-postinstall" "$L/usr/local/bin/fox-setup" "$L/usr/local/bin/fox-status" \
           "$L/usr/local/bin/fox-launch" "$L/usr/local/bin/fox-firstboot" "$L/usr/local/bin/fox-chat" \
           "$L/usr/local/bin/fox-den" "$L/opt/fox/fox-agent/fox_agent.py" "$L/opt/fox/fox-den/fox_den.py" \
           "$L/etc/update-motd.d/99-fox-os" 2>/dev/null || true
done

repack(){ mksquashfs "$1" "$2.new" -noappend -comp xz -b 131072 -quiet && mv "$2.new" "$2"; }
repack "$L_MIN" "$CASPER/minimal.squashfs"
repack "$L_STD" "$CASPER/minimal.standard.squashfs"
for f in minimal minimal.standard; do
  sz=$(stat -c %s "$CASPER/$f.squashfs"); echo "$f.squashfs bytes=$sz"
  [ "$sz" -lt 4294967296 ] || { echo "FAIL: $f.squashfs >= 4GiB" >&2; exit 1; }
done
printf '%s' "$(( A_MIN_OLD + $($LT dedup-size "$L_MIN") - DD_MIN_OLD ))" > "$CASPER/minimal.size"
printf '%s' "$(( A_STD_OLD + $($LT dedup-size "$L_STD") - DD_STD_OLD ))" > "$CASPER/minimal.standard.size"

# yaml sizes (contribution formula vs stock constants)
A_MIN=$(cat "$CASPER/minimal.size"); A_STD=$(cat "$CASPER/minimal.standard.size"); A_STDEN=$A_STDEN_OLD
B_MIN=$(stat -c %s "$CASPER/minimal.squashfs"); B_STD=$(stat -c %s "$CASPER/minimal.standard.squashfs"); B_STDEN=$B_STDEN_OLD
S_MIN_NEW=$A_MIN
S_DESK_NEW=$(( 8270364672 + (A_MIN-A_MIN_OLD) + (A_STD-A_STD_OLD) + (A_STDEN-A_STDEN_OLD) ))
VAR_MIN_NEW=$(( 3436847104 + (B_MIN-B_MIN_OLD) ))
VAR_STD_NEW=$(( 4934475776 + (B_MIN-B_MIN_OLD) + (B_STD-B_STD_OLD) + (B_STDEN-B_STDEN_OLD) ))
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

# ISO-tree branding: GRUB evil-fox theme + gfxmenu, Plymouth initrd watermark
mkdir -p "$ISO_ROOT/boot/grub/themes"
cp -a /overlay/usr/share/grub/themes/fox "$ISO_ROOT/boot/grub/themes/fox"
chmod u+w "$ISO_ROOT/boot/grub/grub.cfg" "$ISO_ROOT/.disk/info" 2>/dev/null || true
sed -i 's/Ubuntu 26.04/Fox-Agentic-OS 26.04/g; s/Ubuntu/Fox-Agentic-OS/g' "$ISO_ROOT/boot/grub/grub.cfg" 2>/dev/null || true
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
python3 /fox-build/patch-initrd.py "$CASPER/initrd" "$SIM/initrd.patched" --allow-missing \
  "usr/share/pixmaps/ubuntu-logo-text-dark.png=/overlay/usr/share/pixmaps/ubuntu-logo-text-dark.png" \
  "usr/share/pixmaps/ubuntu-logo-text.png=/overlay/usr/share/pixmaps/ubuntu-logo-text.png" \
  && mv "$SIM/initrd.patched" "$CASPER/initrd" || echo "WARN: initrd watermark patch failed"
printf 'Fox-Agentic-OS 26.04.1 LTS amd64\n' > "$ISO_ROOT/.disk/info"
( cd "$ISO_ROOT" && rm -f md5sum.txt && find . -type f -print0 | xargs -0 md5sum > md5sum.txt 2>/dev/null || true )

# fresh ISO (mkisofs, GPT hybrid like stock, boot files early)
dd if=/cache/ubuntu-26.04.1-desktop-amd64.iso of="$SIM/efi.img" bs=512 skip=12649996 count=10296 status=none
cp "$L_MIN/usr/lib/grub/i386-pc/boot_hybrid.img" "$SIM/boot_hybrid.img"
cp "$SIM/efi.img" "$ISO_ROOT/boot/grub/efi.img"
xorriso -as mkisofs -r -iso-level 3 -no-pad \
  -volid "Fox-Agentic-OS-26.04.1 amd64" \
  --protective-msdos-label \
  --grub2-mbr "$SIM/boot_hybrid.img" \
  -isohybrid-gpt-basdat \
  -append_partition 2 0xef "$SIM/efi.img" \
  -appended_part_as_gpt \
  -partition_offset 16 \
  -c boot/catalog -b boot/grub/i386-pc/eltorito.img -no-emul-boot -boot-load-size 4 -boot-info-table \
  -eltorito-alt-boot -e boot/grub/efi.img -no-emul-boot \
  --sort-weight-patterns /fox-build/sort-patterns.txt \
  -o "$SIM/out.iso" "$ISO_ROOT" 2>&1 | tail -2
echo "INSIDE-SIMPLE DONE"
ls -lh "$SIM/out.iso"
