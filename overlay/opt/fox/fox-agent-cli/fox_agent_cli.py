#!/usr/bin/env python3
"""fox-agent — multi-harness agent manager for Fox-Agentic-OS.

One front door for the coding-agent CLIs (Claude Code, Codex, OpenCode,
Gemini, Copilot, Qwen, Kilo, Crush, Cursor…) plus your local models:
  fox-agent list                 what's installed, what's the default
  fox-agent install <name>...    install harness(es) + desktop launcher
  fox-agent default [name]       show/set the default agent
  fox-agent run [--agent N] [prompt...]   launch default (or named) agent
  fox-agent usage                token usage from Fox Services (:8210)
  fox-agent models               local/LAN model backends (Ollama/vLLM/…)
  fox-agent skills [--link]      bundled Fox skills (stocks/news/research/study)
"""
import argparse, json, os, shutil, subprocess, sys, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
for p in (Path("/opt/fox/fox-agent"), HERE.parent / "fox-agent"):
    if p.is_dir(): sys.path.insert(0, str(p))

AGENTS = {
    "claude":   {"bin": "claude",   "name": "Claude Code",    "install": "npm install -g --prefix \"$HOME/.local\" @anthropic-ai/claude-code"},
    "codex":    {"bin": "codex",    "name": "Codex",          "install": "npm install -g --prefix \"$HOME/.local\" @openai/codex"},
    "opencode": {"bin": "opencode", "name": "OpenCode",       "install": "curl -fsSL https://opencode.ai/install | bash"},
    "gemini":   {"bin": "gemini",   "name": "Gemini CLI",     "install": "npm install -g --prefix \"$HOME/.local\" @google/gemini-cli"},
    "copilot":  {"bin": "copilot",  "name": "GitHub Copilot", "install": "npm install -g --prefix \"$HOME/.local\" @github/copilot"},
    "qwen":     {"bin": "qwen",     "name": "Qwen Code",      "install": "npm install -g --prefix \"$HOME/.local\" @qwen-code/qwen-code"},
    "kilo":     {"bin": "kilo",     "name": "Kilo Code",      "install": "npm install -g --prefix \"$HOME/.local\" @kilocode/cli"},
    "crush":    {"bin": "crush",    "name": "Crush",          "install": "go install github.com/charmbracelet/crush@latest"},
    "cursor":   {"bin": "cursor-agent", "name": "Cursor Agent", "install": "curl -fsSL https://cursor.com/install | bash"},
    "agy":      {"bin": "agy",      "name": "Antigravity CLI", "install": None, "note": "install manually: https://antigravity.google/"},
    "grok":     {"bin": "grok",     "name": "Grok Build",     "install": None, "note": "install manually: https://x.ai/build"},
    "hermes":   {"bin": "hermes",   "name": "Hermes",         "install": None, "note": "install manually: https://hermes-agent.nousresearch.com/"},
    "kimi":     {"bin": "kimi",     "name": "Kimi Code",      "install": None, "note": "install manually: https://www.kimi.com/code/docs/en/"},
    "ollama":   {"bin": "ollama",   "name": "Ollama (local models)", "install": "curl -fsSL https://ollama.com/install.sh | sh"},
}
PREFERENCE = ["claude", "codex", "opencode", "gemini", "copilot", "qwen", "kilo", "crush", "cursor"]

def cfg_path(): return Path.home() / ".config/fox/agent.json"
def load_cfg():
    try: return json.loads(cfg_path().read_text())
    except Exception: return {}
def save_cfg(cfg):
    p = cfg_path(); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(cfg, indent=2) + "\n")

def installed(key):
    b = AGENTS[key]["bin"]
    path = shutil.which(b) or (str(Path.home() / ".local/bin" / b) if (Path.home() / ".local/bin" / b).exists() else None)
    return path

def default_agent(cfg=None):
    cfg = cfg or load_cfg()
    d = cfg.get("default")
    if d in AGENTS and installed(d): return d
    for k in PREFERENCE:
        if installed(k): return k
    return d if d in AGENTS else None

def make_launcher(key):
    info = AGENTS[key]
    dest = Path.home() / ".local/share/applications" / f"fox-agent-{key}.desktop"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(
        "[Desktop Entry]\nType=Application\n"
        f"Name=Fox Agent: {info['name']}\nGenericName=Coding Agent\n"
        f"Comment=Launch {info['name']} (Fox agent)\n"
        f"Exec=/usr/local/bin/fox-agent run --agent {key}\n"
        "Icon=fox-os\nTerminal=true\nCategories=Development;Utility;\n"
        f"Keywords=fox;agent;{key};ai;\n")
    subprocess.run(["update-desktop-database", str(dest.parent)], capture_output=True)
    return dest

def cmd_list(args):
    cfg = load_cfg(); d = default_agent(cfg)
    if args.porcelain:
        for k, info in AGENTS.items():
            print(f"{k}|{info['name']}|{'1' if installed(k) else '0'}|{'1' if k == d else '0'}")
        return 0
    if args.names:
        for k in AGENTS: print(k)
        return 0
    for k, info in AGENTS.items():
        p = installed(k)
        mark = "★ default" if k == d else ""
        status = f"✓ {p}" if p else ("○ manual: " + info["note"] if not info.get("install") else "○ not installed")
        print(f"{'🦊' if k == d else '  '} {info['name']:<22} {k:<9} {status} {mark}")
    print(f"\nDefault: {d or '(none — fox-agent install <name>)'}")
    return 0

def cmd_install(args):
    cfg = load_cfg()
    for name in args.names:
        key = name.lower()
        if key not in AGENTS:
            print(f"unknown agent {name!r} — see: fox-agent list"); continue
        info = AGENTS[key]
        if installed(key):
            print(f"{info['name']} already installed at {installed(key)}")
        elif not info.get("install"):
            print(f"{info['name']}: {info.get('note','manual install required')}")
            continue
        else:
            print(f"Installing {info['name']}: {info['install']}")
            r = subprocess.run(["bash", "-lc", info["install"]])
            if r.returncode != 0:
                print(f"  ! install failed (rc={r.returncode}) — check network/toolchain (fox-postinstall --toolchain)")
                continue
            if key == "opencode":
                src = Path.home() / ".opencode/bin/opencode"; dst = Path.home() / ".local/bin/opencode"
                if src.exists(): dst.parent.mkdir(parents=True, exist_ok=True); shutil.copy(src, dst)
            if key == "crush":
                src = Path.home() / "go/bin/crush"; dst = Path.home() / ".local/bin/crush"
                if src.exists(): dst.parent.mkdir(parents=True, exist_ok=True); shutil.copy(src, dst)
        if installed(key):
            make_launcher(key)
            if not cfg.get("default"):
                cfg["default"] = key; save_cfg(cfg); print(f"  ★ set as default agent")
            print(f"  ✓ {info['name']} ready (launcher created)")
    return 0

def cmd_default(args):
    cfg = load_cfg()
    if args.name:
        if args.name not in AGENTS:
            print(f"unknown agent {args.name!r}"); return 2
        if not installed(args.name):
            print(f"{args.name} is not installed yet — installing first…")
            subprocess.run([sys.executable, __file__, "install", args.name])
        cfg["default"] = args.name; save_cfg(cfg)
        print(f"default agent: {args.name}")
    else:
        print(default_agent(cfg) or "(none set)")
    return 0

def cmd_run(args):
    cfg = load_cfg()
    key = args.agent or default_agent(cfg)
    if not key or not installed(key):
        print("No agent installed. Install one with: fox-agent install claude   (or opencode / codex / gemini)")
        return 1
    binary = installed(key)
    prompt = " ".join(args.prompt).strip()
    argv = [binary] + ([prompt] if prompt else [])
    work = Path.home() / "Work"
    if Path.cwd() == Path.home() and work.is_dir(): os.chdir(work)
    if sys.stdout.isatty() or os.environ.get("KITTY_WINDOW_ID") or args.here:
        os.execv(binary, argv)
    title = f"Fox Agent: {AGENTS[key]['name']}"
    for term, build in [
        ("kitty", lambda: ["kitty", "--title", title, "-e"] + argv),
        ("foot", lambda: ["foot", "-T", title, "-e"] + argv),
        ("wezterm", lambda: ["wezterm", "start", "--"] + argv),
        ("gnome-terminal", lambda: ["gnome-terminal", f"--title={title}", "--"] + argv),
        ("ptyxis", lambda: ["ptyxis", f"--title={title}", "--"] + argv),
        ("kgx", lambda: ["kgx", "--title", title, "-e"] + argv),
    ]:
        if shutil.which(term):
            os.execvp(term, build())
    os.execv(binary, argv)

def cmd_usage(args):
    try:
        with urllib.request.urlopen("http://127.0.0.1:8210/api/stats/summary?hours=168", timeout=4) as r:
            d = json.loads(r.read())
        print(f"Fox Services usage (7d): {d.get('total_requests', '?')} requests, {d.get('total_tokens', '?')} tokens")
        for m, v in list((d.get("by_model") or {}).items())[:8]:
            print(f"  {m}: {v}")
    except Exception as e:
        print(f"Fox Services not reachable at :8210 ({e}) — start it with: fox-setup --stack fox-services")
    return 0

def cmd_models(args):
    try:
        import fox_agent as fox
    except Exception as e:
        print(f"fox_agent module unavailable ({e})"); return 1
    cfg = fox.load_config()
    any_ok = False
    for base in fox.candidates(cfg):
        kind, models = fox.probe_one(base)
        if kind:
            any_ok = True
            print(f"● {base} [{kind}] models: {', '.join(models[:10]) or '(none listed)'}")
    if not any_ok:
        print("No model backend reachable — fox-setup --ollama, or start Fox Services/Ollama/vLLM on your LAN.")
    return 0 if any_ok else 1

def cmd_skills(args):
    roots = [Path("/opt/fox/skills"), HERE.parent / "skills"]
    src = next((r for r in roots if r.is_dir()), None)
    if not src:
        print("No bundled skills found (/opt/fox/skills)"); return 1
    files = sorted(src.glob("*.md"))
    for f in files: print(f"  {f.name}")
    if args.link:
        for dest in (Path.home() / ".claude/skills", Path.home() / ".codex/skills", Path.home() / ".config/opencode/skills"):
            dest.mkdir(parents=True, exist_ok=True)
            for f in files: shutil.copy(f, dest / f.name)
            print(f"linked {len(files)} skills → {dest}")
    return 0

def cmd_launcher(args):
    if args.name not in AGENTS:
        print(f"unknown agent {args.name!r}"); return 2
    print(make_launcher(args.name)); return 0

def main():
    ap = argparse.ArgumentParser(prog="fox-agent", description="Fox multi-agent manager (install/list/default/run/usage/models/skills)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("list"); p.add_argument("--porcelain", action="store_true"); p.add_argument("--names", action="store_true"); p.set_defaults(fn=cmd_list)
    p = sub.add_parser("install"); p.add_argument("names", nargs="+"); p.set_defaults(fn=cmd_install)
    p = sub.add_parser("default"); p.add_argument("name", nargs="?"); p.set_defaults(fn=cmd_default)
    p = sub.add_parser("run"); p.add_argument("--agent"); p.add_argument("--here", action="store_true"); p.add_argument("prompt", nargs="*"); p.set_defaults(fn=cmd_run)
    p = sub.add_parser("usage"); p.set_defaults(fn=cmd_usage)
    p = sub.add_parser("models"); p.set_defaults(fn=cmd_models)
    p = sub.add_parser("skills"); p.add_argument("--link", action="store_true"); p.set_defaults(fn=cmd_skills)
    p = sub.add_parser("launcher"); p.add_argument("name"); p.set_defaults(fn=cmd_launcher)
    args = ap.parse_args()
    return args.fn(args)

if __name__ == "__main__":
    sys.exit(main())
