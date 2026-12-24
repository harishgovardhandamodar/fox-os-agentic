#!/usr/bin/env bash
# Runs INSIDE the extracted Ubuntu 26.04 amd64 rootfs (chroot, as root).
# Installs the Fox-Agentic-OS agentic toolchain. Network-dependent extras are
# non-fatal: `fox-setup` on the installed system retries them.
set -u
export DEBIAN_FRONTEND=noninteractive
warn(){ echo "WARN: $*" >&2; }

PACKAGES="
docker.io docker-compose-v2
openssh-server openssh-client sshpass
git gh curl wget jq ca-certificates gnupg software-properties-common
python3-full python3-pip python3-pip-whl python3-venv pipx sqlite3
nodejs npm
rustc cargo
golang-go
build-essential pkg-config clang mold libssl-dev protobuf-compiler
ripgrep fd-find bat eza fzf zoxide tmux htop tree unzip
direnv nvtop fonts-jetbrains-mono fonts-firacode
"

# Never try to start services inside the chroot.
printf '#!/bin/sh\nexit 101\n' > /usr/sbin/policy-rc.d; chmod +x /usr/sbin/policy-rc.d
echo "=== fox-customize: apt update ==="
apt-get update || { echo "apt update failed (offline?) — aborting package install"; }
echo "=== fox-customize: installing toolchain ==="
# shellcheck disable=SC2086
apt-get install -y --no-install-recommends $PACKAGES || warn "some packages failed to install"

echo "=== fox-customize: services + users ==="
systemctl enable docker.service 2>/dev/null || ln -sf /lib/systemd/system/docker.service /etc/systemd/system/multi-user.target.wants/docker.service
systemctl enable ssh.service 2>/dev/null || true
systemctl enable fox-firstboot.service 2>/dev/null || ln -sf /etc/systemd/system/fox-firstboot.service /etc/systemd/system/multi-user.target.wants/fox-firstboot.service
id ubuntu >/dev/null 2>&1 && usermod -aG docker ubuntu || true

echo "=== fox-customize: agent CLIs (non-fatal) ==="
command -v npm >/dev/null && {
  npm install -g npm@latest >/dev/null 2>&1 || warn "npm self-update failed"
  npm install -g @anthropic-ai/claude-code @google/gemini-cli @openai/codex >/dev/null 2>&1 \
    || warn "npm agent CLIs failed — run 'fox-setup --agents' after install"
} || warn "npm missing"
if curl -fsSL https://opencode.ai/install -o /tmp/opencode-install.sh 2>/dev/null; then
  bash /tmp/opencode-install.sh >/dev/null 2>&1 || warn "opencode install failed"
  [ -x /root/.opencode/bin/opencode ] && install -m755 /root/.opencode/bin/opencode /usr/local/bin/opencode || true
fi

echo "=== fox-customize: ollama (non-fatal) ==="
if ! command -v ollama >/dev/null; then
  curl -fsSL https://ollama.com/install.sh -o /tmp/ollama-install.sh 2>/dev/null \
    && sh /tmp/ollama-install.sh >/dev/null 2>&1 || warn "ollama install failed — run 'fox-setup --ollama'"
fi
systemctl enable ollama.service 2>/dev/null || true

echo "=== fox-customize: Fox-Dash native deps (non-fatal; docker path is primary) ==="
if [ -f /opt/fox/FoxServicesSparkDash/package.json ]; then
  (cd /opt/fox/FoxServicesSparkDash && mkdir -p config && npm ci --omit=dev --no-audit --no-fund >/dev/null 2>&1) \
    || warn "foxdash npm ci failed — use the docker compose path (fox-setup)"
fi

echo "=== fox-customize: Agent-Evals cargo registry cache (non-fatal) ==="
if [ -f /opt/fox/Fox-Agent-Evals/Cargo.toml ]; then
  (cd /opt/fox/Fox-Agent-Evals && CARGO_HOME=/opt/fox/.cargo-home cargo fetch --locked >/dev/null 2>&1) \
    || warn "cargo fetch failed — first build will download crates"
fi

echo "=== fox-customize: caches, icons, dconf ==="
dconf update 2>/dev/null || true
gtk-update-icon-cache -q -f /usr/share/icons/hicolor 2>/dev/null || true
update-desktop-database /usr/share/applications 2>/dev/null || true
ldconfig 2>/dev/null || true
chmod +x /etc/update-motd.d/99-fox-os /usr/local/bin/fox-* 2>/dev/null || true
ln -sf /usr/local/bin/fox-setup /opt/fox/bin/fox-setup 2>/dev/null || { mkdir -p /opt/fox/bin; ln -sf /usr/local/bin/fox-setup /opt/fox/bin/fox-setup; }
ln -sf /usr/local/bin/fox-status /opt/fox/bin/fox-status
ln -sf /usr/local/bin/fox-launch /opt/fox/bin/fox-launch

echo "=== fox-customize: filesystem manifest (for the installer) ==="
dpkg-query -W -f='${Package}\t${Version}\n' | sort > /tmp/filesystem.manifest || true

echo "=== fox-customize: cleanup ==="
rm -f /usr/sbin/policy-rc.d
apt-get clean >/dev/null 2>&1 || true
rm -rf /var/lib/apt/lists/* /root/.cache /root/.npm /tmp/* /var/tmp/*
: > /etc/machine-id
echo fox-os > /etc/hostname
echo "=== fox-customize: done ==="
