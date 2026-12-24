#!/usr/bin/env bash
# Build the SIMPLE Fox-Agentic-OS ISO: near-stock Ubuntu 26.04.1 + tiny Fox
# overlay (branding, evil-fox boot logo, fox-den/agent, bundled Fox sources
# at /opt/fox-src). Everything heavy (toolchain, stacks, Ollama, agent CLIs)
# is installed after install by fox-postinstall (`fox-setup`).
# Usage: ./build/simple-iso.sh
set -euo pipefail
cd "$(dirname "$0")/.."
REPO="$PWD"; WORK="$REPO/work"
ISO="$REPO/Fox-Agentic-OS-26.04.1-desktop-amd64.iso"
SRC_SERVICES="${FOX_SERVICES:-$REPO/../fox-services}"
SRC_EVALS="${FOX_EVALS:-$REPO/../Fox-Agent-Evals}"
SRC_DASH="${FOX_DASH:-$REPO/../FoxServicesSparkDash}"
SRC_CATALOG="${FOX_CATALOG:-$REPO/../AI-Agents-Patterns/data}"
[ -f "$REPO/cache/ubuntu-26.04.1-desktop-amd64.iso" ] || { echo "base ISO missing in cache/ — run ./build/build-iso.sh once or download ubuntu-26.04.1-desktop-amd64.iso there" >&2; exit 1; }
for d in "$SRC_SERVICES" "$SRC_EVALS" "$SRC_DASH"; do [ -d "$d" ] || { echo "missing source tree: $d" >&2; exit 1; }; done
mkdir -p "$WORK"
HOST_ARCH="$(uname -m | sed 's/x86_64/amd64/')"
docker buildx build --platform "linux/$HOST_ARCH" --load -t foxos-builder -f "$REPO/build/builder.Dockerfile" "$REPO/build" >/dev/null
[ "$(uname -m)" != "x86_64" ] && docker run --rm --privileged tonistiigi/binfmt --install amd64 >/dev/null 2>&1 || true
[ -f "$ISO" ] && cp "$ISO" "$ISO.pre-simple.bak" || true
DOCKER_ARGS=(run --rm --privileged
  -v "$WORK:/work" -v "$REPO/build:/fox-build:ro" -v "$REPO/overlay:/overlay:ro"
  -v "$REPO/cache:/cache:ro"
  -v "$SRC_SERVICES:/src/fox-services:ro" -v "$SRC_EVALS:/src/Fox-Agent-Evals:ro"
  -v "$SRC_DASH:/src/FoxServicesSparkDash:ro")
[ -d "$SRC_CATALOG" ] && DOCKER_ARGS+=(-v "$SRC_CATALOG:/src/catalog:ro") || true
docker "${DOCKER_ARGS[@]}" foxos-builder bash /fox-build/inside-simple.sh 2>&1 | tee "$WORK/simple-run.log"
grep -q "INSIDE-SIMPLE DONE" "$WORK/simple-run.log" || { echo "simple builder failed (existing ISO kept)" >&2; exit 1; }
docker run --rm -v "$WORK:/work" ubuntu:26.04 bash -c 'cp /work/simple/out.iso /work/simple-final.iso && chmod 644 /work/simple-final.iso'
mv "$WORK/simple-final.iso" "$ISO"
sha256sum "$ISO" | tee "$ISO.sha256"
echo "--- toc ---"; xorriso -indev "$ISO" -toc 2>&1 | grep -E "El Torito|Volume id" | head -3
ls -lh "$ISO"; echo "DONE: $ISO (simple ISO; backup: $ISO.pre-simple.bak if it existed)"
