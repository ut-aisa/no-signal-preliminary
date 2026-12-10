import json
import os
import re
import subprocess
import sys
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox

try:
    import arabic_reshaper
    try:
        from bidi import get_display
    except ImportError:
        from bidi.algorithm import get_display
except ImportError:
    arabic_reshaper = get_display = None

HERE = os.path.dirname(os.path.abspath(__file__))
GAME = os.path.join(HERE, "word_game.pyw")
LEVELS = ("1", "2", "3")
BAG_RECIPE = {"1": 7, "2": 5, "3": 1}   # default words per level in one bag (config key "bag")
DEFAULTS = {"timer_seconds": 60, "case_sensitive": False, "font": "Consolas", "font_size": 30,
            "persian_font": "Tahoma", "rtl": "reshape", "junk_code": True, "cryptic": True,
            "cryptic_style": "glitch", "cryptic_glyphs": "", "penalty": 5, "max_skips": 3,
            "logo": "logo.png", "logo_height": 44, "leaderboard_file": "leaderboard.json"}
KNOWN = list(DEFAULTS) + ["words"]

BG, TITLE_BG, PANEL, ENTRY = "#1e1e1e", "#323233", "#252526", "#3c3c3c"
FG, MUTED, ACCENT, SEL = "#d4d4d4", "#9d9d9d", "#007acc", "#094771"
POINT_COLORS = {"1": "#89d185", "2": "#e5c07b", "3": "#c586c0"}
UI = ("Segoe UI", 11)


def has_rtl(text):
    return any("\u0590" <= c <= "\u08FF" or "\uFB1D" <= c <= "\uFDFF" or "\uFE70" <= c <= "\uFEFF"
               for c in text)


# Arabic yeh / alef maksura / kaf -> Persian ی / ک. The Arabic yeh is drawn with two dots
# under it even at the end of a word, so Persian text typed or saved with it looks wrong.
_PERSIAN_LETTERS = str.maketrans({"\u064A": "\u06CC", "\u0649": "\u06CC", "\u0643": "\u06A9"})


# Persian yeh: the reshaper emits Arabic Presentation Forms-A (U+FBFC-FBFF), which fonts such
# as Tahoma lack, so Tk falls back to a font that draws a final yeh with two Arabic dots.
# Map them to Forms-B glyphs that every font has: dotless final/isolated, dotted initial/medial.
_YEH_FIX = str.maketrans({"\uFBFC": "\uFEEF", "\uFBFD": "\uFEF0",
                          "\uFBFE": "\uFEF3", "\uFBFF": "\uFEF4"})


_SEPARATORS = re.compile(r"[\r\n\t,;\u060c\u061b]+")
_BULLET = re.compile(r"^\s*(?:[-\u2022\u00b7*\u2013\u2014]+|\(?\d+[.)\-:]|\([a-zA-Z]\))\s*")
_QUOTES = "\"'\u201c\u201d\u2018\u2019\u00ab\u00bb"


def parse_words(raw):
    """Split pasted text into words: new lines / commas / semicolons / tabs separate them
    (spaces do not, so phrases like 'دندان پزشک' stay whole). Bullets, numbering and quotes
    are removed and Arabic ي / ك become Persian ی / ک."""
    words = []
    for part in _SEPARATORS.split(raw):
        w = _BULLET.sub("", part).strip().strip(_QUOTES).strip()
        w = " ".join(w.split()).translate(_PERSIAN_LETTERS)
        if w:
            words.append(w)
    return words


class Btn(tk.Label):
    def __init__(self, parent, text, command, bg=ENTRY):
        super().__init__(parent, text=text, bg=bg, fg="#ffffff", padx=14, pady=5,
                         cursor="hand2", font=UI)
        self.base = bg
        self.bind("<Button-1>", lambda e: command())
        self.bind("<Enter>", lambda e: self.config(bg="#505050" if bg == ENTRY else "#1a8ad4"))
        self.bind("<Leave>", lambda e: self.config(bg=self.base))


class Editor(tk.Tk):
    def __init__(self, path=None):
        super().__init__()
        self.geometry("1200x780")
        self.minsize(900, 600)
        self.configure(bg=BG)
        fams = set(tkfont.families())
        self.list_font = ("Tahoma" if "Tahoma" in fams else "Segoe UI", 14)
        self.path, self.extra, self.dirty, self.loading = None, {}, False, False
        self.words = {lv: [] for lv in LEVELS}
        self.edit_idx = {lv: None for lv in LEVELS}
        self.undo_stack = []
        self.lists, self.entries, self.previews, self.titles, self.add_btns = {}, {}, {}, {}, {}

        self.timer, self.size = tk.StringVar(), tk.StringVar()
        self.font, self.pfont = tk.StringVar(), tk.StringVar()
        self.case, self.junk, self.cryptic = tk.BooleanVar(), tk.BooleanVar(), tk.BooleanVar()
        self.rtl = tk.StringVar()
        self.penalty, self.lbfile, self.glyphs = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self.cstyle, self.skips = tk.StringVar(), tk.StringVar()
        self.logo, self.logoh = tk.StringVar(), tk.StringVar()
        for v in (self.timer, self.size, self.font, self.pfont, self.case, self.junk, self.cryptic,
                  self.rtl, self.penalty, self.lbfile, self.glyphs, self.cstyle, self.skips,
                  self.logo, self.logoh):
            v.trace_add("write", lambda *a: self.mark_dirty())
        self.rtl.trace_add("write", lambda *a: self.refresh_all())

        self.build_ui()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.bind("<Control-s>", lambda e: self.save())
        self.bind("<Control-z>", lambda e: self.undo() if not isinstance(e.widget, tk.Entry) else None)
        if path:
            self.load_file(path)
        elif os.path.exists(os.path.join(HERE, "config.json")):
            self.load_file(os.path.join(HERE, "config.json"))
        else:
            self.apply_config(dict(DEFAULTS, words={}), None)

    # ---------- UI ----------
    def build_ui(self):
        top = tk.Frame(self, bg=TITLE_BG)
        top.pack(fill="x")
        self.file_lbl = tk.Label(top, bg=TITLE_BG, fg="#ffffff", padx=16, pady=10,
                                 font=("Segoe UI", 14, "bold"))
        self.file_lbl.pack(side="left")
        for text, cmd, bg in (("\u25B6  Test in game", self.test, ACCENT), ("Save As\u2026", self.save_as, ENTRY),
                              ("Save", self.save, ENTRY), ("Open\u2026", self.open_file, ENTRY),
                              ("New", self.new_file, ENTRY), ("\u21B6 Undo", self.undo, ENTRY)):
            Btn(top, text, cmd, bg).pack(side="right", padx=4, pady=8)

        status = tk.Frame(self, bg=ACCENT)
        status.pack(side="bottom", fill="x")
        self.status = tk.Label(status, bg=ACCENT, fg="#ffffff", anchor="w", padx=12, pady=3,
                               font=("Segoe UI", 10))
        self.status.pack(fill="x")

        box = tk.Frame(self, bg=PANEL)
        box.pack(fill="x", padx=14, pady=(14, 6))

        def label(text, r, c):
            tk.Label(box, text=text, bg=PANEL, fg=MUTED, font=UI).grid(row=r, column=c, sticky="e",
                                                                       padx=(16, 6), pady=8)

        def spin(var, lo, hi, r, c):
            s = tk.Spinbox(box, from_=lo, to=hi, textvariable=var, width=8, font=UI, bg=ENTRY, fg=FG,
                           insertbackground=FG, buttonbackground=ENTRY, relief="flat",
                           highlightthickness=0)
            s.grid(row=r, column=c, sticky="w", pady=8)

        def entry(var, r, c):
            e = tk.Entry(box, textvariable=var, width=16, font=UI, bg=ENTRY, fg=FG,
                         insertbackground=FG, relief="flat")
            e.grid(row=r, column=c, sticky="w", pady=8, ipady=3)

        label("Timer (seconds)", 0, 0); spin(self.timer, 1, 3600, 0, 1)
        label("Code font size", 0, 2); spin(self.size, 8, 200, 0, 3)
        label("Code font", 0, 4); entry(self.font, 0, 5)
        label("Persian font", 0, 6); entry(self.pfont, 0, 7)

        def check(text, var, c, row=1):
            tk.Checkbutton(box, text=text, variable=var, bg=PANEL, fg=FG, selectcolor=ENTRY,
                           activebackground=PANEL, activeforeground=FG, font=UI,
                           highlightthickness=0).grid(row=row, column=c, columnspan=2, sticky="w",
                                                      padx=(12, 0), pady=(0, 8))
        check("Case sensitive", self.case, 0)
        check("Filler code between words", self.junk, 2)
        check("Cryptic upcoming words", self.cryptic, 0, row=2)
        label("Penalty (points)", 2, 2); spin(self.penalty, 0, 1000, 2, 3)
        label("Leaderboard file", 2, 4); entry(self.lbfile, 2, 5)
        Btn(box, "Clear leaderboard\u2026", self.clear_leaderboard).grid(
            row=2, column=6, columnspan=2, sticky="w", padx=(16, 0), pady=(0, 8))
        label("Cryptic style", 3, 0)
        sf = tk.Frame(box, bg=PANEL)
        sf.grid(row=3, column=1, columnspan=5, sticky="w", pady=(0, 8))
        for text, val in (("glitch text (letters + accents)", "glitch"), ("symbols", "symbols")):
            tk.Radiobutton(sf, text=text, variable=self.cstyle, value=val, bg=PANEL, fg=FG,
                           selectcolor=ENTRY, activebackground=PANEL, activeforeground=FG,
                           font=UI, highlightthickness=0).pack(side="left", padx=(0, 14))
        label("Skips allowed", 3, 6); spin(self.skips, 0, 1000, 3, 7)
        label("Logo file (PNG)", 5, 0)
        entry(self.logo, 5, 1)
        label("Logo height (px)", 5, 2); spin(self.logoh, 16, 200, 5, 3)
        tk.Label(box, text="(shown in the game's top bar; put the file next to the game)",
                 bg=PANEL, fg=MUTED, font=UI).grid(row=5, column=4, columnspan=4, sticky="w",
                                                   padx=(16, 0), pady=(0, 8))
        label("Cryptic characters", 4, 0)
        tk.Entry(box, textvariable=self.glyphs, width=60, font=UI, bg=ENTRY, fg=FG,
                 insertbackground=FG, relief="flat").grid(row=4, column=1, columnspan=5,
                                                          sticky="w", pady=(0, 8), ipady=3)
        tk.Label(box, text="(leave empty for the default set)", bg=PANEL, fg=MUTED, font=UI).grid(
            row=4, column=6, columnspan=2, sticky="w", padx=(16, 0), pady=(0, 8))
        tk.Label(box, text="Persian display", bg=PANEL, fg=MUTED, font=UI).grid(
            row=1, column=4, sticky="e", padx=(16, 6), pady=(0, 8))
        rf = tk.Frame(box, bg=PANEL)
        rf.grid(row=1, column=5, columnspan=3, sticky="w", pady=(0, 8))
        for text, val in (("reshape (recommended)", "reshape"), ("native", "native")):
            tk.Radiobutton(rf, text=text, variable=self.rtl, value=val, bg=PANEL, fg=FG,
                           selectcolor=ENTRY, activebackground=PANEL, activeforeground=FG,
                           font=UI, highlightthickness=0).pack(side="left", padx=(0, 14))

        cols = tk.Frame(self, bg=BG)
        cols.pack(fill="both", expand=True, padx=14, pady=(6, 14))
        for i, lv in enumerate(LEVELS):
            cols.columnconfigure(i, weight=1, uniform="c")
            self.make_column(cols, lv, i)
        cols.rowconfigure(0, weight=1)

    def make_column(self, parent, lv, col):
        f = tk.Frame(parent, bg=PANEL)
        f.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 8, 0))
        self.titles[lv] = tk.Label(f, bg=PANEL, fg=POINT_COLORS[lv], anchor="w", padx=12, pady=8,
                                   font=("Segoe UI", 13, "bold"))
        self.titles[lv].pack(fill="x")
        body = tk.Frame(f, bg=PANEL)
        body.pack(fill="both", expand=True, padx=12)
        sb = tk.Scrollbar(body)
        sb.pack(side="right", fill="y")
        lb = tk.Listbox(body, bg=BG, fg=FG, selectbackground=SEL, selectforeground="#ffffff",
                        font=self.list_font, bd=0, highlightthickness=0, activestyle="none",
                        selectmode="extended", exportselection=False, yscrollcommand=sb.set)
        lb.pack(side="left", fill="both", expand=True)
        sb.config(command=lb.yview)
        lb.bind("<Double-Button-1>", lambda e, l=lv: self.start_edit(l))
        lb.bind("<Delete>", lambda e, l=lv: self.remove(l))
        for seq in ("<<Paste>>", "<Control-v>", "<Control-V>", "<Command-v>"):
            lb.bind(seq, lambda e, l=lv: (self.paste_words(l), "break")[1])
        self.lists[lv] = lb

        e = tk.Entry(f, font=self.list_font, bg=ENTRY, fg=FG, insertbackground=FG, relief="flat")
        e.pack(fill="x", padx=12, pady=(10, 2), ipady=4)
        e.bind("<Return>", lambda ev, l=lv: self.add_words(l))
        e.bind("<Escape>", lambda ev, l=lv: self.cancel_edit(l))
        e.bind("<KeyRelease>", lambda ev, l=lv: self.update_preview(l))
        e.bind("<<Paste>>", lambda ev, l=lv: self.entry_paste(l))
        self.entries[lv] = e
        self.previews[lv] = tk.Label(f, bg=PANEL, fg=MUTED, anchor="w", padx=12,
                                     font=self.list_font, height=1)
        self.previews[lv].pack(fill="x")
        row = tk.Frame(f, bg=PANEL)
        row.pack(fill="x", padx=12, pady=(4, 12))
        self.add_btns[lv] = Btn(row, "Add", lambda l=lv: self.add_words(l), ACCENT)
        self.add_btns[lv].pack(side="left")
        Btn(row, "Paste", lambda l=lv: self.paste_words(l)).pack(side="left", padx=(8, 0))
        Btn(row, "Remove selected", lambda l=lv: self.remove(l)).pack(side="left", padx=8)

    # ---------- display helpers ----------
    def disp(self, text):
        if self.rtl.get() == "reshape" and arabic_reshaper and has_rtl(text):
            return get_display(arabic_reshaper.reshape(text).translate(_YEH_FIX)).replace("\u200c", "")
        return text

    def refresh_all(self):
        for lv in LEVELS:
            self.refresh_list(lv)
            self.update_preview(lv)

    def refresh_list(self, lv):
        lb = self.lists[lv]
        lb.delete(0, "end")
        for w in self.words[lv]:
            lb.insert("end", self.disp(w))
        n = len(self.words[lv])
        need = self.recipe()[lv]
        self.titles[lv].config(text=f"{lv}-point words   ({n})" + ("" if n >= need else f"   needs \u2265 {need}"))

    def update_preview(self, lv):
        text = self.entries[lv].get()
        self.previews[lv].config(text=self.disp(text) if has_rtl(text) else "")

    def set_status(self, msg):
        self.status.config(text=msg)

    def mark_dirty(self):
        if not self.loading:
            self.dirty = True
            self.refresh_title()

    def refresh_title(self):
        name = os.path.basename(self.path) if self.path else "untitled"
        mark = " \u25CF" if self.dirty else ""
        self.file_lbl.config(text=f"Config Editor  \u2014  {name}{mark}")
        self.title(f"{name}{'*' if self.dirty else ''} - Word Game Config Editor")

    def recipe(self):
        """Words per level that one pass through the bag needs (inner bags included):
        from the file's "bag" setting if valid, else the default."""
        def totals(spec, depth=0):
            if not isinstance(spec, dict) or depth > 6:
                raise ValueError
            t = {lv: max(0, int(spec.get(lv, 0))) for lv in LEVELS}
            for sub in spec.get("bags") or []:
                inner, count = totals(sub, depth + 1), max(0, int(sub.get("count", 1)))
                for lv in LEVELS:
                    t[lv] += count * inner[lv]
            return t
        try:
            t = totals(self.extra["bag"])
            return t if any(t.values()) else dict(BAG_RECIPE)
        except (KeyError, TypeError, ValueError):
            return dict(BAG_RECIPE)

    # ---------- word list actions ----------
    def snapshot(self):
        self.undo_stack.append({lv: list(self.words[lv]) for lv in LEVELS})
        del self.undo_stack[:-30]

    def undo(self):
        if not self.undo_stack:
            self.set_status("Nothing to undo.")
            return
        self.words = self.undo_stack.pop()
        for lv in LEVELS:
            self.cancel_edit(lv)
        self.refresh_all()
        self.mark_dirty()
        self.set_status("Undone.")

    def add_words(self, lv):
        """Add / update from the text box (Enter or the Add button)."""
        self.add_from_text(lv, self.entries[lv].get(), editing=True)

    def add_from_text(self, lv, raw, editing=False):
        parts = parse_words(raw)
        if not parts:
            return 0
        self.snapshot()
        lst, idx, dups, added = self.words[lv], self.edit_idx[lv] if editing else None, [], 0
        if idx is not None:
            first = parts.pop(0)
            if first in lst and lst.index(first) != idx:
                dups.append(first)
            else:
                lst[idx] = first
            self.edit_idx[lv] = None
            self.add_btns[lv].config(text="Add")
        for p in parts:
            if p in lst:
                dups.append(p)
            else:
                lst.append(p)
                added += 1
        if editing:
            self.entries[lv].delete(0, "end")
        self.refresh_list(lv)
        self.update_preview(lv)
        self.lists[lv].see("end")
        self.mark_dirty()
        msg = f"Added {added} word(s) to the {lv}-point list." if added else "List updated."
        if dups:
            msg += f"  Skipped {len(dups)} duplicate(s): {', '.join(dups[:5])}" + (" \u2026" if len(dups) > 5 else "")
        self.set_status(msg)
        return added

    def paste_words(self, lv):
        """Paste button / Ctrl+V on a list: add everything on the clipboard to that list."""
        try:
            clip = self.clipboard_get()
        except tk.TclError:
            clip = ""
        if not parse_words(clip):
            self.set_status("The clipboard has no words to paste.")
            return
        self.add_from_text(lv, clip)

    def entry_paste(self, lv):
        """Ctrl+V in the text box: several words at once are added straight away,
        a single word is pasted into the box as usual."""
        try:
            clip = self.clipboard_get()
        except tk.TclError:
            return None
        if len(parse_words(clip)) > 1:
            self.add_from_text(lv, clip)
            return "break"
        return None

    def remove(self, lv):
        sel = list(self.lists[lv].curselection())
        if sel:
            self.snapshot()
        for i in reversed(sel):
            del self.words[lv][i]
        if sel:
            self.cancel_edit(lv)
            self.refresh_list(lv)
            self.mark_dirty()
            self.set_status(f"Removed {len(sel)} word(s).")

    def start_edit(self, lv):
        sel = self.lists[lv].curselection()
        if not sel:
            return
        self.edit_idx[lv] = sel[0]
        e = self.entries[lv]
        e.delete(0, "end")
        e.insert(0, self.words[lv][sel[0]])
        e.focus_set()
        self.update_preview(lv)
        self.add_btns[lv].config(text="Update")
        self.set_status("Editing: change the word and press Enter (Esc cancels).")

    def cancel_edit(self, lv):
        if self.edit_idx[lv] is not None:
            self.edit_idx[lv] = None
            self.entries[lv].delete(0, "end")
            self.update_preview(lv)
            self.add_btns[lv].config(text="Add")

    # ---------- files ----------
    def apply_config(self, cfg, path):
        self.loading = True
        self.path = path
        self.extra = {k: v for k, v in cfg.items() if k not in KNOWN}
        g = lambda k: cfg.get(k, DEFAULTS[k])
        self.timer.set(str(g("timer_seconds")))
        self.size.set(str(g("font_size")))
        self.font.set(g("font"))
        self.pfont.set(g("persian_font"))
        self.case.set(bool(g("case_sensitive")))
        self.junk.set(bool(g("junk_code")))
        self.cryptic.set(bool(g("cryptic")))
        self.penalty.set(str(g("penalty")))
        self.skips.set(str(g("max_skips")))
        self.logo.set(g("logo"))
        self.logoh.set(str(g("logo_height")))
        self.lbfile.set(g("leaderboard_file"))
        self.glyphs.set(g("cryptic_glyphs"))
        self.cstyle.set("symbols" if g("cryptic_style") == "symbols" else "glitch")
        self.rtl.set(g("rtl") if g("rtl") in ("reshape", "native") else "reshape")
        words = cfg.get("words", {})
        fixed = 0
        for lv in LEVELS:
            raw = [str(w).strip() for w in words.get(lv, []) if str(w).strip()]
            fixed += sum(w != w.translate(_PERSIAN_LETTERS) for w in raw)
            self.words[lv] = list(dict.fromkeys(w.translate(_PERSIAN_LETTERS) for w in raw))
            self.edit_idx[lv] = None
            self.entries[lv].delete(0, "end")
            self.add_btns[lv].config(text="Add")
        self.loading = False
        self.dirty = bool(fixed)             # converted words still need to be saved
        self.fixed = fixed
        self.refresh_all()
        self.refresh_title()

    def load_file(self, path):
        try:
            with open(path, encoding="utf-8") as f:
                cfg = json.load(f)
            if not isinstance(cfg, dict):
                raise ValueError("the file must contain a JSON object")
        except (OSError, ValueError) as e:
            messagebox.showerror("Config Editor", f"Could not open {os.path.basename(path)}:\n{e}")
            return False
        self.apply_config(cfg, path)
        self.set_status(f"Opened {path}" + (
            f"  \u2014  {self.fixed} word(s) used the Arabic \u064A / \u0643 and were converted to the "
            f"Persian \u06CC / \u06A9. Press Save to keep that." if self.fixed else ""))
        return True

    def confirm_discard(self):
        if not self.dirty:
            return True
        ans = messagebox.askyesnocancel("Config Editor", "Save changes to this config first?")
        if ans is None:
            return False
        return self.save() if ans else True

    def new_file(self):
        if self.confirm_discard():
            self.apply_config(dict(DEFAULTS, words={}), None)
            self.set_status("New config. Add words, then Save As.")

    def open_file(self):
        if not self.confirm_discard():
            return
        p = filedialog.askopenfilename(initialdir=HERE, filetypes=[("JSON config", "*.json")])
        if p:
            self.load_file(p)

    def collect(self):
        try:
            timer = int(self.timer.get())
            if timer < 1:
                raise ValueError
        except ValueError:
            messagebox.showerror("Config Editor", "Timer must be a whole number of seconds (1 or more).")
            return None
        try:
            size = int(self.size.get())
            if not 8 <= size <= 200:
                raise ValueError
        except ValueError:
            messagebox.showerror("Config Editor", "Font size must be a whole number between 8 and 200.")
            return None
        try:
            penalty = int(self.penalty.get())
            if penalty < 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Config Editor", "Penalty must be a whole number of points (0 or more).")
            return None
        try:
            skips = int(self.skips.get())
            if skips < 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Config Editor", "Skips allowed must be a whole number (0 or more).")
            return None
        try:
            logoh = int(self.logoh.get())
            if not 16 <= logoh <= 200:
                raise ValueError
        except ValueError:
            messagebox.showerror("Config Editor", "Logo height must be a whole number between 16 and 200.")
            return None
        empty = [lv for lv in LEVELS if not self.words[lv]]
        if empty:
            messagebox.showerror("Config Editor", f"The {', '.join(empty)}-point list is empty. "
                                                  "Every list needs at least one word.")
            return None
        rec = self.recipe()
        short = [f"{lv}-point ({len(self.words[lv])} of {rec[lv]})" for lv in LEVELS
                 if len(self.words[lv]) < rec[lv]]
        if short and not messagebox.askyesno(
                "Config Editor", "These lists have fewer words than one full round uses:\n"
                + "\n".join(short) + "\n\nSave anyway?"):
            return None
        cfg = {"timer_seconds": timer, "case_sensitive": self.case.get(),
               "font": self.font.get().strip() or DEFAULTS["font"], "font_size": size,
               "persian_font": self.pfont.get().strip() or DEFAULTS["persian_font"],
               "rtl": self.rtl.get(), "junk_code": self.junk.get(), "cryptic": self.cryptic.get(),
               "penalty": penalty, "max_skips": skips,
               "logo": self.logo.get().strip(), "logo_height": logoh, "cryptic_style": self.cstyle.get(),
               "leaderboard_file": self.lbfile.get().strip() or DEFAULTS["leaderboard_file"],
               "words": {lv: list(self.words[lv]) for lv in LEVELS}}
        if self.glyphs.get().strip():       # only written when you changed the symbols
            cfg["cryptic_glyphs"] = self.glyphs.get().strip()
        cfg.update(self.extra)  # keep any keys this editor doesn't know about
        return cfg

    def save(self):
        if not self.path:
            return self.save_as()
        return self.write(self.path)

    def save_as(self):
        p = filedialog.asksaveasfilename(initialdir=HERE, defaultextension=".json",
                                         initialfile=os.path.basename(self.path or "config_new.json"),
                                         filetypes=[("JSON config", "*.json")])
        return self.write(p) if p else False

    def write(self, path):
        cfg = self.collect()
        if cfg is None:
            return False
        try:
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(cfg, f, indent=2, ensure_ascii=False)
            os.replace(tmp, path)
        except OSError as e:
            messagebox.showerror("Config Editor", f"Could not save:\n{e}")
            return False
        self.path, self.dirty = path, False
        self.refresh_title()
        self.set_status(f"Saved {path}")
        return True

    def clear_leaderboard(self):
        path = os.path.join(HERE, self.lbfile.get().strip() or DEFAULTS["leaderboard_file"])
        try:
            with open(path, encoding="utf-8") as f:
                n = len(json.load(f))
        except (OSError, ValueError, TypeError):
            n = 0
        if not n:
            messagebox.showinfo("Config Editor", f"There are no saved runs in {os.path.basename(path)}.")
            return
        if not messagebox.askyesno("Config Editor", f"Delete all {n} saved run(s) from "
                                   f"{os.path.basename(path)}?\nThis cannot be undone."):
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write("[]")
        except OSError as ex:
            messagebox.showerror("Config Editor", f"Could not clear the leaderboard:\n{ex}")
            return
        self.set_status(f"Leaderboard cleared ({n} run(s) removed).")

    def test(self):
        if not os.path.exists(GAME):
            messagebox.showerror("Config Editor", f"word_game.pyw not found next to the editor:\n{GAME}")
            return
        if self.save():
            subprocess.Popen([sys.executable, GAME, self.path], cwd=HERE)
            self.set_status("Game started with this config.")

    def on_close(self):
        if self.confirm_discard():
            self.destroy()


if __name__ == "__main__":
    start = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else None
    Editor(start).mainloop()
