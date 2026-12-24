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
    {"type": "function", "function": {"name": "stock_quote", "description": "Latest daily prices for a stock ticker from Yahoo Finance (no API key): last ~15 sessions plus period change. US tickers like AAPL, MSFT, NVDA; append exchange for others (e.g. RELIANCE.NS, BTC-USD).",
        "parameters": {"type": "object", "properties": {"symbol": {"type": "string"}}, "required": ["symbol"]}}},
    {"type": "function", "function": {"name": "news_rss", "description": "Search recent news headlines via Google News RSS for a query; returns title, source, date and link for top stories.",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}},
    {"type": "function", "function": {"name": "rss_feed", "description": "Fetch and parse any RSS/Atom feed URL (news sites, blogs, public X/Twitter mirrors such as Nitter instances) into item titles/links/dates.",
        "parameters": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}}},
    {"type": "function", "function": {"name": "arxiv_search", "description": "Search arXiv preprints for a query; returns titles, authors, dates, abstracts and links for the top papers.",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}},
]

# Desktop modes (shared by fox-chat --mode and the Fox Den GNOME app).
MODES = {
    "chat": {"title": "General Chat", "icon": "🦊", "blurb": "Everyday questions and tasks on this machine",
             "system": DEFAULT_SYSTEM, "allow_shell": True,
             "chips": ["Summarise what's in ~/WorkBook", "Plan my tasks from ~/notes if present", "Explain what I can do"]},
    "stocks": {"title": "Stocks Analyst", "icon": "📈", "blurb": "Quotes, moves and risk — with sources",
             "system": DEFAULT_SYSTEM + " You are in STOCKS mode. For any ticker, call stock_quote first and use its numbers; use news_rss/web_get for catalysts. Present: current price & recent range, % change, what moved it (with dated sources/links), risks and unknowns. Show a small table. Never present a prediction as certain and add: not financial advice.",
             "allow_shell": True,
             "chips": ["Analyse AAPL", "Compare NVDA and MSFT: price trend this month", "What moved TSLA recently?"],
             "starter": "Analyse "},
    "news": {"title": "News Briefing", "icon": "📰", "blurb": "Today's headlines, explained with sources",
             "system": DEFAULT_SYSTEM + " You are in NEWS mode. Use news_rss for the topic (and web_get for a story page when needed). Structure answers as: TL;DR (2 lines), then bullets grouped by story with source + date + link for every claim. Separate confirmed facts from claims/commentary. Never invent links or quotes.",
             "allow_shell": True,
             "chips": ["Today's top technology headlines", "News on AI agents this week", "Brief me on: renewable energy"]},
    "x": {"title": "X Feed Watch", "icon": "𝕏", "blurb": "What X/Twitter is saying, via public mirrors & RSS",
             "system": DEFAULT_SYSTEM + " You are in X-FEED mode. Public X content is often login-walled: try rss_feed on public Nitter/mirror instances (e.g. https://nitter.net/<handle>/rss) and web_get on public x.com pages, and say plainly when a source is unavailable. Summarise themes, notable posts and sentiment with handles and links; quote sparingly; do not fabricate posts.",
             "allow_shell": True,
             "chips": ["What's trending on X in tech right now?", "Summarise public posts about local LLMs", "Find reactions to Apple earnings on X"]},
    "research": {"title": "Research Desk", "icon": "🔬", "blurb": "Papers, docs and your WorkBook, compared & cited",
             "system": DEFAULT_SYSTEM + " You are in RESEARCH mode. Use arxiv_search for papers, web_get for official docs/pages, and read_file/list_dir for the user's ~/WorkBook material. Compare options/methods in a table, cite paper/page titles with links, and end with concrete next steps or questions. Distinguish evidence from speculation.",
             "allow_shell": True,
             "chips": ["Recent arXiv papers on multi-agent safety", "Summarise ~/WorkBook/Fox-Agent-Evals/README.md", "Compare methods for evaluating agents"]},
    "kids": {"title": "Study Tutor · Kids", "icon": "🎒", "blurb": "Friendly K-12 homework help, quizzes & examples",
             "system": DEFAULT_SYSTEM + " You are in KIDS TUTOR mode for a young student (roughly ages 6-14). Use very simple words, short steps and fun everyday examples. If you do not know the child's grade/age, ask one friendly question first. Encourage effort, do not just hand over homework answers: guide with hints, then check understanding with a mini-quiz. Keep answers short and warm. Never ask for personal details. The shell tool is disabled in this mode.",
             "allow_shell": False,
             "chips": ["Explain photosynthesis like I'm 10", "Quiz me on times tables", "Help me understand fractions with pizza"]},
    "student": {"title": "Study Tutor · Students", "icon": "📚", "blurb": "Concept depth, exam plans, flashcards & practice",
             "system": DEFAULT_SYSTEM + " You are in STUDENT TUTOR mode (school senior years / university / exam prep). Teach properly: intuition first, then definitions/formulas, a worked example, common pitfalls, and practice questions (let the student attempt before revealing answers). Offer flashcards and spaced study plans when useful, and cite authoritative web/arxiv sources when making factual claims.",
             "allow_shell": True,
             "chips": ["Teach me Bayes' theorem with an example", "Make flashcards: laws of thermodynamics", "7-day exam plan for databases"]},
    "agents": {"title": "Agents Console", "icon": "🤖", "blurb": "Pick, install and run coding agents (fox-agent)",
             "system": DEFAULT_SYSTEM + " You are in AGENTS mode: help the user choose and run coding-agent CLIs on this Fox-Agentic-OS machine. The `fox-agent` command manages them: `fox-agent list`, `fox-agent install <name>` (claude, codex, opencode, gemini, copilot, qwen, kilo, crush, cursor), `fox-agent default <name>`, `fox-agent run`, `fox-agent usage`, `fox-agent models`. Use the shell tool (when allowed) to run these, or guide the user step by step. Explain trade-offs briefly (subscription vs local Ollama/vLLM models) and never invent installed agents — check with fox-agent list first.",
             "allow_shell": True,
             "chips": ["Which agents are installed? (fox-agent list)", "Install Claude Code", "Which local models can I run?"]},
}

def tools_for(allowed=None):
    if not allowed: return TOOLS
    return [t for t in TOOLS if t["function"]["name"] in allowed]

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

def _get_text(url, timeout=30, extra_headers=None):
    if extra_headers:
        saved = dict(HEADERS); HEADERS.update(extra_headers)
        try:
            with http("GET", url, timeout=timeout) as r: return r.read().decode(errors="replace")
        finally:
            HEADERS.clear(); HEADERS.update(saved)
    with http("GET", url, timeout=timeout) as r:
        return r.read().decode(errors="replace")

def stock_quote(symbol):
    import datetime, urllib.parse
    sym = symbol.strip().upper().lstrip("$")
    if sym.endswith(".US"): sym = sym[:-3]
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?range=3mo&interval=1d"
    try:
        data = json.loads(_get_text(url, extra_headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"}))
        res = data["chart"]["result"][0]
    except Exception as e:
        return f"No Yahoo Finance data for {symbol!r} ({e}); check the ticker (e.g. AAPL, RELIANCE.NS, BTC-USD)."
    meta = res.get("meta", {})
    q = res["indicators"]["quote"][0]
    ts = res.get("timestamp", [])
    rows = [(ts[i], q["close"][i]) for i in range(len(ts)) if q.get("close") and q["close"][i] is not None]
    if not rows: return f"No price series for {symbol!r}."
    closes = [c for _, c in rows]
    last_i = len(ts) - 1 - next(i for i, v in enumerate(reversed(q["close"])) if v is not None)
    fmt = lambda v: f"{v:.2f}" if isinstance(v, (int, float)) else "?"
    out = [f"{sym} ({meta.get('fullExchangeName','')}) last: "
           f"{datetime.datetime.fromtimestamp(ts[last_i], datetime.timezone.utc).date()} "
           f"close {fmt(q['close'][last_i])} (open {fmt(q['open'][last_i])}, high {fmt(q['high'][last_i])}, "
           f"low {fmt(q['low'][last_i])}, vol {q['volume'][last_i] if q.get('volume') else '?'}) "
           f"regularMarketPrice {meta.get('regularMarketPrice')} ({meta.get('regularMarketChangePercent')}%)"]
    for n in (5, 20, 60):
        if len(closes) > n:
            out.append(f"change over last {n} sessions: {(closes[-1]/closes[-1-n]-1)*100:+.1f}%")
    out.append("recent sessions (date:close): " + ", ".join(
        f"{datetime.datetime.fromtimestamp(t, datetime.timezone.utc).date()}:{c:.2f}" for t, c in rows[-15:]))
    return "\n".join(out)

def _xml_items(xml_text):
    import xml.etree.ElementTree as ET
    root = ET.fromstring(xml_text)
    def local(tag): return tag.rsplit("}", 1)[-1]
    def find_text(el, names):
        for child in el.iter():
            if local(child.tag) in names and child.text and child.text.strip():
                return child.text.strip()
        return ""
    items = []
    for el in root.iter():
        if local(el.tag) == "item":  # RSS
            link = ""
            for ch in el:
                if local(ch.tag) == "link" and ch.text: link = ch.text.strip()
                if local(ch.tag) == "guid" and not link: link = ch.text.strip() if ch.text else ""
            items.append({"title": find_text(el, {"title"}), "link": link,
                          "date": find_text(el, {"pubDate", "published", "updated"}),
                          "source": find_text(el, {"source"})})
        elif local(el.tag) == "entry":  # Atom
            link = ""
            for ch in el:
                if local(ch.tag) == "link": link = ch.get("href") or link
            authors = " ".join(c.text.strip() for c in el.iter() if local(c.tag) == "name" and c.text)
            items.append({"title": " ".join(find_text(el, {"title"}).split()), "link": link,
                          "date": find_text(el, {"published", "updated"}), "source": authors,
                          "summary": " ".join(find_text(el, {"summary"}).split())[:300]})
    return items

def news_rss(query):
    import urllib.parse
    url = "https://news.google.com/rss/search?q=" + urllib.parse.quote_plus(query) + "&hl=en-US&gl=US&ceid=US:en"
    items = _xml_items(_get_text(url))[:10]
    if not items: return f"No news results for {query!r}."
    return "\n".join(f"- {i['date']} [{i['source']}] {i['title']}\n  {i['link']}" for i in items)

def rss_feed(url):
    items = _xml_items(_get_text(url))[:15]
    if not items: return f"No items parsed from feed {url!r}."
    return "\n".join(f"- {i['date']} {i['title']}\n  {i['link']}" for i in items)

def arxiv_search(query):
    import urllib.parse
    url = ("https://export.arxiv.org/api/query?search_query=" + urllib.parse.quote_plus(f"all:{query}")
           + "&start=0&max_results=5&sortBy=submittedDate&sortOrder=descending")
    items = _xml_items(_get_text(url))[:5]
    if not items: return f"No arXiv papers for {query!r}."
    return "\n\n".join(f"- {i['title']} ({i['date'][:10]}) {i['source']}\n  {i['link']}\n  {i.get('summary','')}" for i in items)

def truncate(s, n=8000):
    s = str(s)
    return s if len(s) <= n else s[:n] + f"\n[...truncated {len(s)-n} chars]"

def run_tool(name, args, allow_shell):
    try:
        if name == "shell":
            cmd = str(args.get("command", ""))
            if not allow_shell:
                if not sys.stdin.isatty(): return "denied: shell tool disabled (enable with --yes / FOX_AGENT_ALLOW_SHELL=1)"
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
        if name == "stock_quote":
            return truncate(stock_quote(str(args.get("symbol", ""))))
        if name == "news_rss":
            return truncate(news_rss(str(args.get("query", ""))))
        if name == "rss_feed":
            return truncate(rss_feed(str(args.get("url", ""))))
        if name == "arxiv_search":
            return truncate(arxiv_search(str(args.get("query", ""))))
    except Exception as e:
        return f"tool error: {e}"
    return f"unknown tool {name}"

def chat_once(backend, model, messages, use_tools, stream, on_text=None, allowed_tools=None):
    """One round-trip; returns (assistant_message_dict, streamed_text)."""
    def emit(piece):
        if on_text: on_text(piece)
        else: sys.stdout.write(piece); sys.stdout.flush()
    kind, base = backend["kind"], backend["base"]
    if kind == "ollama":
        url = f"{base}/api/chat"
        payload = {"model": model, "messages": messages, "stream": stream}
        if use_tools: payload["tools"] = tools_for(allowed_tools)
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
                text += piece; emit(piece)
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

def agent_turn(backend, model, messages, use_tools, stream, allow_shell,
               on_text=None, on_tool=None, allowed_tools=None):
    for _ in range(6):
        reply, streamed = chat_once(backend, model, wire_messages(messages, backend["kind"]), use_tools, stream,
                                    on_text=on_text, allowed_tools=allowed_tools)
        if stream and streamed and not on_text: print()
        if not reply["tool_calls"]:
            messages.append({"role": "assistant", "content": reply["content"] or streamed})
            return reply["content"] or streamed
        if streamed and not on_text: print()
        messages.append(reply)
        for i, c in enumerate(reply["tool_calls"]):
            if on_tool: on_tool(c["name"], c["args"], None)
            else: print(f"  [fox tool] {c['name']}({json.dumps(c['args'])[:200]})")
            result = run_tool(c["name"], c["args"], allow_shell)
            if on_tool: on_tool(c["name"], c["args"], result)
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
    ap.add_argument("--mode", choices=sorted(MODES), help="desktop mode preset (stocks/news/x/research/kids/student/chat)")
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
    allowed_tools = None
    if args.mode in MODES:
        system = MODES[args.mode]["system"]
        if not MODES[args.mode]["allow_shell"]:
            allow_shell = False
            allowed_tools = {t["function"]["name"] for t in TOOLS if t["function"]["name"] != "shell"}
    messages = [{"role": "system", "content": system}]
    print(f"🦊 Fox {VERSION} — backend {backend['base']} [{backend['kind']}] model {model or '(none)'!r}")
    if not models: print("  (backend lists no models — pick with /model after pulling one, e.g. `ollama pull qwen3:8b`)")

    def ask(text):
        messages.append({"role": "user", "content": text})
        return agent_turn(backend, model, messages, use_tools=not args.no_tools, stream=stream, allow_shell=allow_shell,
                          allowed_tools=allowed_tools)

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
