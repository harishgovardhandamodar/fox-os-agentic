# Fox-Agentic-OS — what's in /opt/fox

Fox-Agentic-OS is Ubuntu 26.04 LTS (desktop, amd64) remastered with an agentic
workstation layer. The ISO is deliberately simple: stock Ubuntu layers plus
branding, the evil-fox boot logo, Fox Den/agent scripts, and the Fox sources
bundled at `/opt/fox-src`. At first boot `fox-postinstall --prepare` copies
those sources here (`/opt/fox`); the full install — apt toolchain, agent CLIs,
Ollama, and building/starting the stacks — runs on demand:

    fox-setup                 # full post-install (network needed once)
    fox-setup --prepare       # sources only (also run automatically at first boot)
    fox-setup --stack foxdash # just one stack

Everything below then lives under `/opt/fox`:

| Path | What it is | Run it |
|---|---|---|
| `fox-services/` | Fox Cerebral Gateway — Docker/Ollama monitors, LLM usage queue, OpenShell broker (:8210) | `fox-launch fox-services` or `fox-setup --stack fox-services` |
| `FoxServicesSparkDash/` | Fox-Dash — multi-DGX-Spark GPU/LLM fleet dashboard (:5555) | `fox-launch foxdash` (add `--profile spark` via compose for host GPU metrics) |
| `Fox-Agent-Evals/` | Rust agent-eval harness + dashboard (:5176), `agent-eval` CLI | `fox-launch agent-evals`, or native: `fox-setup --evals-build` then `./target/release/agent-eval gold --out results/gold` |
| `AI-Agents-Patterns/data/` | Live pattern/scenario/cascade catalog the evals ground in | mounted read-only by the evals container |
| `docker-compose.yml` | Fox-Agentic-OS compose wiring for all three stacks | `fox-setup` wraps this |
| `data/` | Persistent state (created on first boot) | back this up |
| `workbook/` | Default `FOX_WORKBOOK` the gateway monitors | point `FOX_WORKBOOK` in `.env` elsewhere |

## Toolchain baked into the image

Docker Engine + Compose v2, Python 3.14 (+pip/venv/pipx), Node 22 + npm,
Rust 1.93 (cargo/rustc), Go 1.26, git, gh, ripgrep/fd/bat/eza/fzf/zoxide,
tmux, sqlite3, build-essential/clang/mold, OpenSSH server.
Agent CLIs (OpenCode, Claude Code, Gemini CLI, Codex) and Ollama are
installed during the image build when the network allows; otherwise run
`fox-setup --agents --ollama` after install (needs internet once).

## Fox Den — GNOME agentic interface (`fox-den`)

The dock app **Fox Den** (or `Super+Shift+F`) is the desktop face of the Fox
agent: a native GTK4/Adw window whose left rail switches specialist modes,
all backed by the same discovery (Fox Services gateway, Ollama, vLLM,
LM Studio, llama.cpp, LAN hosts):

| Mode | Use it for |
|---|---|
| 📈 Stocks Analyst | `stock_quote` (Yahoo, no key) + `news_rss` catalysts, tables, risk notes |
| 📰 News Briefing | `news_rss` top stories with source/date/link, facts vs claims separated |
| 𝕏 X Feed Watch | `rss_feed` over public X mirrors (Nitter etc.) + public pages, sentiment/themes |
| 🔬 Research Desk | `arxiv_search`, official docs, and your `~/WorkBook` files, compared & cited |
| 🎒 Study Tutor · Kids | Simple-language K-12 help, hints & mini-quizzes (shell tool disabled) |
| 📚 Study Tutor · Students | Depth-first teaching, worked examples, flashcards, exam plans |
| 🦊 General Chat | Everyday questions and tasks |

Answers stream in; tool calls appear as expanders you can inspect. The
**Allow shell tool** switch (off by default) gates the shell tool in the UI.
**Save notes** writes the transcript to `~/Fox/Notes/`. The same modes work
in the terminal: `fox-chat --mode stocks --once "Analyse NVDA"`,
`fox-den --mode kids`.

Note on X: public X content is often login-walled. Fox Den tries public
mirrors/RSS and says plainly when a feed is unavailable — it never invents
posts.

## Fox desktop (sessions · vault · store · audio) + `fox-agent`

The desktop is a warm paper-and-clay Fox theme (layered terracotta
wallpapers, light/dark pair, IBM Plex Sans, orange accent) with the
reference system's signature systems, adapted for Ubuntu/GNOME:

    fox-sessions launch bank       # isolated Firefox sessions: general|bank|private
    fox-vault init                 # LUKS encrypted folder at ~/Vault (open/close/status)
    fox-store list                 # curated apps with upfront permissions
    fox-store install libreoffice
    fox-audio list                 # outputs + per-app volumes; profile speaker|headphones; eq speaker
    fox-appearance light|dark      # paper light / evening dark theme pair
    # Ctrl+Alt+Del locks the security screen (fox-lock)

`fox-postinstall --sovereign` (included in a bare `fox-setup`) installs the
built-in app set (Files, Notes, Pictures, Music, Clock, Calculator,
Resources, Settings), creates the browser profiles, copies audio EQ configs,
and arms the one-time welcome (theme + language choice at next login).
Design attribution: see `NOTICE.md` (Apache-2.0); all branding is Fox.

`fox-agent` is the multi-harness front door (Claude Code, Codex, OpenCode,
Gemini, Copilot, Qwen, Kilo, Crush, Cursor… plus local Ollama models):

    fox-agent list                 installed? default?
    fox-agent install claude codex # + desktop launcher each
    fox-agent default opencode     # the default fox-agent run launches
    fox-agent run "Review this project"
    fox-agent usage                # token usage via Fox Services
    fox-agent models               # local/LAN backends + models
    fox-agent skills --link        # stocks/news/research/study skills → agent dirs

Fox Den gained an **Agents Console** mode with the same guidance in-chat.

## Fox — built-in local agent (`fox-chat`)

`fox-chat` (dock: **Fox Assistant**) is a stdlib-only chat/agent that talks
to the first reachable model server: Fox Services gateway
(`:8210/api/ollama-proxy`, usage auto-logged as `fox-agent`), Ollama
direct (`:11434`), vLLM (`:8000/v1`), LM Studio (`:1234/v1`), llama.cpp
(`:8080/v1`), or any LAN host in `FOX_AGENT_HOSTS` /
`~/.config/fox-agent/config.json` (`hosts` / `lanHosts`).

    fox-chat --probe                 # which backends/models are reachable?
    fox-chat                         # interactive agent REPL (/help inside)
    fox-chat --once "summarise ~/notes.md" --yes

Tools (shell is confirmed first unless `--yes`): `shell`, `read_file`,
`list_dir`, `web_get`. Model selection: `FOX_MODEL`, config
`defaultModel`, or `/model` in the REPL.

## Everyday commands

    fox-setup                 # build + start all three stacks
    fox-setup --all           # stacks + agent CLIs (+ --ollama to add Ollama)
    fox-status                # versions, health, containers, GPU
    fox-setup --stack foxdash # just one stack

State that must survive: `/opt/fox/data`, `/opt/fox/.env`, and your
`~/WorkBook` checkouts (first boot symlinks them into `/opt/fox`).
