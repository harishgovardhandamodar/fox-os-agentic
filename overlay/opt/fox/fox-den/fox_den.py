#!/usr/bin/env python3
"""Fox Den — the Fox-Agentic-OS GNOME agentic interface.

A native GTK4/Adw desktop app (dock: Fox Den; shortcut Super+Shift+F)
fronting the local Fox agent (fox_agent.py): model backends are discovered
automatically (Fox Services gateway :8210, Ollama, vLLM, LM Studio,
llama.cpp, LAN hosts) and the left rail switches specialist modes —
Stocks, News, X feeds, Research, and Study Tutors for kids and students.

Run: fox-den [--check] [--mode stocks|news|x|research|kids|student|chat]
"""
import argparse, json, sys, threading
from pathlib import Path

sys.path.insert(0, "/opt/fox/fox-agent")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "fox-agent"))
import fox_agent as fox  # noqa: E402

def _gtk():
    import gi
    gi.require_version("Gtk", "4.0")
    try:
        gi.require_version("Adw", "1")
        from gi.repository import Adw
    except Exception:
        Adw = None
    from gi.repository import Gdk, GLib, Gtk
    return Gtk, Gdk, GLib, Adw

def check():
    Gtk, Gdk, GLib, Adw = _gtk()
    print(f"Gtk {Gtk.get_major_version()}.{Gtk.get_minor_version()} available; "
          f"Adw: {'yes' if Adw else 'no (Gtk fallback)'}; modes: {', '.join(fox.MODES)}")
    return 0

class FoxDen:
    def __init__(self, app, Gtk, Gdk, GLib, Adw, initial_mode="chat"):
        self.Gtk, self.GL = Gtk, GLib
        self.cfg = fox.load_config()
        self.backend = None; self.model = ""; self.messages = []
        self.mode_name = initial_mode if initial_mode in fox.MODES else "chat"
        self.busy = False
        HeaderBar = Adw.HeaderBar if Adw else Gtk.HeaderBar
        self.win = Gtk.ApplicationWindow(application=app, title="Fox Den")
        self.win.set_default_size(1180, 760)
        try: self.win.set_icon_name("fox-os")
        except Exception: pass
        if Adw:
            try: Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.PREFER_DARK)
            except Exception: pass

        header = HeaderBar()
        title = Gtk.Label(label="<b>🦊 Fox Den</b>"); title.set_use_markup(True)
        header.set_title_widget(title)
        self.save_btn = Gtk.Button(label="Save notes")
        self.save_btn.connect("clicked", self.on_save)
        header.pack_end(self.save_btn)
        new_btn = Gtk.Button(label="New chat")
        new_btn.connect("clicked", lambda *_: self.set_mode(self.mode_name, clear=True))
        header.pack_start(new_btn)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.append(header)
        self.status = Gtk.Label(label="Discovering model backends…", xalign=0)
        self.status.set_margin_start(12); self.status.set_margin_end(12)
        self.status.set_margin_top(6); self.status.set_margin_bottom(6)
        root.append(self.status)

        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        self.sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.sidebar.set_size_request(242, -1)
        self.sidebar.set_margin_start(10); self.sidebar.set_margin_top(10); self.sidebar.set_margin_end(10)
        self.mode_buttons = {}
        for name, mode in fox.MODES.items():
            b = Gtk.Button()
            inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            t = Gtk.Label(label=f"{mode['icon']}  <b>{mode['title']}</b>", xalign=0); t.set_use_markup(True)
            inner.append(t)
            sub = Gtk.Label(label=mode["blurb"], xalign=0)
            sub.set_wrap(True); sub.add_css_class("dim-label"); sub.set_xalign(0)
            inner.append(sub)
            b.set_child(inner)
            b.connect("clicked", lambda _w, n=name: self.set_mode(n, clear=True))
            self.sidebar.append(b); self.mode_buttons[name] = b
        self.shell_switch = Gtk.Switch(valign=Gtk.Align.CENTER)
        swrow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        swlbl = Gtk.Label(label="Allow shell\ntool", xalign=0); swlbl.set_wrap(True)
        swrow.append(swlbl); swrow.append(self.shell_switch)
        self.sidebar.append(swrow)
        body.append(self.sidebar)

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        content.set_margin_start(6); content.set_margin_end(12); content.set_margin_top(10)
        self.welcome = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        content.append(self.welcome)
        self.msgs = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.scroll.set_vexpand(True)
        self.scroll.set_child(self.msgs)
        content.append(self.scroll)

        input_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.entry = Gtk.Entry(); self.entry.set_hexpand(True)
        self.entry.connect("activate", lambda *_: self.on_send())
        self.send_btn = Gtk.Button(label="Ask Fox")
        self.send_btn.connect("clicked", lambda *_: self.on_send())
        input_row.append(self.entry); input_row.append(self.send_btn)
        content.append(input_row)
        body.append(content)
        root.append(body)
        self.win.set_child(root)
        self._add_css()
        self.set_mode(self.mode_name, clear=True)
        threading.Thread(target=self._discover, daemon=True).start()

    def _add_css(self):
        Gtk, GLib = self.Gtk, self.GL
        from gi.repository import Gdk
        css = b"""
        .fox-user { background: rgba(232,116,18,0.20); border-radius: 12px; padding: 8px 12px; }
        .fox-assistant { background: rgba(255,255,255,0.06); border-radius: 12px; padding: 8px 12px; }
        .fox-welcome-title { font-size: 20px; font-weight: bold; }
        """
        provider = Gtk.CssProvider(); provider.load_from_data(css)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    # --- backend / modes -------------------------------------------------
    def _discover(self):
        backend = fox.discover(self.cfg)
        model = fox.pick_model(backend["models"], self.cfg) if backend else ""
        GLib.idle_add(self._discovered, backend, model)

    def _discovered(self, backend, model):
        self.backend, self.model = backend, model
        if backend:
            self.status.set_markup(
                f"● <b>{model or '(no model listed)'}</b> via {backend['base']} [{backend['kind']}]"
                + ("" if backend["models"] else " — pull one: <tt>ollama pull qwen3:8b</tt>"))
        else:
            self.status.set_markup(
                "○ No model backend reachable — run <tt>fox-setup --ollama</tt> or "
                "<tt>fox-setup --stack fox-services</tt>, then reopen Fox Den.")
        return False

    def set_mode(self, name, clear=False):
        self.mode_name = name
        mode = fox.MODES[name]
        for n, b in self.mode_buttons.items():
            b.remove_css_class("suggested-action")
            if n == name: b.add_css_class("suggested-action")
        if clear:
            self.messages = [{"role": "system", "content": mode["system"]}]
            child = self.msgs.get_first_child()
            while child:
                nxt = child.get_next_sibling(); self.msgs.remove(child); child = nxt
            child = self.welcome.get_first_child()
            while child:
                nxt = child.get_next_sibling(); self.welcome.remove(child); child = nxt
            title = self.Gtk.Label(label=f"{mode['icon']} {mode['title']}", xalign=0)
            title.add_css_class("fox-welcome-title"); self.welcome.append(title)
            chips = self.Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            for prompt in mode.get("chips", []):
                chip = self.Gtk.Button(label=prompt)
                chip.connect("clicked", lambda _w, p=prompt: self.entry.set_text(p) or self.on_send())
                chips.append(chip)
            self.welcome.append(chips)
            if mode.get("starter") and not self.entry.get_text():
                self.entry.set_text(mode["starter"])
        self.entry.set_placeholder_text(f"Ask in {mode['title']} mode… (Enter to send)")

    # --- chat ------------------------------------------------------------
    def _bubble(self, text, css, selectable=True):
        lbl = self.Gtk.Label(label=text, xalign=0, wrap=True)
        lbl.set_selectable(selectable)
        if css: lbl.add_css_class(css)
        lbl.set_margin_start(6); lbl.set_margin_end(6)
        self.msgs.append(lbl)
        self._scroll_bottom()
        return lbl

    def _scroll_bottom(self):
        def go():
            adj = self.scroll.get_vadjustment(); adj.set_value(adj.get_upper()); return False
        self.GL.idle_add(go)

    def on_send(self):
        text = self.entry.get_text().strip()
        if not text or self.busy: return
        if not self.backend:
            self._bubble("No model backend yet — start one with fox-setup (see status line above), then try again.", "fox-assistant")
            return
        self.entry.set_text("")
        self.busy = True; self.send_btn.set_sensitive(False)
        self._bubble(text, "fox-user")
        mode = fox.MODES[self.mode_name]
        allowed = None
        if not mode["allow_shell"]:
            allowed = {t["function"]["name"] for t in fox.TOOLS if t["function"]["name"] != "shell"}
        allow_shell = bool(self.shell_switch.get_active()) and mode["allow_shell"]
        reply_lbl = self._bubble("", "fox-assistant")
        state = {"text": ""}
        def on_text(piece):
            state["text"] += piece
            self.GL.idle_add(lambda: reply_lbl.set_text(state["text"]) or self._scroll_bottom() or False)
        def on_tool(name, args, result):
            line = f"🔧 {name}({json.dumps(args)[:160]})" + ("" if result is None else " ✓")
            def add():
                exp = self.Gtk.Expander(label=line)
                body = self.Gtk.Label(label=(result or "running…")[:4000], xalign=0, wrap=True)
                body.set_selectable(True); exp.set_child(body)
                if result is not None: exp.set_expanded(False)
                self.msgs.append(exp); self._scroll_bottom(); return False
            self.GL.idle_add(add)
        messages = self.messages
        messages.append({"role": "user", "content": text})
        def worker():
            try:
                fox.agent_turn(self.backend, self.model, messages, use_tools=True, stream=True,
                               allow_shell=allow_shell, on_text=on_text, on_tool=on_tool, allowed_tools=allowed)
            except Exception as e:
                self.GL.idle_add(lambda: reply_lbl.set_text(state["text"] + f"\n\n! backend error: {e}") or False)
            finally:
                self.GL.idle_add(self._send_done)
        threading.Thread(target=worker, daemon=True).start()

    def _send_done(self):
        self.busy = False; self.send_btn.set_sensitive(True); return False

    def on_save(self, *_):
        notes = Path.home() / "Fox" / "Notes"; notes.mkdir(parents=True, exist_ok=True)
        fname = notes / "fox-den-transcript.md"
        body = "\n\n".join(f"**{m['role']}**\n{m.get('content','')}" for m in self.messages if m["role"] != "tool")
        fname.write_text(f"# Fox Den — {self.mode_name} transcript\n\n{body}\n")
        self.status.set_markup(f"Saved transcript to <tt>{fname}</tt>")
        return False

def main():
    ap = argparse.ArgumentParser(prog="fox-den", description="Fox Den — GNOME agentic interface for Fox-Agentic-OS")
    ap.add_argument("--check", action="store_true", help="verify GTK/Adw imports and exit")
    ap.add_argument("--mode", choices=sorted(fox.MODES), default="chat")
    args = ap.parse_args()
    if args.check: return check()
    Gtk, Gdk, GLib, Adw = _gtk()
    App = Adw.Application if Adw else Gtk.Application
    app = App(application_id="os.foxagentic.FoxDen")
    def on_activate(application):
        win = FoxDen(application, Gtk, Gdk, GLib, Adw, initial_mode=args.mode)
        win.win.present()
    app.connect("activate", on_activate)
    return app.run(sys.argv[:1])

if __name__ == "__main__":
    sys.exit(main())
