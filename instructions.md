# Fox-Agentic-OS 26.04 — VirtualBox test instructions

Test the simple ISO end to end: boot, install, first-boot preparation,
post-install tooling, Fox Den, Fox Agent, local models, and the Fox desktop
(sessions, vault, store, audio, themes).

## 1. Before you start

- ISO: `Fox-Agentic-OS-26.04.1-desktop-amd64.iso` in the repository root.
- Verify the download/transfer first:

  ```bash
  sha256sum -c Fox-Agentic-OS-26.04.1-desktop-amd64.iso.sha256
  ```

  Expected result: `OK`. A failed checksum means the ISO file is incomplete
  or corrupted — do not test with it.
- Recommended VM resources:
  - Firmware: EFI
  - CPUs: 4
  - RAM: 8 GB
  - Disk: 60 GB or larger
  - Graphics: VMSVGA or VBoxSVGA, 128 MB VRAM
  - Network: NAT (needed once for post-install packages, agent CLIs,
    container images, and an optional model pull)
- Attach the ISO to the virtual optical drive. Put the optical drive first
  in the boot order for the initial boot.
- Optional but recommended: take a VM snapshot before running the full
  post-install in step 5.

## 2. Boot and install

1. Start the VM.
2. Confirm the evil-fox GRUB menu appears and reaches the live desktop.
3. Start **Install Ubuntu / Install Fox-Agentic-OS**.
4. Complete the installer. Either Minimal or Full installation works; the
   post-install step installs the same Fox content either way.
5. Reboot when installation finishes and remove/eject the ISO so the VM
   boots from disk.

Expected result: the installed system reaches the GNOME login screen and
desktop without dropping into an initramfs shell.

If the installer GUI shows “Something went wrong” again, do not reboot yet —
go to the troubleshooting section at the end and collect its logs first.

## 3. Check first-boot preparation

Boot to the installed desktop, open a terminal with `Ctrl+Alt+T`, and run:

```bash
ls /opt/fox
ls /opt/fox/Fox-Agent-Evals
ls /opt/fox/FoxServicesSparkDash
ls /opt/fox/fox-services
fox-agent list
```

Expected result:

- `/opt/fox` contains `docker-compose.yml`, `fox-agent`, `fox-den`,
  `fox-agent-cli`, `desktop`, and the three Fox app source trees.
- `fox-agent list` runs and marks agents installed/not installed. At this
  stage most agent CLIs are not installed yet, which is expected.

The first-boot service copies the bundled sources from `/opt/fox-src` to
`/opt/fox` offline. To inspect that step later:

```bash
sudo tail -100 /var/log/fox-postinstall.log
```

## 4. Run the full post-install

Still in the installed system terminal, run:

```bash
fox-setup
```

A bare `fox-setup` performs the full install:

- apt toolchain: Docker, Node.js/npm, Rust, Go, Python, GitHub CLI, and
  terminal utilities;
- Fox desktop apps, browser sessions, and welcome setup;
- Fox source preparation under `/opt/fox`;
- Docker builds and startup for all three stacks;
- agent CLIs: OpenCode, Claude Code, Gemini CLI, and Codex;
- Ollama installation (no model is pulled automatically).

Allow roughly 30–60 minutes depending on network and VM performance.
Watch progress or a log with:

```bash
tail -f /tmp/fox-postinstall.log
```

Useful variations:

```bash
fox-setup --dry-run                 # show planned actions only
fox-setup --stack foxdash           # one stack only
fox-setup --agents                  # agent CLIs only (plus toolchain if needed)
fox-setup --ollama                  # Ollama only
fox-setup --sovereign               # desktop apps/sessions/welcome only
fox-setup --prepare --offline       # source layout only, no network steps
```

Expected result: the command finishes without a fatal error, enables Docker,
and prints the local URLs for Fox Services, Fox-Dash, and Agent Evals.

## 5. Verify services and local models

Run:

```bash
fox-status
curl -fsS http://localhost:8210/health
curl -fsS http://localhost:5555/api/health
curl -fsS http://localhost:5176/api/health
docker ps
```

Expected result:

- Port `8210` responds (Fox Services gateway).
- Port `5555` responds (Fox-Dash).
- Port `5176` responds (Agent Evals dashboard).
- `fox-status` shows container status and reachable backends.

Pull a local model and test chat:

```bash
fox-postinstall --ollama --pull-model qwen3:8b
fox-chat --probe
fox-chat --once "Hello Fox, who are you?"
```

Expected result: `fox-chat --probe` lists the Ollama backend and model, and
the one-shot prompt returns a streamed or complete answer.

## 6. Test Fox Den in GNOME

Open **Fox Den** from the dock or Activities. Confirm:

- the fox wallpaper and dark Yaru appearance;
- the status line names a reachable model backend;
- Stocks, News, Research, Kids Tutor, Student Tutor, General Chat, and
  Agents Console modes are present;
- at least one mode answers using a local/LAN model;
- tool calls, when used, appear as inspectable expanders rather than raw
  hidden activity.

Try these prompts:

```text
Analyse AAPL
Today's top technology headlines
Explain photosynthesis like I'm 10
Which agents are installed? (fox-agent list)
```

For the Kids Tutor mode, confirm the shell tool is unavailable/disabled.

## 7. Test the agent manager

Run and record the output of each command:

```bash
fox-agent list
fox-agent install claude
fox-agent default claude
fox-agent default
fox-agent usage
fox-agent models
fox-agent skills
fox-agent skills --link
```

Expected result:

- `list` shows installed state and the default marker (`★`).
- `install claude` installs Claude Code under `~/.local` (or reports it is
  already installed) and creates `Fox Agent: Claude Code` in the app grid.
- `default claude` persists the choice in `~/.config/fox/agent.json`.
- `usage` reports Fox Services token/request totals when the gateway is up;
  otherwise it explains that `:8210` is unreachable.
- `models` lists reachable Ollama/vLLM/LAN backends.
- `skills --link` copies the bundled stocks/news/research/study skills into
  the Claude/Codex/OpenCode skill directories it can create.

Launch the default agent in a terminal with a harmless prompt, for example:

```bash
fox-agent run --here "List the files in this project and summarise what it is."
```

Stop the agent with its normal exit command or `Ctrl+C` when finished.

## 8. Test the Fox desktop (themes, sessions, vault, store, audio)

The desktop is GNOME in the Fox paper theme. If the one-time welcome ran,
it already asked for theme + language; you can redo it anytime with
`fox-appearance light|dark`.

Theme and lock checks:

```bash
fox-appearance light   # cream paper wallpaper + Yaru light
fox-appearance dark    # evening-brown paper wallpaper + Yaru dark
```

- Confirm the wallpaper switches between the light and dark paper layers,
  text stays readable in both, and windows follow the scheme.
- Press `Ctrl+Alt+Del`: the security screen locks the session over the
  evil-fox lock wallpaper. Unlock with your password. Also confirm idle
  auto-lock after ~10 minutes if practical.

Browser session checks:

```bash
fox-sessions list
fox-sessions launch bank https://example.com
```

- **General** opens a normal Firefox profile.
- **Bank** opens the separate hardened profile (check it is a different
  profile from General: different history/downloads behaviour).
- **Private** opens a private window that keeps nothing.
- App-grid launchers **Firefox — General / Bank / Private** do the same.

Vault checks (interactive, needs a terminal):

```bash
fox-vault init 2
fox-vault status
ls ~/Vault
fox-vault close
fox-vault open
fox-vault close
```

Expected: a LUKS container is created at `~/Vault.img`, mounted at
`~/Vault` while open, and locked again on close.

Store and audio checks:

```bash
fox-store list
fox-audio list
fox-audio profile headphones   # or: fox-audio profile speaker
fox-audio volume firefox 50    # while Firefox audio is playing, if practical
fox-audio eq speaker           # then play audio and confirm it still plays
fox-audio eq off
```

Built-in apps: open **Fox Notes** (creates/opens `~/Fox/Notes`), Files,
Pictures, Music, Clock, Calculator, Resources, and Settings from the app
grid/dock launchers and confirm each opens.

## 9. Pass / fail checklist

Mark each item Pass, Fail, or Blocked, with a screenshot/log reference for
every Fail:

- [ ] ISO checksum passes.
- [ ] VM boots to the live desktop from the ISO.
- [ ] Installation completes and reboots from disk.
- [ ] First boot prepares `/opt/fox` sources.
- [ ] `fox-setup` completes and `/tmp/fox-postinstall.log` has no fatal step.
- [ ] Fox Services (`:8210`) is healthy.
- [ ] Fox-Dash (`:5555`) is healthy.
- [ ] Agent Evals (`:5176`) is healthy.
- [ ] Local model chat works (`fox-chat --probe`, `fox-chat --once`).
- [ ] Fox Den modes answer, including Agents Console.
- [ ] `fox-agent install/default/run` works for at least one harness.
- [ ] Light and dark paper themes switch cleanly (`fox-appearance`).
- [ ] Ctrl+Alt+Del locks over the evil-fox lock screen; unlock works.
- [ ] Browser sessions (General/Bank/Private) launch as separate profiles.
- [ ] Vault init/open/close works at `~/Vault`.
- [ ] `fox-store list` shows permissions; `fox-audio list` works.

## 10. Troubleshooting and log collection

### Installer GUI error

If the installer shows “Something went wrong”, collect:

```bash
ls -lt /var/log/installer/
sudo grep -nE "ERROR|CRITICAL|Traceback|Exception" /var/log/installer/subiquity-server-debug.log | tail -60
sudo tail -200 /var/log/installer/subiquity-server-debug.log
journalctl --user -b --no-pager | tail -80
```

Also relaunch from a terminal in the live session and capture GUI stderr:

```bash
ubuntu-desktop-installer 2>&1 | head -100
```

As an isolation test, boot the stock Ubuntu 26.04.1 ISO in the same VM. If
stock also fails, note the VM graphics/firmware settings in your report.

### Post-install failure

```bash
tail -200 /tmp/fox-postinstall.log
sudo tail -200 /var/log/fox-postinstall.log
docker ps -a
```

For a failing stack, fetch its logs, for example:

```bash
docker compose -f /opt/fox/docker-compose.yml logs --tail=200 fox-services
docker compose -f /opt/fox/docker-compose.yml logs --tail=200 foxdash
docker compose -f /opt/fox/docker-compose.yml logs --tail=200 agent-evals
```

### Desktop/session failure

```bash
journalctl -b --no-pager | grep -iE "gnome-shell|gdm|mutter" | tail -100
ls ~/.config/fox/; cat ~/.config/fox/appearance.json 2>/dev/null
```

### Reference behaviour

- The desktop is GNOME in the Fox paper theme (light/dark pair) — there is
  no separate alternative session in this build.
- Bare `fox-setup` installs agent CLIs and Ollama but does not pull a model;
  use `--pull-model <name>` when you want one downloaded.
- The full post-install needs network access once for apt packages, npm
  agent CLIs, container base images, the OpenCode installer, the Ollama
  installer, and any model pull. `--prepare --offline` covers only the
  bundled-source layout step.
