#!/usr/bin/env bash
# Runs INSIDE the privileged builder container (root). Mounts:
#   /work            host work/ dir (iso-root + all layer trees)
#   /src/fox-services /src/Fox-Agent-Evals /src/FoxServicesSparkDash (ro)
#   /src/catalog     AI-Agents-Patterns/data (ro, optional)
#   /fox-build       repo build/ (ro)        /overlay  repo overlay/ (ro)
# Env: SKIP_CHROOT=1 to skip the apt toolchain bake-in.
set -euo pipefail
WORK=/work; ISO_ROOT="$WORK/iso-root"; CASPER="$ISO_ROOT/casper"
L_MIN="$WORK/layer-minimal"; L_STD="$WORK/layer-standard"
MERGED_STOCK="$WORK/merged-stock"; MERGED_FOX="$WORK/merged-fox"
LT="python3 /fox-build/layer_tools.py"
MAP_FILE="$WORK/xorriso-map-relpaths.txt"; : > "$MAP_FILE"
map_rel(){ echo "${1#$ISO_ROOT/}" >> "$MAP_FILE"; }
step(){ printf '\n===== [%s/9] %s =====\n' "$1" "$2"; }
repack(){ mksquashfs "$1" "$2.new" -noappend -comp xz -b 131072 -quiet && mv "$2.new" "$2"; }

step 3 "Unpack install layers + build merged stock rootfs (as root: dev nodes + xattrs preserved)"
rm -rf "$L_MIN" "$L_STD" "$MERGED_STOCK" "$MERGED_FOX" "$WORK/layer-standard-en" "$WORK/delta-stage"
mkdir -p "$L_MIN" "$L_STD" "$MERGED_STOCK"
unsquashfs -f -d "$L_MIN" "$CASPER/minimal.squashfs" >/dev/null
unsquashfs -f -d "$L_STD" "$CASPER/minimal.standard.squashfs" >/dev/null
$LT apply-layer "$L_MIN" "$MERGED_STOCK"
$LT apply-layer "$L_STD" "$MERGED_STOCK"
if [ -f "$CASPER/minimal.standard.en.squashfs" ]; then
  unsquashfs -f -d "$WORK/layer-standard-en" "$CASPER/minimal.standard.en.squashfs" >/dev/null
  $LT apply-layer "$WORK/layer-standard-en" "$MERGED_STOCK"
fi
cp -a "$MERGED_STOCK/var/lib/dpkg/status" "$WORK/stock-merged.status"
$LT dedup-size "$L_MIN" > "$WORK/dedup-stock-minimal"
$LT dedup-size "$L_STD" > "$WORK/dedup-stock-standard"
cp "$CASPER/minimal.size" "$WORK/minimal.size.stock" 2>/dev/null || echo 6506545152 > "$WORK/minimal.size.stock"
cp "$CASPER/minimal.standard.size" "$WORK/minimal.standard.size.stock" 2>/dev/null || echo 3443830784 > "$WORK/minimal.standard.size.stock"
cp "$CASPER/minimal.standard.en.size" "$WORK/A-stock-standard-en" 2>/dev/null || echo 58970112 > "$WORK/A-stock-standard-en"
stat -c %s "$CASPER/minimal.squashfs" > "$WORK/B-stock-minimal" 2>/dev/null || echo 3432136704 > "$WORK/B-stock-minimal"
stat -c %s "$CASPER/minimal.standard.squashfs" > "$WORK/B-stock-standard" 2>/dev/null || echo 590053376 > "$WORK/B-stock-standard"
stat -c %s "$CASPER/minimal.standard.en.squashfs" > "$WORK/B-stock-standard-en" 2>/dev/null || echo 2973696 > "$WORK/B-stock-standard-en"
echo "merged stock: $(du -sh "$MERGED_STOCK" | cut -f1)"
mkdir -p "$MERGED_FOX"; cp -a "$MERGED_STOCK/." "$MERGED_FOX/"

step 4 "Fox payloads -> /opt/fox in merged rootfs (no secrets/.git/caches)"
mkdir -p "$MERGED_FOX/opt/fox"
rsync -a --exclude=.git --exclude=.env --exclude=data/ --exclude=__pycache__/ \
  --exclude='*.pyc' --exclude='*.db' --exclude=.trail --exclude=.claude --exclude=.gemini \
  /src/fox-services/ "$MERGED_FOX/opt/fox/fox-services/"
rsync -a --exclude=.git --exclude=.env --exclude=target/ --exclude=__pycache__/ \
  --exclude=.trail --exclude=.claude --exclude=data/ \
  /src/Fox-Agent-Evals/ "$MERGED_FOX/opt/fox/Fox-Agent-Evals/"
rsync -a --exclude=.git --exclude=.env --exclude=node_modules/ --exclude=.trail \
  --exclude=.claude --exclude=.gemini --exclude=.cursor --exclude=usage/ --exclude='config/*' \
  --exclude=__pycache__/ \
  /src/FoxServicesSparkDash/ "$MERGED_FOX/opt/fox/FoxServicesSparkDash/"
mkdir -p "$MERGED_FOX/opt/fox/Fox-Agent-Evals/data" "$MERGED_FOX/opt/fox/FoxServicesSparkDash/config" \
         "$MERGED_FOX/opt/fox/data/fox-services" "$MERGED_FOX/opt/fox/data/agent-evals" \
         "$MERGED_FOX/opt/fox/data/foxdash-config" "$MERGED_FOX/opt/fox/workbook" \
         "$MERGED_FOX/opt/fox/AI-Agents-Patterns/data"
cp -n /src/Fox-Agent-Evals/agents.json "$MERGED_FOX/opt/fox/Fox-Agent-Evals/data/agents.json" 2>/dev/null || true
touch "$MERGED_FOX/opt/fox/FoxServicesSparkDash/config/.gitkeep" "$MERGED_FOX/opt/fox/workbook/.gitkeep" \
      "$MERGED_FOX/opt/fox/AI-Agents-Patterns/data/.gitkeep"
[ -d /src/catalog ] && rsync -a /src/catalog/ "$MERGED_FOX/opt/fox/AI-Agents-Patterns/data/" || true
LEAK="$(find "$MERGED_FOX/opt/fox" \( -name '.env' -o -name '.secrets-key' -o -name '*-secrets.json' \
        -o -name 'fox-services-tokens.json' \) -print)"
[ -z "$LEAK" ] || { echo "SECRET FILES LEAKED INTO PAYLOAD:"; echo "$LEAK"; exit 1; }
echo "payload (no .env/secrets): $(du -sh "$MERGED_FOX/opt/fox" | cut -f1)"

step 5 "Fox overlay (theme, launchers, units, scripts) + os-release branding"
$LT apply-layer /overlay "$MERGED_FOX"
OSREL="$MERGED_FOX/etc/os-release"
[ -L "$OSREL" ] && OSREL="$(dirname "$OSREL")/$(readlink "$OSREL")" || true
[ -f "$OSREL" ] || OSREL="$MERGED_FOX/usr/lib/os-release"
sed -i 's/^NAME=.*/NAME="Fox-Agentic-OS"/; s/^PRETTY_NAME=.*/PRETTY_NAME="Fox-Agentic-OS 26.04 LTS"/' "$OSREL" || true
chmod +x "$MERGED_FOX/usr/local/bin/fox-setup" "$MERGED_FOX/usr/local/bin/fox-status" \
         "$MERGED_FOX/usr/local/bin/fox-launch" "$MERGED_FOX/usr/local/bin/fox-firstboot" \
         "$MERGED_FOX/usr/local/bin/fox-chat" "$MERGED_FOX/etc/update-motd.d/99-fox-os" 2>/dev/null || true

step 6 "Chroot customize merged rootfs (apt toolchain, agent CLIs, caches)"
if [ "${SKIP_CHROOT:-0}" = 1 ]; then
  echo "SKIP_CHROOT=1 — toolchain not baked in (fox-setup installs it on first boot)"
else
  mount --bind /proc "$MERGED_FOX/proc"
  mount --bind /sys  "$MERGED_FOX/sys"
  mount --bind /dev  "$MERGED_FOX/dev"
  cp /etc/resolv.conf "$MERGED_FOX/etc/resolv.conf"
  cp /fox-build/customize-in-chroot.sh "$MERGED_FOX/tmp/fox-customize.sh"; chmod +x "$MERGED_FOX/tmp/fox-customize.sh"
  set +e; chroot "$MERGED_FOX" /bin/bash /tmp/fox-customize.sh 2>&1 | tee "$WORK/customize.log"; rc=${PIPESTATUS[0]}
  rm -f "$MERGED_FOX/tmp/fox-customize.sh"
  set -e
  umount "$MERGED_FOX/dev" "$MERGED_FOX/sys" "$MERGED_FOX/proc" 2>/dev/null || true
  rm -f "$MERGED_FOX/etc/resolv.conf"
  [ "$rc" = 0 ] || { echo "customize-in-chroot failed rc=$rc" >&2; exit $rc; }
fi

step 7 "Delta vs stock -> minimal + standard layers; merge dpkg status into every layer"
$LT delta-list "$MERGED_STOCK" "$MERGED_FOX" "$WORK/delta.list" "$WORK/deletions.list" | tee "$WORK/delta.log"
if [ -s "$WORK/deletions.list" ]; then
  echo "NOTE deleted-vs-stock files (lower layers may resurrect; see work/deletions.list):"; head -40 "$WORK/deletions.list" || true
fi
mkdir -p "$WORK/delta-stage"
rsync -a --files-from="$WORK/delta.list" "$MERGED_FOX/" "$WORK/delta-stage/" 2>/dev/null || true
# Full delta goes in the common minimal layer (present in every install
# stack); the standard layer only gets delta entries for paths that already
# exist in stock standard (upgrades/overrides) — net-new files arrive via
# minimal underneath, so nothing is duplicated across layers.
$LT apply-layer "$WORK/delta-stage" "$L_MIN"
$LT filter-existing "$WORK/delta.list" "$L_STD" "$WORK/delta-standard.list"
mkdir -p "$WORK/delta-stage-standard"
rsync -a --files-from="$WORK/delta-standard.list" "$MERGED_FOX/" "$WORK/delta-stage-standard/" 2>/dev/null || true
$LT apply-layer "$WORK/delta-stage-standard" "$L_STD"
FOX_STATUS="$MERGED_FOX/var/lib/dpkg/status"
[ -f "$FOX_STATUS" ] || FOX_STATUS="$WORK/stock-merged.status"
for L in "$L_MIN" "$L_STD"; do
  $LT merge-status "$L/var/lib/dpkg/status" "$FOX_STATUS" "$WORK/stock-merged.status" "$WORK/merged.status.tmp"
  cp "$WORK/merged.status.tmp" "$L/var/lib/dpkg/status"
done
for SQ in "$CASPER"/*.squashfs; do
  case "$(basename "$SQ")" in minimal.squashfs|minimal.standard.squashfs) continue;; esac
  TMP="$WORK/layer-fix"; rm -rf "$TMP"; mkdir -p "$TMP"
  unsquashfs -f -d "$TMP" "$SQ" >/dev/null 2>&1 || continue
  [ -f "$TMP/var/lib/dpkg/status" ] || continue
  unsquashfs -ll "$SQ" 2>/dev/null | grep -q "squashfs-root/var/lib/dpkg/status" || continue
  OLD_SZ="$(cat "${SQ%.squashfs}.size" 2>/dev/null || echo 0)"; DEDUP_OLD="$($LT dedup-size "$TMP")"
  $LT merge-status "$TMP/var/lib/dpkg/status" "$FOX_STATUS" "$WORK/stock-merged.status" "$WORK/merged.status.tmp" >/dev/null
  cp "$WORK/merged.status.tmp" "$TMP/var/lib/dpkg/status"
  repack "$TMP" "$SQ"; map_rel "$SQ"
  DEDUP_NEW="$($LT dedup-size "$TMP")"
  printf '%s' "$(( OLD_SZ + DEDUP_NEW - DEDUP_OLD ))" > "${SQ%.squashfs}.size"; map_rel "${SQ%.squashfs}.size"
  echo "status-merged + repacked: $(basename "$SQ")"
done
repack "$L_MIN" "$CASPER/minimal.squashfs"; map_rel "$CASPER/minimal.squashfs"
repack "$L_STD" "$CASPER/minimal.standard.squashfs"; map_rel "$CASPER/minimal.standard.squashfs"

step 8 "Sizes, manifests, install-sources.yaml, GRUB branding"
for pair in "minimal:$L_MIN:$WORK/minimal.size.stock:$WORK/dedup-stock-minimal" "minimal.standard:$L_STD:$WORK/minimal.standard.size.stock:$WORK/dedup-stock-standard"; do
  name="${pair%%:*}"; rest="${pair#*:}"; dir="${rest%%:*}"; rest="${rest#*:}"; stocksz="${rest%%:*}"; stockdd="${rest##*:}"
  new_size=$(( $(cat "$stocksz") + $($LT dedup-size "$dir") - $(cat "$stockdd") ))
  printf '%s' "$new_size" > "$CASPER/$name.size"; map_rel "$CASPER/$name.size"
  $LT manifest "$dir/var/lib/dpkg/status" "$CASPER/$name.manifest.full"; map_rel "$CASPER/$name.manifest.full"
done
# install-sources.yaml sizes via the contribution formula (absolute values,
# stock 26.04.1 constants): source sizes track .size deltas of their stack,
# variation sizes track compressed-size deltas of their stack.
A_MIN_NEW=$(cat "$CASPER/minimal.size"); A_STD_NEW=$(cat "$CASPER/minimal.standard.size")
A_STDEN_NEW=$(cat "$CASPER/minimal.standard.en.size" 2>/dev/null || cat "$WORK/A-stock-standard-en")
B_MIN_NEW=$(stat -c %s "$CASPER/minimal.squashfs"); B_STD_NEW=$(stat -c %s "$CASPER/minimal.standard.squashfs"); B_STDEN_NEW=$(stat -c %s "$CASPER/minimal.standard.en.squashfs")
S_MIN_NEW=$A_MIN_NEW
S_DESK_NEW=$(( 8270364672 + (A_MIN_NEW-$(cat "$WORK/minimal.size.stock")) + (A_STD_NEW-$(cat "$WORK/minimal.standard.size.stock")) + (A_STDEN_NEW-$(cat "$WORK/A-stock-standard-en")) ))
VAR_MIN_NEW=$(( 3436847104 + (B_MIN_NEW-$(cat "$WORK/B-stock-minimal")) ))
VAR_STD_NEW=$(( 4934475776 + (B_MIN_NEW-$(cat "$WORK/B-stock-minimal")) + (B_STD_NEW-$(cat "$WORK/B-stock-standard")) + (B_STDEN_NEW-$(cat "$WORK/B-stock-standard-en")) ))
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
print("install-sources.yaml sizes patched (contribution formula)")
PY
map_rel "$CASPER/install-sources.yaml"
chmod u+w "$ISO_ROOT/boot/grub/grub.cfg" "$ISO_ROOT/.disk/info" 2>/dev/null || true
sed -i 's/Ubuntu 26.04/Fox-Agentic-OS 26.04/g; s/Ubuntu/Fox-Agentic-OS/g' "$ISO_ROOT/boot/grub/grub.cfg" 2>/dev/null || true
# evil-fox GRUB gfxmenu theme on the live ISO + Plymouth watermark in the live initrd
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
python3 /fox-build/patch-initrd.py "$CASPER/initrd" "$WORK/initrd.patched" --allow-missing \
  "usr/share/pixmaps/ubuntu-logo-text-dark.png=/overlay/usr/share/pixmaps/ubuntu-logo-text-dark.png" \
  "usr/share/pixmaps/ubuntu-logo-text.png=/overlay/usr/share/pixmaps/ubuntu-logo-text.png" \
  && mv "$WORK/initrd.patched" "$CASPER/initrd" && map_rel "$CASPER/initrd" || echo "WARN: initrd watermark patch failed (installed-system Plymouth still themed via rootfs)"
find "$ISO_ROOT/boot/grub/themes/fox" -type f | while read -r f; do map_rel "$f"; done
map_rel "$ISO_ROOT/boot/grub/grub.cfg"
printf 'Fox-Agentic-OS 26.04.1 LTS amd64\n' > "$ISO_ROOT/.disk/info"; map_rel "$ISO_ROOT/.disk/info"
( cd "$ISO_ROOT" && rm -f md5sum.txt && find . -type f -print0 | xargs -0 md5sum > md5sum.txt 2>/dev/null || true )
map_rel "$ISO_ROOT/md5sum.txt"
echo "INSIDE-BUILDER DONE"
