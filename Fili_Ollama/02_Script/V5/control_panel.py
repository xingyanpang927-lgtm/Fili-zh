#!/usr/bin/env python3.11
"""
InDesign Agent V5 — Control Panel
Single window for all settings + pipeline actions.
Run: python3.11 02_Script/V5/control_panel.py
NOTE: Must use python3.11 (Homebrew) — system python3's Tk 8.5 is broken on macOS 26.
"""

import tkinter as tk
from tkinter import ttk, filedialog
import json, os, re, shutil, subprocess, tempfile, threading, sys, time

# ── Optional: Pillow for image thumbnails ───────────────────────────────
try:
    from PIL import Image, ImageTk
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

# ── Optional: tkinterdnd2 for Finder drag-and-drop ──────────────────────
try:
    from tkinterdnd2 import TkinterDnD, DND_FILES
    DND_AVAILABLE = True
    BASE_TK = TkinterDnD.Tk
except ImportError:
    DND_AVAILABLE = False
    BASE_TK = tk.Tk

# ── Paths ──────────────────────────────────────────────────────────────
SCRIPT_DIR   = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "../.."))
CONFIG_PATH  = os.path.join(PROJECT_ROOT, "config.json")

SCRIPTS = {
    "sort":  os.path.join(SCRIPT_DIR,   "01_Sorting_Agent.py"),
    "brain": os.path.join(PROJECT_ROOT, "02_Script/00_Brain_Builder.py"),
    "run":   os.path.join(SCRIPT_DIR,   "Auto_Agent_V5.py"),
}

SLOT_KEYS  = ["Slot_A", "Slot_B", "Slot_C"]
SLOT_LABEL = {"Slot_A": "Slot  A", "Slot_B": "Slot  B", "Slot_C": "Slot  C"}

# ── Colours ────────────────────────────────────────────────────────────
BG       = "#f2f2f2"
DARK     = "#1c1c1e"
ACCENT   = "#0071e3"   # Apple blue
GREEN    = "#34c759"
PURPLE   = "#5856d6"
MUTED    = "#8e8e93"
CONSOLE  = "#1c1c1e"
CON_FG   = "#e5e5e7"
SEPARATOR= "#d1d1d6"

# ── Config I/O ─────────────────────────────────────────────────────────
def load_config():
    with open(CONFIG_PATH, "r") as f:
        return json.load(f)

def write_config(cfg):
    with open(CONFIG_PATH, "w") as f:
        json.dump(cfg, f, indent=4, ensure_ascii=False)

# ── Image count helper ─────────────────────────────────────────────────
VALID_EXT     = (".png", ".jpg", ".jpeg", ".webp", ".heic", ".dng", ".psd", ".gif")
RAW_DROP_DIR  = os.path.join(PROJECT_ROOT, "00_Raw_Drop")
MATERIALS_DIR = os.path.join(PROJECT_ROOT, "03_Materials")
NOTES_FOLDER  = os.path.join(PROJECT_ROOT, "06_Notes")     # drag-dropped .md notes
NOTE_EXT      = (".md", ".markdown", ".txt")

# Manual Route — category table: (display_label, folder_name, category_key, is_slotted)
ROUTE_CATS = [
    ("Primary Research",   "01_PrimaryResearch",   "PrimaryResearch",   True),
    ("Workshops",          "02_Workshops",          "Workshops",         True),
    ("Secondary Research", "03_SecondaryResearch",  "SecondaryResearch", True),
    ("Process",            "04_Process",            "Process",           True),
    ("Unsorted",           "05_Unsorted",           "Unsorted",          False),
]

def count_images_in_slot(slot_key):
    total = 0
    mats  = os.path.join(PROJECT_ROOT, "03_Materials")
    for cat in os.listdir(mats):
        cat_path  = os.path.join(mats, cat)
        slot_path = os.path.join(cat_path, slot_key)
        if not os.path.isdir(slot_path):
            continue
        for root, _, files in os.walk(slot_path):
            total += sum(1 for f in files if f.lower().endswith(VALID_EXT) and not f.startswith("."))
    return total

# ── Thumbnail helper ────────────────────────────────────────────────────
_THUMB_CACHE  = {}   # in-memory: (path, mtime, size) → ImageTk.PhotoImage
_THUMB_NATIVE = {'.png', '.jpg', '.jpeg', '.webp', '.gif'}

def get_thumbnail(img_path, size=64):
    """Return an ImageTk.PhotoImage thumbnail or None.

    Cached in memory by (path, mtime, size). For .heic/.dng/.psd Pillow
    can't decode natively, so sips converts to a temp JPEG first.
    """
    if not PIL_AVAILABLE:
        return None
    try:
        mtime = os.path.getmtime(img_path)
    except OSError:
        return None
    key = (img_path, mtime, size)
    if key in _THUMB_CACHE:
        return _THUMB_CACHE[key]

    ext       = os.path.splitext(img_path)[1].lower()
    src_path  = img_path
    tmp_path  = None

    if ext not in _THUMB_NATIVE:
        try:
            with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as tmp:
                tmp_path = tmp.name
            r = subprocess.run(
                ['sips', '-Z', str(size * 2), '-s', 'format', 'jpeg',
                 img_path, '--out', tmp_path],
                capture_output=True, timeout=10
            )
            if r.returncode == 0 and os.path.getsize(tmp_path) > 0:
                src_path = tmp_path
        except Exception:
            pass

    try:
        with Image.open(src_path) as img:
            img.thumbnail((size, size), Image.Resampling.LANCZOS)
            photo = ImageTk.PhotoImage(img)
    except Exception:
        photo = None
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try: os.unlink(tmp_path)
            except OSError: pass

    if photo is not None:
        _THUMB_CACHE[key] = photo
        # Evict oldest entries if cache grows too large
        if len(_THUMB_CACHE) > 400:
            for k in list(_THUMB_CACHE.keys())[:100]:
                del _THUMB_CACHE[k]
    return photo

# ── Main App ───────────────────────────────────────────────────────────
class ControlPanel(BASE_TK):

    def __init__(self):
        super().__init__()
        self.title("InDesign Agent  ·  V5")
        self.configure(bg=BG)
        self.resizable(True, True)   # resizable in both directions

        cfg = load_config()

        # State
        self.slot_names  = {k: tk.StringVar(value=cfg["slots"].get(k, k)) for k in SLOT_KEYS}
        self.active_slot = tk.StringVar(value=cfg.get("active_slot", "Slot_A"))
        self.target_slot = tk.StringVar(value=cfg.get("target_slot") or "All")
        self._running    = False

        # Template config — user's own InDesign template + its capacity map
        _tpl = cfg.get("template", {}) or {}
        self.template_path = tk.StringVar(value=_tpl.get("path", ""))
        self._cap_init = _tpl.get("capacity_map") or {
            "4": 3, "5": 9, "6": 6, "7": 3, "8": 1, "9": 4, "10": 3, "11": 8
        }
        self._roles_init = _tpl.get("roles") or {}
        self._cap_text = None   # tk.Text — set in _build()
        self._initial_brain_ctx = cfg.get("brain_context", "")
        self._brain_ctx  = None   # tk.Text widget — set in _build()

        # Live-updating radio labels for render target section
        self.rt_labels = {}
        for k in SLOT_KEYS:
            var = tk.StringVar()
            self.rt_labels[k] = var
            self._bind_rt_label(k, var)

        self._build()
        # Open at content size, capped to the screen. The settings area scrolls,
        # so shrinking the window hides nothing — controls stay reachable.
        self.update_idletasks()
        body_h = self._scroll_body.winfo_reqheight()
        con_h  = self._con_outer.winfo_reqheight() if getattr(self, "_con_outer", None) else 0
        ideal  = 52 + body_h + con_h + 6
        w = 560 + 18
        h = min(ideal, self.winfo_screenheight() - 80)
        x = max(0, (self.winfo_screenwidth() - w) // 2)
        self.geometry(f"{w}x{h}+{x}+20")

    # ── Label binding ───────────────────────────────────────────────────
    def _bind_rt_label(self, key, var):
        def update(*_):
            var.set(f"{key.replace('_', ' ')}   ·   {self.slot_names[key].get()}")
        self.slot_names[key].trace_add("write", update)
        update()

    # ── UI builder ─────────────────────────────────────────────────────
    def _build(self):
        W = 560

        # ── Header ────────────────────────────────────────────────
        hdr = tk.Frame(self, bg=DARK, width=W, height=52)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)
        tk.Label(hdr, text="InDesign Agent   V5",
                 font=("Helvetica Neue", 15, "bold"),
                 fg="white", bg=DARK).place(relx=0.5, rely=0.5, anchor="center")

        # Scrollable middle — shrinking the window scrolls instead of hiding controls.
        mid = tk.Frame(self, bg=BG)
        mid.pack(side="top", fill="both", expand=True)
        canvas = tk.Canvas(mid, bg=BG, highlightthickness=0, width=W)
        vsb = ttk.Scrollbar(mid, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        body = tk.Frame(canvas, bg=BG, padx=24, pady=10)
        bwin = canvas.create_window((0, 0), window=body, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(bwin, width=e.width))
        body.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        def _wheel(e):
            canvas.yview_scroll(-1 if e.delta > 0 else 1, "units")
        canvas.bind("<Enter>", lambda e: canvas.bind_all("<MouseWheel>", _wheel))
        canvas.bind("<Leave>", lambda e: canvas.unbind_all("<MouseWheel>"))
        self._scroll_body = body

        # ── SLOTS ─────────────────────────────────────────────────
        self._label(body, "PROJECT SLOTS")

        slots_frame = tk.Frame(body, bg=BG)
        slots_frame.pack(fill="x", pady=(6, 14))

        self.count_labels = {}
        for key in SLOT_KEYS:
            row = tk.Frame(slots_frame, bg=BG)
            row.pack(fill="x", pady=4)

            # Slot key label
            tk.Label(row, text=SLOT_LABEL[key],
                     font=("Helvetica Neue", 12, "bold"),
                     fg=DARK, bg=BG, width=8, anchor="w").pack(side="left")

            # Editable name — explicit fg=DARK because macOS 26 defaults to white text
            e = tk.Entry(row, textvariable=self.slot_names[key],
                         font=("Helvetica Neue", 12),
                         width=22, relief="flat", bd=0,
                         highlightthickness=1, highlightbackground=SEPARATOR,
                         highlightcolor=ACCENT,
                         bg="white", fg=DARK, insertbackground=DARK)
            e.pack(side="left", ipady=4, padx=(0, 14))

            # Sort-into radio
            tk.Radiobutton(row, text="Sort into",
                           variable=self.active_slot, value=key,
                           font=("Helvetica Neue", 11),
                           bg=BG, fg=DARK, selectcolor=BG,
                           activebackground=BG).pack(side="left", padx=(0, 8))

            # Image count badge
            n   = count_images_in_slot(key)
            lbl = tk.Label(row, text=f"{n} imgs",
                           font=("Helvetica Neue", 10),
                           fg=MUTED, bg=BG)
            lbl.pack(side="left")
            self.count_labels[key] = lbl

        self._sep(body)

        # ── RENDER TARGET ──────────────────────────────────────────
        self._label(body, "RENDER TARGET")

        rt_frame = tk.Frame(body, bg=BG)
        rt_frame.pack(fill="x", pady=(6, 14))

        for key in SLOT_KEYS:
            tk.Radiobutton(rt_frame, textvariable=self.rt_labels[key],
                           variable=self.target_slot, value=key,
                           font=("Helvetica Neue", 12),
                           bg=BG, fg=DARK, selectcolor=BG,
                           activebackground=BG).pack(anchor="w", pady=2)

        tk.Radiobutton(rt_frame, text="All slots  —  combined book",
                       variable=self.target_slot, value="All",
                       font=("Helvetica Neue", 12),
                       bg=BG, fg=DARK, selectcolor=BG,
                       activebackground=BG).pack(anchor="w", pady=2)

        self._sep(body)

        # ── TEMPLATE ───────────────────────────────────────────────
        self._label(body, "TEMPLATE")

        tpl_frame = tk.Frame(body, bg=BG)
        tpl_frame.pack(fill="x", pady=(6, 4))

        path_row = tk.Frame(tpl_frame, bg=BG)
        path_row.pack(fill="x", pady=(0, 6))
        tk.Label(path_row, text="File", font=("Helvetica Neue", 12),
                 fg=DARK, bg=BG, width=6, anchor="w").pack(side="left")
        tk.Entry(path_row, textvariable=self.template_path,
                 font=("Helvetica Neue", 11),
                 relief="flat", bd=0, highlightthickness=1,
                 highlightbackground=SEPARATOR, highlightcolor=ACCENT,
                 bg="white", fg=DARK, insertbackground=DARK
                 ).pack(side="left", fill="x", expand=True, ipady=4, padx=(0, 8))
        tk.Button(path_row, text="Browse…", command=self._browse_template,
                  bg=BG, fg=DARK, font=("Helvetica Neue", 11),
                  relief="flat", bd=0, padx=10, pady=4, cursor="hand2",
                  highlightbackground=SEPARATOR, highlightthickness=1
                  ).pack(side="left")

        cap_hdr = tk.Frame(tpl_frame, bg=BG)
        cap_hdr.pack(fill="x", pady=(10, 2))
        tk.Label(cap_hdr, text="CAPACITY MAP   ·   page = images per page",
                 font=("Helvetica Neue", 9, "bold"), fg=MUTED, bg=BG).pack(side="left")
        self.btn_scan = tk.Button(cap_hdr, text="🔎  Scan Template",
                                  command=self._scan_template,
                                  bg=BG, fg=DARK, font=("Helvetica Neue", 11, "bold"),
                                  relief="flat", bd=0, padx=10, pady=4, cursor="hand2",
                                  activebackground=BG, activeforeground=DARK,
                                  highlightbackground=ACCENT, highlightthickness=2)
        self.btn_scan.pack(side="right")

        self._cap_text = tk.Text(tpl_frame, font=("Menlo", 11),
                                 height=3, padx=8, pady=6,
                                 relief="flat", bd=0, highlightthickness=1,
                                 highlightbackground=SEPARATOR, highlightcolor=ACCENT,
                                 bg="white", fg=DARK, insertbackground=DARK, wrap="none")
        self._cap_text.pack(fill="x", pady=(0, 2))
        self._cap_text.insert("1.0", self._cap_map_to_text(self._cap_init, self._roles_init))

        tk.Label(tpl_frame,
                 text="page = images : role   ·   role purpose tag: hero / feature / grid / process / workshops …",
                 font=("Helvetica Neue", 10), fg=MUTED, bg=BG
                 ).pack(anchor="w", pady=(2, 4))

        self._sep(body)

        # ── NOTES (Markdown · drag & drop, extractive AI) ──────────
        self._label(body, "NOTES  ·  MARKDOWN")
        nz_outer = tk.Frame(body, bg=ACCENT, padx=2, pady=2)
        nz_outer.pack(fill="x", pady=(6, 2))
        nz = tk.Frame(nz_outer, bg="white", height=50, cursor="hand2")
        nz.pack(fill="both"); nz.pack_propagate(False)
        nz_text = ("📝   Drag .md notes here  —  or click to browse" if DND_AVAILABLE
                   else "📝   Click to add .md notes")
        nz_lbl = tk.Label(nz, text=nz_text, font=("Helvetica Neue", 11),
                          fg=DARK, bg="white", cursor="hand2")
        nz_lbl.pack(expand=True)
        if DND_AVAILABLE:
            for w in (nz, nz_lbl):
                w.drop_target_register(DND_FILES)
                w.dnd_bind('<<Drop>>', lambda e: self._add_notes_drop(e.data))
        for w in (nz, nz_lbl):
            w.bind("<Button-1>", lambda _: self._add_notes_browse())

        nrow = tk.Frame(body, bg=BG)
        nrow.pack(fill="x", pady=(2, 4))
        self._notes_count = tk.Label(nrow, text="", font=("Helvetica Neue", 10),
                                     fg=MUTED, bg=BG, anchor="w")
        self._notes_count.pack(side="left")
        clr = tk.Label(nrow, text="Clear", font=("Helvetica Neue", 9),
                       fg=ACCENT, bg=BG, cursor="hand2")
        clr.pack(side="right")
        clr.bind("<Button-1>", lambda _: self._clear_notes())
        self._refresh_notes_count()

        self._sep(body)

        # ── BRAIN BUILDER CONTEXT ──────────────────────────────────
        self._label(body, "BRAIN BUILDER CONTEXT")

        self._brain_ctx = tk.Text(
            body,
            font=("Helvetica Neue", 12),
            height=3, padx=8, pady=6,
            relief="flat", bd=0,
            highlightthickness=1,
            highlightbackground=SEPARATOR,
            highlightcolor=ACCENT,
            bg="white", fg=DARK,
            wrap="word",
            insertbackground=DARK
        )
        self._brain_ctx.pack(fill="x", pady=(4, 2))

        if self._initial_brain_ctx:
            self._brain_ctx.insert("1.0", self._initial_brain_ctx)
        else:
            # Placeholder hint
            self._brain_ctx.insert("1.0", 'Describe your project — e.g. "My project explores identity through handmade ceramics and collage."')
            self._brain_ctx.config(fg=MUTED)

        def _on_focus_in(e):
            if self._brain_ctx.cget("fg") == MUTED:
                self._brain_ctx.delete("1.0", "end")
                self._brain_ctx.config(fg=DARK)

        def _on_focus_out(e):
            if not self._brain_ctx.get("1.0", "end-1c").strip():
                self._brain_ctx.insert("1.0", 'Describe your project — e.g. "My project explores identity through handmade ceramics and collage."')
                self._brain_ctx.config(fg=MUTED)

        self._brain_ctx.bind("<FocusIn>",  _on_focus_in)
        self._brain_ctx.bind("<FocusOut>", _on_focus_out)

        self._sep(body)

        # ── Save button ────────────────────────────────────────────
        save_row = tk.Frame(body, bg=BG)
        save_row.pack(fill="x", pady=(0, 14))
        self._button(save_row, "💾   Save Settings", self._save, DARK).pack(side="right")

        self._sep(body)

        # ── PIPELINE ──────────────────────────────────────────────
        self._label(body, "PIPELINE")

        # Stage 1 — prepare the material
        tk.Label(body, text="1 · prepare", font=("Helvetica Neue", 9),
                 fg=MUTED, bg=BG).pack(anchor="w", pady=(2, 0))
        pipe_row = tk.Frame(body, bg=BG)
        pipe_row.pack(fill="x", pady=(2, 6))
        self.btn_inbox = self._button(pipe_row, "📥  Drop Inbox",   self._open_drop_inbox, ACCENT)
        self.btn_sort  = self._button(pipe_row, "🔀  Sort",          lambda: self._run("sort"), ACCENT)
        self.btn_route = self._button(pipe_row, "🗂️  Manual Route", self._open_manual_route, DARK)
        for b in (self.btn_inbox, self.btn_sort, self.btn_route):
            b.pack(side="left", padx=(0, 8))

        # Stage 2 — build the book
        tk.Label(body, text="2 · build", font=("Helvetica Neue", 9),
                 fg=MUTED, bg=BG).pack(anchor="w", pady=(2, 0))
        pipe_row2 = tk.Frame(body, bg=BG)
        pipe_row2.pack(fill="x", pady=(2, 4))
        self.btn_brain = self._button(pipe_row2, "🧠  Brain",         lambda: self._run("brain"), PURPLE)
        self.btn_run   = self._button(pipe_row2, "✨  Generate Book", lambda: self._run("run"),   GREEN)
        self.btn_delta = self._button(pipe_row2, "🔄  Add Pages",    lambda: self._run("run", ["--delta"]), "#ff9f0a")
        for b in (self.btn_brain, self.btn_run, self.btn_delta):
            b.pack(side="left", padx=(0, 8))

        self._pipeline_btns = [self.btn_sort, self.btn_brain, self.btn_run,
                                self.btn_inbox, self.btn_delta, self.btn_route,
                                self.btn_scan]

        # ── CONSOLE (pinned at the bottom) ─────────────────────────
        con_outer = tk.Frame(self, bg=CONSOLE)
        con_outer.pack(side="bottom", fill="x")
        self._con_outer = con_outer

        # Console header strip
        con_hdr = tk.Frame(con_outer, bg="#2c2c2e", height=26)
        con_hdr.pack(fill="x")
        con_hdr.pack_propagate(False)
        tk.Label(con_hdr, text="OUTPUT",
                 font=("Helvetica Neue", 9, "bold"),
                 fg=MUTED, bg="#2c2c2e").pack(side="left", padx=12, pady=4)
        self.clear_btn = tk.Label(con_hdr, text="clear",
                                  font=("Helvetica Neue", 9),
                                  fg=MUTED, bg="#2c2c2e", cursor="hand2")
        self.clear_btn.pack(side="right", padx=12)
        self.clear_btn.bind("<Button-1>", lambda _: self._clear_console())

        scroll = ttk.Scrollbar(con_outer, orient="vertical")
        scroll.pack(side="right", fill="y")

        self.console = tk.Text(con_outer,
                               bg=CONSOLE, fg=CON_FG,
                               font=("Menlo", 11),
                               height=6, padx=14, pady=8,
                               bd=0, relief="flat",
                               yscrollcommand=scroll.set,
                               state="disabled", wrap="word",
                               insertbackground=CON_FG)
        self.console.pack(fill="both", expand=True)
        scroll.config(command=self.console.yview)

        self.console.tag_config("ok",   foreground="#34c759")
        self.console.tag_config("warn", foreground="#ff9f0a")
        self.console.tag_config("err",  foreground="#ff453a")
        self.console.tag_config("dim",  foreground=MUTED)

        self._log("> Ready.  Adjust settings above, then launch the pipeline.\n", "dim")

    # ── Helpers ────────────────────────────────────────────────────────
    def _label(self, parent, text):
        tk.Label(parent, text=text,
                 font=("Helvetica Neue", 9, "bold"),
                 fg=MUTED, bg=BG).pack(anchor="w", pady=(0, 2))

    def _sep(self, parent):
        tk.Frame(parent, bg=SEPARATOR, height=1).pack(fill="x", pady=(0, 8))

    def _button(self, parent, label, cmd, color):
        # macOS 26: tk.Button ignores `bg=` — the native button surface
        # overrides it, leaving any `fg="white"` invisible. Use DARK text
        # so labels stay readable, and put the colour on highlightbackground
        # to give each button a coloured border that still identifies it.
        return tk.Button(parent, text=label, command=cmd,
                         bg=color, fg=DARK,
                         font=("Helvetica Neue", 12, "bold"),
                         relief="flat", bd=0,
                         padx=14, pady=8,
                         cursor="hand2",
                         activebackground=color,
                         activeforeground=DARK,
                         highlightbackground=color,
                         highlightthickness=2)

    # ── Actions ────────────────────────────────────────────────────────
    def _save(self):
        cfg = load_config()
        for k in SLOT_KEYS:
            cfg["slots"][k] = self.slot_names[k].get()
        cfg["active_slot"] = self.active_slot.get()
        cfg["target_slot"] = None if self.target_slot.get() == "All" \
                             else self.target_slot.get()
        # Brain context — don't save if it's still the placeholder
        ctx = self._brain_ctx.get("1.0", "end-1c").strip()
        cfg["brain_context"] = "" if self._brain_ctx.cget("fg") == MUTED else ctx
        _cap, _roles = self._parse_cap_text()
        cfg["template"] = {
            "path":         self.template_path.get().strip(),
            "capacity_map": _cap,
            "roles":        _roles,
        }
        write_config(cfg)
        self._refresh_counts()
        active_name = cfg["slots"].get(cfg["active_slot"], cfg["active_slot"])
        target_name = cfg["slots"].get(cfg["target_slot"], "All") \
                      if cfg["target_slot"] else "All"
        self._log(
            f"> ✅ Saved.   Sort → {cfg['active_slot']} ({active_name})"
            f"   Render → {target_name}\n",
            "ok"
        )

    def _refresh_counts(self):
        for key, lbl in self.count_labels.items():
            n = count_images_in_slot(key)
            lbl.config(text=f"{n} imgs")

    # ── Template helpers ─────────────────────────────────────────────────
    @staticmethod
    def _default_role(cap):
        """Sensible default purpose tag derived from a page's image capacity."""
        if cap <= 1:
            return "hero"
        if cap >= 5:
            return "grid"
        return "feature"

    def _cap_map_to_text(self, m, roles=None):
        """Render a {page: capacity} (+ optional {page: role}) map as editable
        'page = count : role' lines. Role is shown for every page (default-derived
        if not set) so it's easy to see and edit."""
        roles = roles or {}
        try:
            items = sorted(((int(k), int(v)) for k, v in m.items()), key=lambda x: x[0])
        except Exception:
            items = []
        lines = []
        for k, v in items:
            role = str(roles.get(str(k), roles.get(k, "")) or "").strip() or self._default_role(v)
            lines.append(f"{k} = {v} : {role}")
        return "\n".join(lines)

    def _parse_cap_text(self):
        """Parse the editor into (capacity_map, role_map).
        Accepts 'page = count', 'page = count : role', or 'page = count role'."""
        cap, roles = {}, {}
        for line in self._cap_text.get("1.0", "end").splitlines():
            line = line.strip()
            if not line or "=" not in line:
                continue
            a, b = line.split("=", 1)
            role = ""
            if ":" in b:
                b, role = b.split(":", 1)
            else:
                parts = b.split()
                if len(parts) == 2:          # 'count role' without a colon
                    b, role = parts[0], parts[1]
            try:
                page, n = int(a.strip()), int(b.strip())
            except ValueError:
                continue
            if n > 0:
                cap[str(page)] = n
                role = role.strip().lower()
                if role:
                    roles[str(page)] = role
        return cap, roles

    def _browse_template(self):
        p = filedialog.askopenfilename(
            title="Select your InDesign template",
            filetypes=[("InDesign template", "*.indd *.indt"), ("All files", "*")]
        )
        if p:
            self.template_path.set(p)
            self._log(f"> 📄 Template set: {p}\n", "dim")

    def _add_notes_files(self, paths):
        """Copy dropped/browsed markdown files into 06_Notes/ (collision-safe)."""
        os.makedirs(NOTES_FOLDER, exist_ok=True)
        added = 0
        for p in paths:
            p = p.strip()
            if p.startswith('{') and p.endswith('}'):
                p = p[1:-1]
            if not os.path.isfile(p) or not p.lower().endswith(NOTE_EXT):
                continue
            dest = os.path.join(NOTES_FOLDER, os.path.basename(p))
            if os.path.exists(dest):
                base, ext = os.path.splitext(os.path.basename(p)); n = 1
                while os.path.exists(dest):
                    dest = os.path.join(NOTES_FOLDER, f"{base}_{n}{ext}"); n += 1
            try:
                shutil.copy2(p, dest); added += 1
            except Exception:
                pass
        return added

    def _add_notes_drop(self, data):
        n = self._add_notes_files(re.findall(r'\{[^}]+\}|\S+', data))
        self._refresh_notes_count()
        self._log(f"> 📝  Added {n} note file(s) to 06_Notes/\n", "ok" if n else "warn")

    def _add_notes_browse(self):
        paths = filedialog.askopenfilenames(
            title="Add markdown notes",
            filetypes=[("Markdown", "*.md *.markdown *.txt"), ("All files", "*")])
        if not paths:
            return
        n = self._add_notes_files(paths)
        self._refresh_notes_count()
        self._log(f"> 📝  Added {n} note file(s) to 06_Notes/\n", "ok" if n else "warn")

    def _clear_notes(self):
        try:
            for f in os.listdir(NOTES_FOLDER):
                if f.lower().endswith(NOTE_EXT):
                    os.unlink(os.path.join(NOTES_FOLDER, f))
        except FileNotFoundError:
            pass
        self._refresh_notes_count()
        self._log("> 🗑️  Cleared 06_Notes/\n", "dim")

    def _refresh_notes_count(self):
        try:
            files = [f for f in os.listdir(NOTES_FOLDER)
                     if f.lower().endswith(NOTE_EXT) and not f.startswith('.')]
        except FileNotFoundError:
            files = []
        n = len(files)
        self._notes_count.config(
            text=(f"{n} markdown note(s) in 06_Notes/  ·  injected by date on Generate" if n
                  else "No notes yet — drag dated .md files above (empty = off)"))

    def _scan_template(self):
        if self._running:
            self._log("> ⚠️  Busy — wait for the current task to finish.\n", "warn")
            return
        self._save()   # persist template path so the scanner JSX can read it
        scanner = os.path.join(SCRIPT_DIR, "Template_Scanner.jsx")
        if not os.path.exists(scanner):
            self._log(f"> ⚠️  Scanner not found:\n  {scanner}\n", "err")
            return
        self._log("\n> 🔎 Scanning template in InDesign…\n", "dim")
        self._running = True
        for b in self._pipeline_btns:
            b.config(state="disabled")

        def worker():
            applescript = (
                'tell application id "com.adobe.InDesign"\n'
                '    activate\n'
                f'    do script POSIX file "{scanner}" language javascript\n'
                'end tell'
            )
            try:
                subprocess.run(["osascript", "-e", applescript],
                               check=True, capture_output=True, text=True)
            except Exception as e:
                self.after(0, self._log, f"⚠️ Scan failed (is InDesign open?): {e}\n", "warn")
            sidecar = os.path.join(PROJECT_ROOT, "04_Blueprint/template_scan.json")
            try:
                with open(sidecar, "r") as f:
                    m = json.load(f)
                self.after(0, self._apply_scanned_map, m)
            except Exception as e:
                self.after(0, self._log, f"⚠️ Could not read scan result: {e}\n", "warn")
            self.after(0, self._unlock)

        threading.Thread(target=worker, daemon=True).start()

    def _apply_scanned_map(self, m):
        # Keep any roles the user already set; default-derive a role for new pages.
        _, existing_roles = self._parse_cap_text()
        self._cap_text.delete("1.0", "end")
        self._cap_text.insert("1.0", self._cap_map_to_text(m, existing_roles))
        self._save()
        self._log(f"> ✅ Scanned {len(m)} template page(s) — roles default-filled, edit as needed.\n", "ok")

    def _run(self, key, extra_args=None):
        if self._running:
            self._log("> ⚠️  Already running — wait for current task to finish.\n", "warn")
            return
        self._save()
        script = SCRIPTS[key]
        if not os.path.exists(script):
            self._log(f"> ⚠️  Script not found:\n  {script}\n", "err")
            return

        self._running = True
        for b in self._pipeline_btns:
            b.config(state="disabled")
        label = os.path.basename(script)
        if extra_args:
            label += "  " + " ".join(extra_args)
        self._log(f"\n> 🚀  {label}\n", "dim")

        def worker():
            proc = subprocess.Popen(
                [sys.executable, "-u", script] + (extra_args or []),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True, bufsize=1
            )
            for line in proc.stdout:
                tag = "ok"   if line.startswith("✅") or "完毕" in line or "缓存" in line \
                    else "warn" if line.startswith("⚠️") \
                    else "err"  if line.startswith("🚨") \
                    else None
                self.after(0, self._log, line, tag)
            proc.wait()
            code = proc.returncode
            msg  = f"\n> {'✅  Done.' if code == 0 else f'⚠️  Exited ({code}).'}\n"
            tag  = "ok" if code == 0 else "warn"
            self.after(0, self._log, msg, tag)
            self.after(0, self._unlock)

        threading.Thread(target=worker, daemon=True).start()

    def _unlock(self):
        self._running = False
        for b in self._pipeline_btns:
            b.config(state="normal")
        self._refresh_counts()

    def _open_drop_inbox(self):
        """Drop Inbox — drag-and-drop / browse images into 00_Raw_Drop."""
        if hasattr(self, "_inbox_win") and self._inbox_win.winfo_exists():
            self._inbox_win.lift()
            return

        win = tk.Toplevel(self)
        self._inbox_win = win
        win.title("Drop Inbox")
        win.configure(bg=BG)
        win.resizable(False, False)

        # ── Header ──────────────────────────────────────────────────────
        hdr = tk.Frame(win, bg=DARK, height=44)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)
        tk.Label(hdr, text="Drop Inbox",
                 font=("Helvetica Neue", 13, "bold"),
                 fg="white", bg=DARK).place(relx=0.5, rely=0.5, anchor="center")

        body = tk.Frame(win, bg=BG, padx=22, pady=16)
        body.pack(fill="both")

        # ── DROPZONE ─────────────────────────────────────────────────────
        dz_outer = tk.Frame(body, bg=ACCENT, padx=2, pady=2)
        dz_outer.pack(fill="x", pady=(0, 14))
        dropzone = tk.Frame(dz_outer, bg="white", height=110, cursor="hand2")
        dropzone.pack(fill="both")
        dropzone.pack_propagate(False)

        if DND_AVAILABLE:
            dz_text = ("📥   Drag images here from Finder\n"
                       "— or click to browse —")
        else:
            dz_text = ("🗂️   Click to browse and add images\n"
                       "(install tkinterdnd2 for Finder drag-and-drop)")

        dz_lbl = tk.Label(dropzone, text=dz_text,
                          font=("Helvetica Neue", 12),
                          fg=DARK, bg="white", cursor="hand2",
                          justify="center")
        dz_lbl.pack(expand=True)

        # ── Status label ────────────────────────────────────────────────
        status_lbl = tk.Label(body, text="", font=("Helvetica Neue", 11),
                               fg=GREEN, bg=BG, anchor="w")
        status_lbl.pack(fill="x", pady=(0, 8))

        def add_files(paths):
            """Copy each path into 00_Raw_Drop. Returns (added, skipped, dup)."""
            added = skipped = dup = 0
            os.makedirs(RAW_DROP_DIR, exist_ok=True)
            for p in paths:
                p = p.strip()
                if not p:
                    continue
                # tkinterdnd2 wraps spacy paths in {curly braces}
                if p.startswith('{') and p.endswith('}'):
                    p = p[1:-1]
                if not os.path.isfile(p):
                    skipped += 1
                    continue
                if not p.lower().endswith(VALID_EXT):
                    skipped += 1
                    continue
                dest_name = os.path.basename(p)
                dest      = os.path.join(RAW_DROP_DIR, dest_name)
                if os.path.exists(dest):
                    base, ext = os.path.splitext(dest_name)
                    n = 1
                    while os.path.exists(dest):
                        dest = os.path.join(RAW_DROP_DIR, f"{base}_{n}{ext}")
                        n += 1
                    dup += 1
                try:
                    shutil.copy2(p, dest)
                    added += 1
                except Exception as e:
                    self._log(f"⚠️  Add failed: {dest_name} — {e}\n", "warn")
                    skipped += 1
            return added, skipped, dup

        def report(added, skipped, dup):
            parts = [f"✅  Added {added} image{'s' if added != 1 else ''}"]
            if dup:     parts.append(f"({dup} renamed for dup)")
            if skipped: parts.append(f"(⚠️ {skipped} skipped)")
            msg = "  ".join(parts) if added else f"⚠️  Nothing added — {skipped} skipped."
            status_lbl.config(text=msg, fg=GREEN if added else "#ff9f0a")
            self._log(f"> 📥  Drop Inbox: {msg}\n", "ok" if added else "warn")

        def handle_drop(data):
            # tkinterdnd2 returns a string with paths; spaces wrapped in {}
            paths = re.findall(r'\{[^}]+\}|\S+', data)
            added, skipped, dup = add_files(paths)
            refresh_list()
            self._refresh_counts()
            report(added, skipped, dup)

        def handle_browse():
            paths = filedialog.askopenfilenames(
                title="Add images to 00_Raw_Drop",
                filetypes=[
                    ("Images", " ".join(f"*{e}" for e in VALID_EXT)),
                    ("All files", "*"),
                ]
            )
            if not paths:
                return
            added, skipped, dup = add_files(paths)
            refresh_list()
            self._refresh_counts()
            report(added, skipped, dup)

        if DND_AVAILABLE:
            dropzone.drop_target_register(DND_FILES)
            dropzone.dnd_bind('<<Drop>>', lambda e: handle_drop(e.data))
            dz_lbl.drop_target_register(DND_FILES)
            dz_lbl.dnd_bind('<<Drop>>', lambda e: handle_drop(e.data))

        for w in (dropzone, dz_lbl):
            w.bind("<Button-1>", lambda _: handle_browse())

        # ── THUMBNAIL LIST ──────────────────────────────────────────────
        list_hdr = tk.Frame(body, bg=BG)
        list_hdr.pack(fill="x", pady=(0, 4))
        tk.Label(list_hdr, text="CURRENT CONTENTS  ·  00_RAW_DROP",
                 font=("Helvetica Neue", 9, "bold"),
                 fg=MUTED, bg=BG).pack(side="left")
        refresh_lbl = tk.Label(list_hdr, text="↺  Refresh",
                                font=("Helvetica Neue", 9),
                                fg=ACCENT, bg=BG, cursor="hand2")
        refresh_lbl.pack(side="right")

        list_border = tk.Frame(body, bg=SEPARATOR, padx=1, pady=1)
        list_border.pack(fill="x")
        list_inner = tk.Frame(list_border, bg="white")
        list_inner.pack(fill="both")

        scroll_y = ttk.Scrollbar(list_inner, orient="vertical")
        scroll_y.pack(side="right", fill="y")

        style = ttk.Style()
        style.configure("Inbox.Treeview",
                        rowheight=72, font=("Helvetica Neue", 11),
                        background="white", fieldbackground="white",
                        foreground=DARK)
        style.map("Inbox.Treeview",
                  background=[("selected", ACCENT)],
                  foreground=[("selected", "white")])

        tree = ttk.Treeview(list_inner, columns=("size",), show="tree headings",
                             selectmode="extended", height=5,
                             style="Inbox.Treeview",
                             yscrollcommand=scroll_y.set)
        tree.heading("#0", text="  File")
        tree.heading("size", text="Size")
        tree.column("#0", stretch=True, minwidth=240)
        tree.column("size", width=80, anchor="e", stretch=False)
        tree.pack(side="left", fill="x", expand=True)
        scroll_y.config(command=tree.yview)

        thumb_refs = {}
        count_lbl  = tk.Label(body, text="", font=("Helvetica Neue", 10),
                               fg=MUTED, bg=BG)
        count_lbl.pack(anchor="w", pady=(5, 0))

        def refresh_list():
            for item in tree.get_children():
                tree.delete(item)
            thumb_refs.clear()
            if not os.path.isdir(RAW_DROP_DIR):
                count_lbl.config(text="⚠️  00_Raw_Drop not found")
                return
            files = sorted([
                f for f in os.listdir(RAW_DROP_DIR)
                if f.lower().endswith(VALID_EXT) and not f.startswith(".")
            ])
            for f in files:
                full  = os.path.join(RAW_DROP_DIR, f)
                bytes_ = os.path.getsize(full)
                if bytes_ >= 1024 * 1024:
                    sz = f"{bytes_ / (1024*1024):.1f} MB"
                else:
                    sz = f"{bytes_ // 1024} KB"
                thumb = get_thumbnail(full, size=64)
                if thumb is not None:
                    thumb_refs[f] = thumb
                    tree.insert("", "end", iid=f, text=f"  {f}",
                                image=thumb, values=(sz,))
                else:
                    tree.insert("", "end", iid=f, text=f"  {f}", values=(sz,))
            n = len(files)
            count_lbl.config(
                text=f"{n} file{'s' if n != 1 else ''} in 00_Raw_Drop"
                if n else "Drop folder is empty — drag or browse to add"
            )

        refresh_lbl.bind("<Button-1>", lambda _: refresh_list())
        refresh_list()

        # ── REMOVE / CLEAR BUTTONS ──────────────────────────────────────
        tk.Frame(body, bg=SEPARATOR, height=1).pack(fill="x", pady=(14, 12))

        action_row = tk.Frame(body, bg=BG)
        action_row.pack(fill="x")

        def remove_selected():
            sel = tree.selection()
            if not sel:
                status_lbl.config(text="⚠️  Select files first.", fg="#ff9f0a")
                return
            removed = 0
            for fname in sel:
                full = os.path.join(RAW_DROP_DIR, fname)
                try:
                    os.unlink(full)
                    removed += 1
                except Exception:
                    pass
            refresh_list()
            self._refresh_counts()
            msg = f"🗑️   Removed {removed} file{'s' if removed != 1 else ''}"
            status_lbl.config(text=msg, fg=DARK)
            self._log(f"> {msg}\n", "dim")

        tk.Button(action_row, text="🗑️   Remove Selected",
                  command=remove_selected,
                  bg=BG, fg=DARK,
                  font=("Helvetica Neue", 11),
                  relief="flat", bd=0, padx=12, pady=6,
                  cursor="hand2",
                  highlightbackground=SEPARATOR, highlightthickness=1
                  ).pack(side="left")

        # Position popup beside the main window
        win.update_idletasks()
        x = self.winfo_x() + self.winfo_width() + 16
        y = self.winfo_y()
        win.geometry(f"+{x}+{y}")

    def _open_manual_route(self):
        """Manual Route popup — singleton; raises if already open."""
        if hasattr(self, "_route_win") and self._route_win.winfo_exists():
            self._route_win.lift()
            return

        win = tk.Toplevel(self)
        self._route_win = win
        win.title("Manual Route")
        win.configure(bg=BG)
        win.resizable(False, False)

        # ── Header ──────────────────────────────────────────────────────
        hdr = tk.Frame(win, bg=DARK, height=44)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)
        tk.Label(hdr, text="Manual Route",
                 font=("Helvetica Neue", 13, "bold"),
                 fg="white", bg=DARK).place(relx=0.5, rely=0.5, anchor="center")

        body = tk.Frame(win, bg=BG, padx=22, pady=16)
        body.pack(fill="both")

        # ── FILE LIST ───────────────────────────────────────────────────
        list_hdr = tk.Frame(body, bg=BG)
        list_hdr.pack(fill="x", pady=(0, 4))
        tk.Label(list_hdr, text="FILES IN 00_RAW_DROP",
                 font=("Helvetica Neue", 9, "bold"),
                 fg=MUTED, bg=BG).pack(side="left")
        refresh_lbl = tk.Label(list_hdr, text="↺  Refresh",
                               font=("Helvetica Neue", 9),
                               fg=ACCENT, bg=BG, cursor="hand2")
        refresh_lbl.pack(side="right")

        # Bordered list container — Treeview with thumbnails
        list_border = tk.Frame(body, bg=SEPARATOR, padx=1, pady=1)
        list_border.pack(fill="x")
        list_inner = tk.Frame(list_border, bg="white")
        list_inner.pack(fill="both")

        scroll_y = ttk.Scrollbar(list_inner, orient="vertical")
        scroll_y.pack(side="right", fill="y")

        style = ttk.Style()
        style.configure("ManualRoute.Treeview",
                        rowheight=72, font=("Helvetica Neue", 11),
                        background="white", fieldbackground="white",
                        foreground=DARK)
        style.map("ManualRoute.Treeview",
                  background=[("selected", ACCENT)],
                  foreground=[("selected", "white")])

        tree = ttk.Treeview(list_inner, columns=(), show="tree",
                             selectmode="extended", height=6,
                             style="ManualRoute.Treeview",
                             yscrollcommand=scroll_y.set)
        tree.column("#0", stretch=True, minwidth=200)
        tree.pack(side="left", fill="x", expand=True)
        scroll_y.config(command=tree.yview)

        count_lbl = tk.Label(body, text="", font=("Helvetica Neue", 10),
                             fg=MUTED, bg=BG, anchor="w")
        count_lbl.pack(fill="x", pady=(5, 0))

        thumb_refs = {}   # keep PhotoImage references alive while popup is open

        def refresh_files():
            for item in tree.get_children():
                tree.delete(item)
            thumb_refs.clear()
            if not os.path.isdir(RAW_DROP_DIR):
                count_lbl.config(text="⚠️  00_Raw_Drop not found")
                return
            found = sorted([
                f for f in os.listdir(RAW_DROP_DIR)
                if f.lower().endswith(VALID_EXT) and not f.startswith(".")
            ])
            for f in found:
                full  = os.path.join(RAW_DROP_DIR, f)
                thumb = get_thumbnail(full, size=64)
                if thumb is not None:
                    thumb_refs[f] = thumb
                    tree.insert("", "end", iid=f, text=f"  {f}", image=thumb)
                else:
                    tree.insert("", "end", iid=f, text=f"  {f}")
            n = len(found)
            count_lbl.config(
                text=(f"{n} file{'s' if n != 1 else ''}   ·   "
                      "Shift-click or ⌘-click to multi-select") if n
                else "Drop folder is empty — use Drop Inbox to add images"
            )

        refresh_lbl.bind("<Button-1>", lambda _: refresh_files())
        refresh_files()

        # ── Sep ─────────────────────────────────────────────────────────
        tk.Frame(body, bg=SEPARATOR, height=1).pack(fill="x", pady=(14, 14))

        # ── CATEGORY ────────────────────────────────────────────────────
        tk.Label(body, text="ROUTE TO",
                 font=("Helvetica Neue", 9, "bold"),
                 fg=MUTED, bg=BG).pack(anchor="w", pady=(0, 6))

        cat_var = tk.StringVar(value="Process")
        cat_frame = tk.Frame(body, bg=BG)
        cat_frame.pack(fill="x")
        row1 = tk.Frame(cat_frame, bg=BG)
        row1.pack(fill="x", pady=(0, 2))
        row2 = tk.Frame(cat_frame, bg=BG)
        row2.pack(fill="x")

        for label, _, _, _ in ROUTE_CATS[:3]:
            tk.Radiobutton(row1, text=label, variable=cat_var, value=label,
                           font=("Helvetica Neue", 12),
                           bg=BG, fg=DARK, selectcolor=BG,
                           activebackground=BG).pack(side="left", padx=(0, 14))
        for label, _, _, _ in ROUTE_CATS[3:]:
            tk.Radiobutton(row2, text=label, variable=cat_var, value=label,
                           font=("Helvetica Neue", 12),
                           bg=BG, fg=DARK, selectcolor=BG,
                           activebackground=BG).pack(side="left", padx=(0, 14))

        # ── Sep ─────────────────────────────────────────────────────────
        tk.Frame(body, bg=SEPARATOR, height=1).pack(fill="x", pady=(14, 14))

        # ── DESTINATION (slot + subfolder) ──────────────────────────────
        tk.Label(body, text="DESTINATION",
                 font=("Helvetica Neue", 9, "bold"),
                 fg=MUTED, bg=BG).pack(anchor="w", pady=(0, 8))

        dest_frame = tk.Frame(body, bg=BG)
        dest_frame.pack(fill="x")

        # Slot row
        slot_row = tk.Frame(dest_frame, bg=BG)
        slot_row.pack(fill="x", pady=(0, 8))
        tk.Label(slot_row, text="Slot",
                 font=("Helvetica Neue", 12), fg=DARK, bg=BG,
                 width=10, anchor="w").pack(side="left")

        cfg_now = load_config()
        slot_options  = [
            f"{k.replace('_', ' ')}   ·   {cfg_now['slots'].get(k, k)}"
            for k in SLOT_KEYS
        ]
        slot_disp_var = tk.StringVar(value=slot_options[0])
        slot_combo = ttk.Combobox(slot_row, textvariable=slot_disp_var,
                                   values=slot_options, state="readonly",
                                   font=("Helvetica Neue", 12), width=30)
        slot_combo.pack(side="left")

        # Subfolder row
        sub_row = tk.Frame(dest_frame, bg=BG)
        sub_row.pack(fill="x")
        tk.Label(sub_row, text="Subfolder",
                 font=("Helvetica Neue", 12), fg=DARK, bg=BG,
                 width=10, anchor="w").pack(side="left")
        sub_var = tk.StringVar()
        sub_entry = tk.Entry(sub_row, textvariable=sub_var,
                              font=("Helvetica Neue", 12),
                              width=30, relief="flat", bd=0,
                              highlightthickness=1,
                              highlightbackground=SEPARATOR,
                              highlightcolor=ACCENT,
                              bg="white", fg=DARK, insertbackground=DARK,
                              disabledbackground="#e5e5e5",
                              disabledforeground=MUTED)
        sub_entry.pack(side="left", ipady=4)

        tk.Label(body,
                 text='Optional — groups images into a named folder inside the slot  '
                      '(e.g. "80s Posters")',
                 font=("Helvetica Neue", 10), fg=MUTED, bg=BG
                 ).pack(anchor="w", pady=(5, 0))

        # Enable / disable slot + subfolder when category changes
        def on_cat_change(*_):
            is_slotted = next(
                (s for lbl, _, _, s in ROUTE_CATS if lbl == cat_var.get()), True
            )
            slot_combo.config(state="readonly" if is_slotted else "disabled")
            sub_entry.config(state="normal"   if is_slotted else "disabled")

        cat_var.trace_add("write", on_cat_change)

        # ── Sep ─────────────────────────────────────────────────────────
        tk.Frame(body, bg=SEPARATOR, height=1).pack(fill="x", pady=(16, 12))

        # ── STATUS + MOVE BUTTON ─────────────────────────────────────────
        bottom = tk.Frame(body, bg=BG)
        bottom.pack(fill="x")

        status_lbl = tk.Label(bottom, text="",
                              font=("Helvetica Neue", 11),
                              fg=GREEN, bg=BG, anchor="w")
        status_lbl.pack(side="left", fill="x", expand=True)

        def do_move():
            sel = tree.selection()   # tuple of iids — which we set to filenames
            if not sel:
                status_lbl.config(text="⚠️  Select files first.", fg="#ff9f0a")
                return

            # Resolve category
            cat_label = cat_var.get()
            folder_name = cat_key = None
            is_slotted = True
            for lbl, fname, ckey, slotted in ROUTE_CATS:
                if lbl == cat_label:
                    folder_name, cat_key, is_slotted = fname, ckey, slotted
                    break

            # Resolve slot key from combobox index
            slot_key = None
            if is_slotted:
                try:
                    idx = slot_options.index(slot_disp_var.get())
                except ValueError:
                    idx = 0
                slot_key = SLOT_KEYS[idx]

            subfolder = sub_var.get().strip() if is_slotted else ""

            moved = skipped = 0
            for fname in sel:
                src = os.path.join(RAW_DROP_DIR, fname)
                if not os.path.isfile(src):
                    skipped += 1
                    continue

                try:
                    ts = time.strftime("%Y%m%d_%H%M%S",
                                       time.localtime(os.path.getctime(src)))
                except Exception:
                    ts = "000000_000000"

                clean    = fname.replace(" ", "_")
                new_name = f"{cat_key}_{ts}_{clean}"

                if is_slotted:
                    dest_dir = os.path.join(MATERIALS_DIR, folder_name, slot_key)
                    if subfolder:
                        dest_dir = os.path.join(dest_dir, subfolder)
                else:
                    dest_dir = os.path.join(MATERIALS_DIR, folder_name)

                os.makedirs(dest_dir, exist_ok=True)
                dest = os.path.join(dest_dir, new_name)

                try:
                    shutil.move(src, dest)
                    short = os.path.relpath(dest, PROJECT_ROOT)
                    self._log(f"🗂️  {fname}  →  {short}\n")
                    moved += 1
                except Exception as e:
                    self._log(f"⚠️  Failed: {fname} — {e}\n", "warn")
                    skipped += 1

            refresh_files()
            self._refresh_counts()

            if moved:
                msg = f"✅  {moved} file{'s' if moved != 1 else ''} moved"
                if skipped:
                    msg += f"   (⚠️  {skipped} skipped)"
                status_lbl.config(text=msg, fg=GREEN)
            else:
                status_lbl.config(text=f"⚠️  Nothing moved — {skipped} failed.",
                                  fg="#ff9f0a")

        tk.Button(bottom, text="🗂️   Move Selected",
                  command=do_move,
                  bg=DARK, fg=DARK,
                  font=("Helvetica Neue", 12, "bold"),
                  relief="flat", bd=0,
                  padx=14, pady=8,
                  cursor="hand2",
                  activebackground=DARK,
                  activeforeground=DARK,
                  highlightbackground=DARK,
                  highlightthickness=2).pack(side="right")

        # Position popup to the right of the main window
        win.update_idletasks()
        x = self.winfo_x() + self.winfo_width() + 16
        y = self.winfo_y()
        win.geometry(f"+{x}+{y}")

    def _log(self, text, tag=None):
        self.console.config(state="normal")
        if tag:
            self.console.insert("end", text, tag)
        else:
            self.console.insert("end", text)
        self.console.see("end")
        self.console.config(state="disabled")

    def _clear_console(self):
        self.console.config(state="normal")
        self.console.delete("1.0", "end")
        self.console.config(state="disabled")
        self._log("> Console cleared.\n", "dim")


# ── Entry ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    app = ControlPanel()
    app.mainloop()
