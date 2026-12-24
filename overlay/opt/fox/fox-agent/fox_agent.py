#!/usr/bin/env python3
"""Fox — the Fox-Agentic-OS local agent/chat assistant (Python stdlib only).

Talks to whatever model server is reachable, in this order:
  1. Fox Services gateway  http://127.0.0.1:8210/api/ollama-proxy   (Ollama API, usage auto-logged)
  2. Ollama direct         http://127.0.0.1:11434                    (Ollama API)
  3. vLLM                  http://127.0.0.1:8000/v1                  (OpenAI API)
  4. LM Studio             http://127.0.0.1:1234/v1                  (OpenAI API)
  5. llama.cpp server      http://127.0.0.1:8080/v1                  (OpenAI API)
  6. LAN hosts from config / $FOX_AGENT_HOSTS  (any of the above on your network)

Usage: fox-chat [--probe] [--once "prompt"] [--model M] [--yes] [--no-tools] [--no-stream]
REPL commands: /model [name] /models /backend /host URL /sys TEXT /tools on|off
               /yes on|off /clear /save FILE /help /quit
Config: ~/.config/fox-agent/config.json overrides /etc/fox-agent/config.json
Env: FOX_AGENT_HOSTS (comma URLs), FOX_MODEL, FOX_AGENT_ALLOW_SHELL=1
"""
import argparse, json, os, subprocess, sys, urllib.request, urllib.error
from pathlib import Path

VERSION = "1.0.0"
HEADERS = {"Content-Type": "application/json", "User-Agent": f"fox-agent/{VERSION}",
           "X-Service-Name": "fox-agent", "X-Requestor": "agent"}
DEFAULT_SYSTEM = ("You are Fox, the built-in assistant of Fox-Agentic-OS, a local agentic workstation. "
    "You run entirely on the user's own machines and LAN models. Be concise and practical. "
    "When tools are available and one clearly helps (reading a file, listing a directory, "
    "running a shell command, fetching a URL), call it instead of guessing; otherwise answer directly.")

TOOLS = [
    {"type": "function", "function": {"name": "shell", "description": "Run a bash command on this machine and return stdout/stderr.",
        "parameters": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}}},
    {"type": "function", "function": {"name": "read_file", "description": "Read a text file (truncated).",
        "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}},
    {"type": "function", "function": {"name": "list_dir", "description": "List a directory.",
        "parameters": {"type": "object", "properties": {"path": {"type": "string", "default": "."}}, "required": []}}},
    {"type": "function", "function": {"name": "web_get", "description": "HTTP GET a URL and return text (truncated).",
        "parameters": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}}},
]

def load_config():
    cfg = {}
    for p in (Path("/etc/fox-agent/config.json"), Path.home() / ".config/fox-agent/config.json"):
        try:
            cfg.update(json.loads(p.read_text()))
        except Exception:
            pass
    return cfg

def http(method, url, payload=None, timeout=10, stream=False):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=HEADERS)
    return urllib.request.urlopen(req, timeout=timeout)

def probe_one(base, timeout=2.5):
    """Return (kind, models) for a base URL, kinds: 'ollama' | 'openai'."""
    base = base.rstrip("/")
    try:  # Ollama shape: {base}/api/tags (works for gateway proxy too)
        with http("GET", f"{base}/api/tags", timeout=timeout) as r:
            models = [m["name"] for m in json.loads(r.read()).get("models", [])]
            return "ollama", models
    except Exception:
        pass
    try:  # OpenAI shape: {base}/v1/models or {base}/models if base already ends /v1
        url = f"{base}/models" if base.endswith("/v1") else f"{base}/v1/models"
        with http("GET", url, timeout=timeout) as r:
            models = [m["id"] for m in json.loads(r.read()).get("data", [])]
            return "openai", models
    except Exception:
        return None, []

def candidates(cfg):
    urls = []
    env_hosts = os.environ.get("FOX_AGENT_HOSTS", "")
    urls += [u.strip() for u in env_hosts.split(",") if u.strip()]
    urls += [str(u) for u in cfg.get("hosts", [])]
    urls += [str(u) for u in cfg.get("lanHosts", [])]
    urls += ["http://127.0.0.1:8210/api/ollama-proxy", "http://127.0.0.1:11434",
             "http://127.0.0.1:8000/v1", "http://127.0.0.1:1234/v1", "http://127.0.0.1:8080/v1"]
    seen, out = set(), []
    for u in urls:
        u = u.rstrip("/")
        if u not in seen:
            seen.add(u); out.append(u)
    return out

def discover(cfg, only_host=None):
    urls = [only_host] if only_host else candidates(cfg)
    for base in urls:
        kind, models = probe_one(base)
        if kind:
            return {"kind": kind, "base": base, "models": models}
    return None

def pick_model(models, cfg):
    want = os.environ.get("FOX_MODEL") or cfg.get("defaultModel")
    if want and any(want in m for m in models): return next(m for m in models if want in m)
    for pref in ("qwen3", "qwen2.5", "llama3", "llama", "mistral", "gemma", "phi"):
        hit = next((m for m in models if pref in m.lower()), None)
        if hit: return hit
    return models[0] if models else ""

def truncate(s, n=8000):
    s = str(s)
    return s if len(s) <= n else s[:n] + f"\n[...truncated {len(s)-n} chars]"

def run_tool(name, args, allow_shell):
    try:
        if name == "shell":
            cmd = str(args.get("command", ""))
            if not allow_shell:
                ans = input(f"  [fox] run shell command? {cmd!r} [y/N] ").strip().lower()
                if ans not in ("y", "yes"): return "denied by user"
            r = subprocess.run(["bash", "-lc", cmd], capture_output=True, text=True, timeout=120)
            return truncate(f"$ {cmd}\n(exit {r.returncode})\n{r.stdout}{r.stderr}")
        if name == "read_file":
            return truncate(Path(str(args.get("path", ""))).expanduser().read_text(errors="replace"))
        if name == "list_dir":
            p = Path(str(args.get("path") or ".")).expanduser()
            return "\n".join(sorted(e.name + ("/" if e.is_dir() else "") for e in p.iterdir()))
        if name == "web_get":
            with http("GET", str(args.get("url", "")), timeout=30) as r:
                return truncate(r.read().decode(errors="replace"))
    except Exception as e:
        return f"tool error: {e}"
    return f"unknown tool {name}"

def chat_once(backend, model, messages, use_tools, stream):
    """One round-trip; returns (assistant_message_dict, streamed_text)."""
    kind, base = backend["kind"], backend["base"]
    if kind == "ollama":
        url = f"{base}/api/chat"
        payload = {"model": model, "messages": messages, "stream": stream}
        if use_tools: payload["tools"] = TOOLS
        if not stream:
            with http("POST", url, payload, timeout=600) as r:
                msg = json.loads(r.read()).get("message", {})
                return normalize(msg), msg.get("content", "")
        text, tool_calls = "", []
        with http("POST", url, payload, timeout=600) as r:
            for raw in r:
                line = raw.decode(errors="replace").strip()
                if not line: continue
                obj = json.loads(line)
                piece = obj.get("message", {}).get("content", "")
                text += piece; sys.stdout.write(piece); sys.stdout.flush()
                if obj.get("message", {}).get("tool_calls"): tool_calls = obj["message"]["tool_calls"]
        return normalize({"content": "", "tool_calls": tool_calls}), text
    # OpenAI-compatible
    url = f"{base}/chat/completions" if base.endswith("/v1") else f"{base}/v1/chat/completions"
    payload = {"model": model, "messages": messages, "stream": stream}
    if use_tools: payload["tools"] = TOOLS
    if not stream:
        with http("POST", url, payload, timeout=600) as r:
            msg = json.loads(r.read())["choices"][0]["message"]
            return normalize_openai(msg), msg.get("content") or ""
    text, calls = "", {}
    with http("POST", url, payload, timeout=600) as r:
        for raw in r:
            line = raw.decode(errors="replace").strip()
            if not line.startswith("data:"): continue
            data = line[5:].strip()
            if data == "[DONE]": break
            delta = json.loads(data)["choices"][0].get("delta", {})
            piece = delta.get("content") or ""
            text += piece; sys.stdout.write(piece); sys.stdout.flush()
            for tc in delta.get("tool_calls") or []:
                slot = calls.setdefault(tc.get("index", 0), {"id": "", "function": {"name": "", "arguments": ""}})
                if tc.get("id"): slot["id"] = tc["id"]
                fn = tc.get("function", {})
                if fn.get("name"): slot["function"]["name"] = fn["name"]
                if fn.get("arguments"): slot["function"]["arguments"] += fn["arguments"]
    return normalize_openai({"content": "", "tool_calls": list(calls.values())}), text

def normalize(msg):
    calls = []
    for tc in msg.get("tool_calls") or []:
        fn = tc.get("function", {})
        args = fn.get("arguments") or {}
        if isinstance(args, str):
            try: args = json.loads(args)
            except Exception: args = {"command": args}
        calls.append({"name": fn.get("name", ""), "args": args})
    return {"role": "assistant", "content": msg.get("content", ""), "tool_calls": calls}

def normalize_openai(msg):
    calls = []
    for tc in msg.get("tool_calls") or []:
        fn = tc.get("function", {})
        raw = fn.get("arguments") or "{}"
        try: args = json.loads(raw) if isinstance(raw, str) else raw
        except Exception: args = {"command": raw}
        calls.append({"name": fn.get("name", ""), "args": args})
    return {"role": "assistant", "content": msg.get("content") or "", "tool_calls": calls}

def wire_messages(messages, backend_kind):
    """History for the wire: drop our normalized tool_calls shape back out."""
    out = []
    for m in messages:
        if m["role"] == "assistant" and m.get("tool_calls"):
            if backend_kind == "ollama":
                out.append({"role": "assistant", "content": m["content"],
                            "tool_calls": [{"function": {"name": c["name"], "arguments": c["args"]}} for c in m["tool_calls"]]})
            else:
                out.append({"role": "assistant", "content": m["content"], "tool_calls": [
                    {"id": f"call_{i}", "type": "function", "function": {"name": c["name"], "arguments": json.dumps(c["args"])}}
                    for i, c in enumerate(m["tool_calls"])]})
        elif m["role"] == "tool":
            if backend_kind == "ollama":
                out.append({"role": "tool", "content": m["content"]})
            else:
                out.append({"role": "tool", "tool_call_id": m.get("tool_call_id", "call_0"), "content": m["content"]})
        else:
            out.append({"role": m["role"], "content": m["content"]})
    return out

def agent_turn(backend, model, messages, use_tools, stream, allow_shell):
    for _ in range(6):
        reply, streamed = chat_once(backend, model, wire_messages(messages, backend["kind"]), use_tools, stream)
        if stream and streamed: print()
        if not reply["tool_calls"]:
            messages.append({"role": "assistant", "content": reply["content"] or streamed})
            return reply["content"] or streamed
        messages.append(reply)
        for i, c in enumerate(reply["tool_calls"]):
            print(f"  [fox tool] {c['name']}({json.dumps(c['args'])[:200]})")
            result = run_tool(c["name"], c["args"], allow_shell)
            messages.append({"role": "tool", "content": result, "tool_call_id": f"call_{i}"})
    return "(stopped after 6 tool rounds)"

def print_probe(cfg):
    any_ok = False
    for base in candidates(cfg):
        kind, models = probe_one(base)
        if kind:
            any_ok = True
            print(f"● {base}  [{kind}]  models: {', '.join(models[:8]) or '(none listed)'}")
        else:
            print(f"○ {base}  unreachable")
    if not any_ok:
        print("\nNo model backend reachable. Start one with: fox-setup --ollama   "
              "(or run the Fox Services stack: fox-setup --stack fox-services)")
        print("LAN model? Add its URL to $FOX_AGENT_HOSTS or ~/.config/fox-agent/config.json \"hosts\".")
    return 0 if any_ok else 1

def main():
    ap = argparse.ArgumentParser(prog="fox-chat", description="Fox — local agent/chat for Fox-Agentic-OS")
    ap.add_argument("--probe", action="store_true", help="list reachable backends/models and exit")
    ap.add_argument("--once", metavar="PROMPT", help="answer one prompt non-interactively and exit")
    ap.add_argument("--model"); ap.add_argument("--host", help="only use this backend URL")
    ap.add_argument("--yes", action="store_true", help="allow shell tool without prompting")
    ap.add_argument("--no-tools", action="store_true"); ap.add_argument("--no-stream", action="store_true")
    args = ap.parse_args()

    cfg = load_config()
    if args.probe: return print_probe(cfg)
    backend = discover(cfg, only_host=args.host)
    if not backend:
        print("🦊 Fox: no model backend reachable.", file=sys.stderr)
        print("Try: fox-setup --ollama        (local Ollama)\n     fox-setup --stack fox-services (gateway on :8210)\n"
              "     fox-chat --probe           (see what is reachable)", file=sys.stderr)
        return 1
    models = backend["models"]
    model = args.model or pick_model(models, cfg)
    allow_shell = args.yes or os.environ.get("FOX_AGENT_ALLOW_SHELL") == "1"
    stream = not args.no_stream
    system = cfg.get("systemPrompt") or DEFAULT_SYSTEM
    messages = [{"role": "system", "content": system}]
    print(f"🦊 Fox {VERSION} — backend {backend['base']} [{backend['kind']}] model {model or '(none)'!r}")
    if not models: print("  (backend lists no models — pick with /model after pulling one, e.g. `ollama pull qwen3:8b`)")

    def ask(text):
        messages.append({"role": "user", "content": text})
        return agent_turn(backend, model, messages, use_tools=not args.no_tools, stream=stream, allow_shell=allow_shell)

    if args.once:
        out = ask(args.once)
        if not stream: print(out)
        return 0

    try:
        import readline  # noqa: F401  (history/editing in the REPL)
    except Exception:
        pass
    print("Type /help for commands, Ctrl-C/D to exit.\n")
    while True:
        try:
            line = input("🦊› ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nbye 🦊"); return 0
        if not line: continue
        if line.startswith("/"):
            cmd, _, rest = line.partition(" ")
            if cmd in ("/quit", "/exit"): print("bye 🦊"); return 0
            if cmd == "/help":
                print(__doc__.split("REPL commands:")[1].split("Config:")[0].strip()); continue
            if cmd == "/clear": messages[:] = [messages[0]]; continue
            if cmd == "/models":
                kind, ms = probe_one(backend["base"]); print("\n".join(ms) or "(none listed)"); continue
            if cmd == "/model":
                if rest: model = rest.strip()
                print(f"model = {model}"); continue
            if cmd == "/backend": print(backend); continue
            if cmd == "/host":
                nb = discover(cfg, only_host=rest.strip())
                print(nb or f"unreachable: {rest}", ); 
                if nb: backend = nb; models = nb["models"]; model = pick_model(models, cfg)
                continue
            if cmd == "/sys": messages[0] = {"role": "system", "content": rest or DEFAULT_SYSTEM}; continue
            if cmd == "/tools": args.no_tools = rest.strip() == "off"; print(f"tools {'off' if args.no_tools else 'on'}"); continue
            if cmd == "/yes": allow_shell = rest.strip() == "on"; print(f"shell auto-allow = {allow_shell}"); continue
            if cmd == "/save":
                Path(rest.strip() or "fox-chat-transcript.md").write_text(
                    "\n\n".join(f"**{m['role']}**\n{m.get('content','')}" for m in messages)); continue
            print(f"unknown command {cmd} (try /help)"); continue
        try:
            ask(line)
        except urllib.error.URLError as e:
            print(f"  ! backend error: {e}  (try /backend, /host, or fox-status)")

if __name__ == "__main__":
    sys.exit(main())
