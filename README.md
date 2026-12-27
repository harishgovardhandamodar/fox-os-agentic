# 🦊 Fox-Agentic-OS 26.04 — Agentic Workstation Edition

An Ubuntu **26.04.1 LTS** (Resolute Raccoon) desktop image, remastered for
agentic workflows: full dev/agentic toolchain baked in, Fox theming, and the
three Fox stacks preinstalled under `/opt/fox` — ready to build and launch
with one command after install.

Base image: official `ubuntu-26.04.1-desktop-amd64.iso` (checksum-verified
against `SHA256SUMS`). Kernel, installer (casper/Ubiquity successor) and
boot entries are preserved; the repack uses `xorriso -boot_image any replay`
so BIOS + UEFI boot the same as stock.

## What's inside

| Layer | Contents |
|---|---|
| **Fox theme** | Procedural low-poly fox wallpaper (`assets/make-wallpaper.py`), icon set, dark Yaru via dconf defaults, Fox dock favorites, `Fox-Agentic-OS 26.04 LTS` branding in os-release / GRUB / MOTD, `/etc/fox-os-release` |
| **Evil-fox boot logo** | GRUB gfxmenu theme with evil-fox artwork (`assets/make-evil-fox.py`) on the live ISO and installed system (`GRUB_THEME` via `/etc/default/grub.d/fox.cfg`), and Plymouth's Ubuntu watermark replaced in the rootfs layers **and** the live initrd (`build/boot-logo.sh` post-patches a built ISO; full builds include it via `build/inside-builder.sh`) |
| **Simple ISO + post-install** | The ISO stays near-stock (no layer exceeds ISO9660's 4 GiB limit; boot files at low offsets for VirtualBox). `fox-postinstall` (`fox-setup`) installs after install: Docker + Compose v2, Python 3.14, Node 22, Rust 1.93, Go 1.26, git/gh, ripgrep/fd/bat/eza/fzf/zoxide, tmux, sqlite3, build tools, OpenSSH server, agent CLIs (OpenCode/Claude Code/Gemini/Codex), Ollama (`--pull-model` optional) |
| **Fox sources bundled** | `fox-services`, `Fox-Agent-Evals`, `FoxServicesSparkDash` (+ AI-Agents-Patterns catalog) ship at `/opt/fox-src` (no `.env`/secrets/caches); `fox-postinstall --prepare` copies them to `/opt/fox` at first boot, or clones the git remotes in `/etc/fox-os/postinstall.conf` if no local copy is found |
| **Fox stacks** (`/opt/fox`) | `fox-services` (:8210), `FoxServicesSparkDash` / Fox-Dash (:5555, native `npm ci` deps baked, plus a `spark` compose profile for DGX host metrics), `Fox-Agent-Evals` (:5176 + `agent-eval` CLI, cargo registry cache baked), `AI-Agents-Patterns/data` catalog. **No `.env`, secrets, `target/`, `node_modules/` or host data are shipped** — the build script asserts this. |

First boot (`fox-firstboot.service`, once): adds users to the `docker`
group, symlinks the stacks into `~/WorkBook` and `~/`, creates `/opt/fox/.env`
from the example and the persistent `data/` dirs.

## Build

```bash
make iso            # full build (docker required; qemu-amd64 auto-registered on arm64 hosts)
make iso-fast       # --skip-chroot: no toolchain bake-in (fox-setup installs everything later)
./build/simple-iso.sh   # recommended: simple near-stock ISO + fox-postinstall (VirtualBox-friendly layout)
make check          # syntax-check the scripts + compose file
```

Or directly: `./build/build-iso.sh [--skip-download] [--skip-chroot] [--out FILE]`

Host needs: `xorriso`, `squashfs-tools`, `rsync`, `curl`, Docker.
No sudo on the host: the amd64 chroot runs inside a privileged
`ubuntu:26.04` container (`--platform linux/amd64`; on arm64 it uses the
qemu binfmt emulation). Emulated apt installs are the slow step (~10–30 min);
re-runs re-download the base ISO from cache only if missing.

Sibling sources are picked up from `../fox-services`, `../Fox-Agent-Evals`,
`../FoxServicesSparkDash` (override with `FOX_SERVICES`, `FOX_EVALS`,
`FOX_DASH`, `FOX_CATALOG` env vars).

Output: `Fox-Agentic-OS-26.04.1-desktop-amd64.iso` (+ `.sha256`).

## Use

Write it like any Ubuntu ISO (`dd`/`balenaEtcher`/Ventoy), boot, try or
install. After install (and on the live session):

```bash
fox-setup                # build + start all three stacks
fox-setup --all          # + agent CLIs        fox-setup --ollama
fox-setup --stack foxdash
fox-status               # versions, service health, containers, GPU
```

Desktop launchers: **Fox Services**, **Fox-Dash**, **Fox Agent Evals**,
**Fox Setup** in the dock — each starts its stack if it isn't running yet.

**Fox desktop** (look & feel, modelled on the supplied reference system and
rebranded ground-up as Fox): warm paper-and-clay theme — layered terracotta
wallpapers (light cream / dark evening pair), IBM Plex Sans, orange accent,
left dock with labelled favourites — plus its signature systems, adapted for
Ubuntu/GNOME: **browser sessions** (General / hardened Bank / Private Firefox
profiles via `fox-sessions`), **security screen** (`Ctrl+Alt+Del` locks,
`fox-lock`), **Fox Vault** (LUKS encrypted folder, `fox-vault`), **Fox Store**
(curated apps with upfront permissions, `fox-store`), **audio** (per-app
volumes and speaker/headphone EQ profiles, `fox-audio`), built-in app
launchers (Files, Notes, Pictures, Music, Clock, Calculator, Resources,
Settings), a first-start welcome (theme + language, `fox-welcome` /
`fox-appearance light|dark`), and full-disk encryption at install time.
Attribution for the adapted design is kept in `/opt/fox/NOTICE.md`
(Apache-2.0); all branding, names, and artwork are Fox. **`fox-agent`** manages the agentic harnesses (Claude Code,
Codex, OpenCode, Gemini, Copilot, Qwen, Kilo, Crush, Cursor + local Ollama):
`list|install|default|run|usage|models|skills`, with per-agent desktop
launchers and an Agents Console mode in Fox Den.

**Fox Den** is the GNOME desktop agentic interface (dock app, `Super+Shift+F`):
a native GTK4/Adw window with specialist modes — **Stocks Analyst** (Yahoo
quotes + news catalysts), **News Briefing** (RSS with sources), **X Feed
Watch** (public mirrors/RSS), **Research Desk** (arXiv + your WorkBook),
**Study Tutor for Kids** (simple language, hints, quizzes, shell disabled)
and **Study Tutor for Students** (worked examples, flashcards, exam plans).
Tool calls stream as inspectable expanders; transcripts save to
`~/Fox/Notes/`. Sources: `/opt/fox/fox-den/`, shared modes/tools in
`/opt/fox/fox-agent/fox_agent.py` (`fox-chat --mode …` in the terminal).

**Fox Assistant (`fox-chat`)** is also baked in: a local chat/agent
(stdlib-only Python, sources in `/opt/fox/fox-agent/`) that auto-discovers
a model backend — Fox Services gateway (`:8210/api/ollama-proxy`, where its
usage is logged as service `fox-agent`), direct Ollama (`:11434`), vLLM
(`:8000/v1`), LM Studio, llama.cpp, or LAN hosts via `FOX_AGENT_HOSTS` /
`~/.config/fox-agent/config.json`. It streams answers and can call tools
(`shell` confirmed first, `read_file`, `list_dir`, `web_get`).
`fox-chat --probe` lists reachable backends/models; `fox-chat --once "…"`
works non-interactively for scripts.

State to back up: `/opt/fox/data`, `/opt/fox/.env`, `~/WorkBook`.
Set a long `OPERATOR_TOKEN` in `/opt/fox/.env` before exposing the Evals
dashboard beyond your LAN/Tailnet.

## Layout of this repo

```
build/build-iso.sh          host orchestrator (8 steps, resumable-ish)
build/customize-in-chroot.sh  runs inside the amd64 rootfs: apt + CLIs + caches
overlay/                      files copied verbatim into the rootfs
  usr/local/bin/fox-setup|fox-status|fox-launch|fox-firstboot
  opt/fox/docker-compose.yml  Fox-Agentic-OS wiring for the three stacks
  etc/                        fox-os-release, motd, dconf defaults, systemd unit
assets/make-wallpaper.py      procedural wallpaper + icon (PIL)
cache/ work/                  downloaded ISO / extraction trees (gitignored-ish)
```

## Honest limitations

- **amd64 only** — Ubuntu publishes no generic arm64 desktop ISO; DGX Spark
  (arm64) users should build the stacks with the same compose files on
  Ubuntu ARM instead of booting this ISO.
- Packages installed in the chroot live in the squashfs but not in the
  ISO's `pool/`; the casper installer copies the rootfs verbatim, so they
  are present after install. Adding offline pool debs is a follow-up.
- The `agent-eval` binaries are not prebuilt for amd64 (the sibling
  `target/` in the source tree is arm64 and is excluded);
  `fox-setup --evals-build` compiles natively on the installed machine
  (the crates registry cache is baked in to speed this up).
- Build-time network extras (agent CLIs, Ollama, npm/cargo fetches) are
  best-effort with a warning, never fatal — `fox-setup` retries them.
- NVIDIA drivers are not baked in (they're hardware-specific); install per
  hand (`ubuntu-drivers autoinstall`) for GPU/ollama acceleration on
  NVIDIA machines.
