import json
import os
import random
import re
import sys
import time
import unicodedata
import tkinter as tk
import tkinter.font as tkfont

try:
    import arabic_reshaper
    try:
        from bidi import get_display
    except ImportError:
        from bidi.algorithm import get_display
except ImportError:
    arabic_reshaper = get_display = None
SHAPE = True  # set from config["rtl"]

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(HERE, sys.argv[1] if len(sys.argv) > 1 else "config.json")
BAG_RECIPE = {"1": 7, "2": 5, "3": 1}  # default words per level in each bag
PAD = 40 # blank lines kept below the code so it can scroll
LOOK = 5 # prints (with filler code) kept ready below the current one
CRYPTIC = "ᔑᓵᒷᓭᑑᒲᔕᘏᘔᖋᖌᖍᓓᓗᒣᒥᐭᐫᒍᒎᐱᐳᐲᐯᒪᒫᓇᓈᔭᔮ"
CRYPTIC_COLOR = "#a78bfa"
CRYPTIC_SCALE = 0.7 # hidden words are drawn at 70% of the code font size
GLITCH_LETTERS = "abcdefghijklmnopqrstuvwxyz"
_MARKS = ("\u0300\u0301\u0302\u0303\u0306\u0307\u0308\u030a\u030b\u030c\u030f\u0311\u0312"
          "\u0313\u0314\u033d\u033e\u033f\u0342\u0346\u0350\u0351\u0352\u0357"
          "\u0316\u0317\u0318\u0319\u031c\u031d\u031e\u031f\u0320\u0323\u0324\u0325\u0326"
          "\u0329\u032a\u032b\u032c\u032d\u032e\u032f\u0330\u0331\u0332\u0333"
          "\u0334\u0335\u0336\u0337\u0338")
GLITCH_COLORS = {"cg1": "#22d3ee", "cg2": "#f472b6", "cg3": "#ffffff"}
GLITCH_NOISE = "\u2593\u2592\u2591\u2588"
GLITCH_DELAYS = (35, 45, 60, 60, 80, 100, 130, 180, 260, 420)
WORD_FG, WORD_BG = "#ffffff", "#0e5a96"
MAX_LEN = 40
BG, TITLE_BG, TAB_BG, STATUS_BG = "#1e1e1e", "#323233", "#252526", "#007acc"
FG, LINE_NUM, LINE_NUM_ON, CUR_LINE = "#d4d4d4", "#858585", "#c6c6c6", "#282828"
COMMENT, CURWORD, FUNC, PAREN = "#6a9955", "#4ec9b0", "#dcdcaa", "#ffd700"
STRING, KEYWORD, OK, BAD = "#ce9178", "#c586c0", "#89d185", "#f48771"
VAR, NUM, KW_BLUE = "#9cdcfe", "#b5cea8", "#569cd6"
JUNK = [
    ["import os", "import sys"],
    ["from pathlib import Path"],
    ["def load_config(path):", "    with open(path) as f:", "        return json.load(f)"],
    ["for i in range(10):", "    total += i * 2"],
    ["if not data:", '    raise ValueError("empty input")'],
    ["class Player:", "    def __init__(self, name):", "        self.name = name"],
    ["squares = [n ** 2 for n in range(5)]"],
    ["try:", "    result = compute(x)", "except Exception as e:", "    logger.error(e)"],
    ["while queue:", "    node = queue.pop(0)", "    visited.add(node)"],
    ["ranked = sorted(items, key=lambda v: v[1])"],
    ["# TODO: refactor this later"],
    ["lives = max(0, lives - 1)"],
    ['config = {"id": 7, "tags": ["a", "b"]}'],
    ['assert len(items) > 0, "no items"'],
    ["@staticmethod", "def helper(a, b):", "    return a + b"],
    ["offset = (width // 2) - len(label)"],
    ["with lock:", "    cache[key] = value"],
    ["if x > 0 and y < 10:", "    x, y = y, x"],
    ["names = [u.name for u in users if u.active]"],
    ["def fib(n):", "    return n if n < 2 else fib(n - 1) + fib(n - 2)"],
]
_PURPLE = {"import", "from", "return", "if", "else", "elif", "for", "while", "try", "except",
           "raise", "with", "as", "assert", "in", "not", "and", "or", "is", "pass"}
_BLUE = {"def", "class", "lambda", "None", "True", "False"}
_TOKEN = re.compile(r'(#.*$)|("(?:[^"\\]|\\.)*")|(\b\d+(?:\.\d+)?\b)|([A-Za-z_]\w*)|(\s+|.)')
def code_segments(line):
    segs, prev = [], ""
    for m in _TOKEN.finditer(line):
        txt = m.group(0)
        if m.group(1):
            tag = "comment"
        elif m.group(2):
            tag = "str"
        elif m.group(3):
            tag = "num"
        elif m.group(4):
            if txt in _PURPLE:
                tag = "kw"
            elif txt in _BLUE:
                tag = "kwb"
            elif prev == "class":
                tag = "module"
            elif prev == "def" or line[m.end():].lstrip().startswith("("):
                tag = "func"
            else:
                tag = "var"
            prev = txt
        else:
            tag = "plain"
        segs.append((txt, tag))
    return segs

_ARABIC_TO_PERSIAN = str.maketrans({
    "\u064A": "\u06CC", "\u0649": "\u06CC",
    "\u0643": "\u06A9",
    "\u06C0": "\u0647",
    "\u0623": "\u0627", "\u0625": "\u0627",
})
_DIGITS = str.maketrans("\u06F0\u06F1\u06F2\u06F3\u06F4\u06F5\u06F6\u06F7\u06F8\u06F9"
                        "\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669",
                        "0123456789" * 2)


def normalize(text, case_sensitive=False):
    text = unicodedata.normalize("NFKC", text).translate(_ARABIC_TO_PERSIAN).translate(_DIGITS)
    text = "".join(
        c for c in text
        if unicodedata.category(c) != "Mn" and c not in "\u0640\u200c\u200d\u200e\u200f"
    )
    text = " ".join(text.split())
    return text if case_sensitive else text.lower()


def has_rtl(text):
    return any("\u0590" <= c <= "\u08FF" or "\uFB1D" <= c <= "\uFDFF" or "\uFE70" <= c <= "\uFEFF"
               for c in text)


def is_rtl_text(text):
    for c in text:
        if c.isalpha():
            return has_rtl(c)
    return False


_PERSIAN_LETTERS = str.maketrans({"\u064A": "\u06CC", "\u0649": "\u06CC", "\u0643": "\u06A9"})


_YEH_FIX = str.maketrans({"\uFBFC": "\uFEEF", "\uFBFD": "\uFEF0",
                          "\uFBFE": "\uFEF3", "\uFBFF": "\uFEF4"})


def display(text):
    if has_rtl(text):
        text = text.translate(_PERSIAN_LETTERS)
    if not (SHAPE and arabic_reshaper and has_rtl(text)):
        return text
    return get_display(arabic_reshaper.reshape(text).translate(_YEH_FIX)).replace("\u200c", "")


def edit_distance(a, b):
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def score_word(word, typed, level, case_sensitive=False):
    t, u = normalize(word, case_sensitive), normalize(typed, case_sensitive)
    edits = edit_distance(t, u)
    if edits > -(-len(t) // 2):          # ceil(len / 2)
        return 0, len(t) * level
    return (len(t) - edits) * level, len(t) * level


def lb_load(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return [e for e in data if isinstance(e, dict) and isinstance(e.get("team"), str)
                and isinstance(e.get("score"), int)]
    except (OSError, ValueError, TypeError):
        return []


def lb_save(path, entries):
    try:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(entries, f, indent=2, ensure_ascii=False)
        os.replace(tmp, path)
    except OSError as e:
        return str(e)
    return None


def lb_sorted(entries):
    return sorted(entries, key=lambda e: (-e["score"], e.get("date", "")))


def lb_rank(ranked, entry):
    return 1 + sum(1 for e in ranked if e["score"] > entry["score"])


def bag_total(spec):
    return sum(spec[lv] for lv in BAG_RECIPE) + sum(b["count"] * bag_total(b) for b in spec["bags"])


def parse_bag(spec, depth=0):
    if not isinstance(spec, dict) or depth > 6:
        return None
    out = {}
    try:
        for lv in BAG_RECIPE:
            out[lv] = int(spec.get(lv, 0))
        out["count"] = int(spec.get("count", 1))
        out["bags"] = [parse_bag(b, depth + 1) for b in (spec.get("bags") or [])]
    except (TypeError, ValueError):
        return None
    if any(out[lv] < 0 for lv in BAG_RECIPE) or out["count"] < 0 or None in out["bags"]:
        return None
    return out if bag_total(out) > 0 else None


def load_config():
    with open(CONFIG_PATH, encoding="utf-8") as f:
        cfg = json.load(f)
    cfg["timer_seconds"] = int(cfg.get("timer_seconds", 60))
    cfg["case_sensitive"] = bool(cfg.get("case_sensitive", False))
    cfg["font"] = cfg.get("font", "Consolas")
    cfg["font_size"] = int(cfg.get("font_size", 30))
    cfg["persian_font"] = cfg.get("persian_font", "Tahoma")
    cfg["rtl"] = cfg.get("rtl", "reshape")
    cfg["junk_code"] = bool(cfg.get("junk_code", True))
    cfg["cryptic"] = bool(cfg.get("cryptic", True))
    cfg["cryptic_style"] = "symbols" if cfg.get("cryptic_style") == "symbols" else "glitch"
    cfg["cryptic_glyphs"] = str(cfg.get("cryptic_glyphs") or
                                (CRYPTIC if cfg["cryptic_style"] == "symbols" else GLITCH_LETTERS))
    cfg["penalty"] = max(0, int(cfg.get("penalty", 5)))
    cfg["max_skips"] = max(0, int(cfg.get("max_skips", 3)))
    cfg["logo"] = str(cfg.get("logo") or "")
    cfg["logo_height"] = min(200, max(16, int(cfg.get("logo_height", 44))))
    cfg["bag"] = parse_bag(cfg.get("bag")) or parse_bag(BAG_RECIPE)
    cfg["leaderboard_file"] = os.path.join(HERE, str(cfg.get("leaderboard_file") or "leaderboard.json"))
    words = cfg.get("words", {})
    for level in BAG_RECIPE:
        words[level] = list(dict.fromkeys(w.strip().translate(_PERSIAN_LETTERS)
                                          for w in words.get(level, []) if w.strip()))
    cfg["words"] = words
    return cfg


class WordBag:

    def __init__(self, words, recipe=None):
        self.words = words
        self.recipe = recipe or parse_bag(BAG_RECIPE)
        self.used = set()
        self.queue = []

    def _take(self, level):
        available = [w for w in self.words[level] if w not in self.used]
        if not available:
            return None
        w = random.choice(available)
        self.used.add(w)
        return (w, int(level))

    def _open(self, spec):
        items = [("word", lv) for lv in BAG_RECIPE for _ in range(spec[lv])]
        items += [("bag", sub) for sub in spec["bags"] for _ in range(sub["count"])]
        random.shuffle(items)
        out = []
        for kind, x in items:
            if kind == "word":
                pick = self._take(x)
                if pick:
                    out.append(pick)
            else:
                out.extend(self._open(x))
        return out

    def next(self):
        if not self.queue:
            self.queue = self._open(self.recipe)
        return self.queue.pop(0) if self.queue else None  # None = out of words


class FlatButton(tk.Label):
    def __init__(self, parent, text, command, color="#ffffff"):
        super().__init__(parent, text=text, bg="#3c3c3c", fg=color, padx=9, pady=5,
                         cursor="hand2", font=("Segoe UI", 15))
        self.command, self.enabled, self.color = command, True, color
        self.bind("<Button-1>", lambda e: self.enabled and self.command())
        self.bind("<Enter>", lambda e: self.enabled and self.config(bg="#505050"))
        self.bind("<Leave>", lambda e: self.config(bg="#3c3c3c"))

    def set_enabled(self, on):
        self.enabled = on
        self.config(fg=self.color if on else "#777777", bg="#3c3c3c",
                    cursor="hand2" if on else "arrow")


class App(tk.Tk):
    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        self.title("word_game.py - Word Game")
        self.geometry("980x640")
        self.minsize(640, 420)
        self.fullscreen = True
        self.attributes("-fullscreen", True)
        self.configure(bg=BG)
        self.code_font, self.code_bold, self.fa_font, self.fa_bold = self.pick_fonts()
        self.cr_font = tkfont.Font(family=self.code_font.actual("family"),
                                   size=max(8, round(cfg["font_size"] * CRYPTIC_SCALE)))
        self.last_rtl = False
        self.run_no, self.timer_id, self.anim, self.cryp_id = 0, None, None, None
        self.team, self.overlay, self.history, self.results_mode = "", None, [], False

        # --- top bar: timer (left) | buttons | score (right) ---
        bar = tk.Frame(self, bg=TITLE_BG)
        bar.pack(fill="x")
        self.timer_lbl = tk.Label(bar, bg=TITLE_BG, fg="#ffffff", padx=18, pady=8,
                                  font=("Segoe UI", 26, "bold"))
        self.timer_lbl.pack(side="left")
        self.score_lbl = tk.Label(bar, bg=TITLE_BG, fg="#ffffff", padx=18, pady=8,
                                  font=("Segoe UI", 26, "bold"))
        self.score_lbl.pack(side="right")
        mid = tk.Frame(bar, bg=TITLE_BG)
        mid.pack(expand=True)
        self.logo_img = self.load_logo()
        if self.logo_img:                                   # logo sits just left of the buttons
            tk.Label(mid, image=self.logo_img, bg=TITLE_BG).pack(side="left", padx=(0, 18))
        self.start_btn = FlatButton(mid, "\u25B6 Start", lambda: self.begin(False))
        self.start_btn.pack(side="left", padx=4)
        self.new_btn = FlatButton(mid, "\u21BB New Run", lambda: self.begin(True))
        self.new_btn.pack(side="left", padx=4)
        self.lb_btn = FlatButton(mid, "\u2605 Leaderboard", self.show_leaderboard)
        self.lb_btn.pack(side="left", padx=3)
        self.pen_btn = FlatButton(mid, f"\u26A0 Penalty \u2212{cfg['penalty']}", self.penalty,
                                  color="#f48771")
        self.pen_btn.pack(side="left", padx=3)
        self.pen_btn.set_enabled(False)

        # --- tab strip ---
        tabs = tk.Frame(self, bg=TAB_BG)
        tabs.pack(fill="x")
        tk.Label(tabs, text="word_game.py", bg=BG, fg="#ffffff", padx=16, pady=6,
                 font=("Segoe UI", 14)).pack(side="left")

        # --- status bar ---
        status = tk.Frame(self, bg=STATUS_BG)
        status.pack(side="bottom", fill="x")
        self.status_l = tk.Label(status, bg=STATUS_BG, fg="#ffffff", padx=10, font=("Segoe UI", 13))
        self.status_l.pack(side="left")
        self.status_m = tk.Label(status, bg=STATUS_BG, fg="#ffffff", padx=10, font=("Segoe UI", 13))
        self.status_m.pack(side="left")
        tk.Label(status, text="UTF-8     Python", bg=STATUS_BG, fg="#ffffff", padx=10,
                 font=("Segoe UI", 13)).pack(side="right")

        # --- editor: gutter + code ---
        editor = tk.Frame(self, bg=BG)
        editor.pack(fill="both", expand=True)
        self.editor_frame = editor
        common = dict(bg=BG, font=self.code_font, bd=0, highlightthickness=0,
                      pady=8, wrap="none", spacing1=2, spacing3=2, cursor="arrow")
        self.gutter = tk.Text(editor, width=5, fg=LINE_NUM, padx=10, takefocus=0,
                              state="disabled", **common)
        self.gutter.pack(side="left", fill="y")
        self.gutter.tag_configure("on", foreground=LINE_NUM_ON)
        # invisible Persian letter: keeps gutter line height equal to Persian code lines
        self.gutter.tag_configure("fahide", foreground=BG, font=self.fa_font)
        self.gutter.tag_configure("crhide", foreground=BG, font=self.code_font)
        for ev in ("<Button-1>", "<B1-Motion>", "<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.gutter.bind(ev, lambda e: "break")
        self.text = tk.Text(editor, fg=FG, padx=12, insertbackground="#aeafad",
                            insertwidth=2, insertofftime=500, insertontime=600,
                            yscrollcommand=lambda a, b: self.gutter.yview_moveto(a), **common)
        self.text.pack(side="left", fill="both", expand=True)
        t = self.text
        self.apply_tags(t)
        t.bind("<Key>", self.on_key)
        for ev in ("<Button-1>", "<Double-Button-1>", "<Triple-Button-1>", "<B1-Motion>"):
            t.bind(ev, lambda e: (self.text.focus_set(), "break")[1])

        self.reset_state()
        t.focus_set()

    def load_logo(self):
        if not self.cfg["logo"]:
            return None
        path = os.path.join(HERE, self.cfg["logo"])
        if not os.path.isfile(path):
            return None
        h = self.cfg["logo_height"]
        try:
            from PIL import Image, ImageTk
            img = Image.open(path).convert("RGBA")
            img = img.resize((max(1, round(img.width * h / img.height)), h), Image.LANCZOS)
            return ImageTk.PhotoImage(img)
        except ImportError:
            pass
        except Exception:
            return None
        try:
            photo = tk.PhotoImage(file=path)
            if photo.height() > h:
                photo = photo.subsample(-(-photo.height() // h))
            elif photo.height() * 2 <= h:
                photo = photo.zoom(h // photo.height())
            return photo
        except tk.TclError:
            return None

    def apply_tags(self, t):
        t.tag_configure("comment", foreground=COMMENT)
        t.tag_configure("curword", foreground=WORD_FG, font=self.code_bold)
        t.tag_configure("curbar", background=WORD_BG)
        t.tag_configure("kw", foreground=KEYWORD)
        t.tag_configure("module", foreground=CURWORD)
        t.tag_configure("func", foreground=FUNC)
        t.tag_configure("paren", foreground=PAREN)
        t.tag_configure("str", foreground=STRING)
        t.tag_configure("ok", foreground=OK)
        t.tag_configure("bad", foreground=BAD)
        t.tag_configure("curline", background=CUR_LINE)
        t.tag_configure("var", foreground=VAR)
        t.tag_configure("num", foreground=NUM)
        t.tag_configure("kwb", foreground=KW_BLUE)
        t.tag_configure("plain", foreground=FG)
        t.tag_configure("skipinfo", foreground="#cfd8dc")
        t.tag_configure("cryptic", foreground=CRYPTIC_COLOR, font=self.cr_font)
        for name, col in GLITCH_COLORS.items():
            t.tag_configure(name, foreground=col, font=self.cr_font)
        for pts, col in ((1, "#89d185"), (2, "#e5c07b"), (3, "#c586c0")):
            t.tag_configure(f"pt{pts}", foreground=col)
        t.tag_configure("fa", font=self.fa_font)
        t.tag_configure("fabold", font=self.fa_bold)

    def pick_fonts(self):
        fams = set(tkfont.families())
        for name in (self.cfg["font"], "Consolas", "Menlo", "DejaVu Sans Mono", "Courier New"):
            if name in fams:
                break
        else:
            name = tkfont.nametofont("TkFixedFont").actual("family")
        size = self.cfg["font_size"]
        fa = self.cfg["persian_font"] if self.cfg["persian_font"] in fams else name
        return (tkfont.Font(family=name, size=size),
                tkfont.Font(family=name, size=size, weight="bold"),
                tkfont.Font(family=fa, size=size),
                tkfont.Font(family=fa, size=size, weight="bold"))

    def reset_state(self):
        for attr in ("timer_id", "anim", "cryp_id"):
            if getattr(self, attr):
                self.after_cancel(getattr(self, attr))
                setattr(self, attr, None)
        self.score = 0
        self.history, self.results_mode, self.penalties, self.skips_used = [], False, 0, 0
        self.pen_btn.set_enabled(False)
        self.remaining = self.cfg["timer_seconds"]
        self.running = self.pending = False
        self.current, self.typed, self.cur_line = None, "", 3
        self.bag = WordBag(self.cfg["words"], self.cfg["bag"])
        self.junk_bag = []
        self.tail, self.queue, self.exhausted = 1, [], False
        t = self.text
        t.delete("1.0", "end")
        t.insert("1.0", "import", "kw")
        t.insert("end-1c", " time", "module")
        t.insert("end-1c", "\n\n")
        t.insert("end-1c", "# Press Start to begin", "comment")
        t.insert("end-1c", "\n" * PAD)
        t.config(insertwidth=0)
        t.yview_moveto(0)
        self.start_btn.set_enabled(True)
        self.refresh_labels()
        self.status_l.config(text=f"Run {self.run_no}" if self.run_no else "Ready")
        self.status_m.config(text="")
        self.update_gutter()

    def refresh_labels(self):
        self.timer_lbl.config(text=f"\u23F1 {self.remaining}s",
                              fg="#f48771" if self.remaining <= 10 else "#ffffff")
        self.score_lbl.config(text=f"Score: {self.score}")

    def update_gutter(self):
        n = int(self.text.index("end-1c").split(".")[0])
        g = self.gutter
        g.config(state="normal")
        g.delete("1.0", "end")
        lines = self.text.get("1.0", "end-1c").split("\n")
        glyphs = set(self.cfg["cryptic_glyphs"])
        glitch = self.cfg["cryptic_style"] == "glitch"
        for i in range(1, n + 1):
            g.insert("end-1c", f"{i:>3}" + ("\n" if i < n else ""))
            if has_rtl(lines[i - 1]):
                g.insert(f"{i}.end", "\u0627", "fahide")
            elif self.cfg["cryptic"] and (
                    any("\u0300" <= c <= "\u036f" for c in lines[i - 1]) if glitch
                    else any(c in glyphs for c in lines[i - 1])):
                g.insert(f"{i}.end", "a\u0301\u0323\u0336" if glitch else self.cfg["cryptic_glyphs"][0],
                         "crhide")
        g.tag_add("on", f"{self.cur_line}.0", f"{self.cur_line}.3")
        g.config(state="disabled")
        g.yview_moveto(self.text.yview()[0])

    def start_run(self):
        if self.running:
            return
        self.running = True
        self.run_no += 1
        self.status_l.config(text=f"Run {self.run_no}")
        self.start_btn.set_enabled(False)
        self.pen_btn.set_enabled(True)
        self.text.config(insertwidth=2)
        self.text.focus_set()
        t = self.text
        t.delete("2.0", "end")
        t.insert("1.end", "\n" * PAD)
        self.tail, self.queue, self.exhausted = 1, [], False
        self.advance()
        self.timer_id = self.after(1000, self.tick)
        if self.cfg["cryptic"]:
            self.cryp_id = self.after(130, self.cryptic_tick)

    def new_run(self):
        self.reset_state()
        self.start_run()

    def tick(self):
        self.remaining -= 1
        self.refresh_labels()
        if self.remaining <= 0:
            self.end_run("Time's up!")
        else:
            self.timer_id = self.after(1000, self.tick)

    def penalty(self):
        if not self.running:
            return
        self.score -= self.cfg["penalty"]
        self.penalties += 1
        self.refresh_labels()
        self.score_lbl.config(fg="#f48771")
        self.after(300, lambda: self.score_lbl.config(fg="#ffffff"))
        self.text.focus_set()

    def end_run(self, msg):
        self.running = False
        self.pen_btn.set_enabled(False)
        for attr in ("timer_id", "cryp_id"):
            if getattr(self, attr):
                self.after_cancel(getattr(self, attr))
                setattr(self, attr, None)
        if self.pending:
            word, lvl = self.current
            best = len(normalize(word, self.cfg["case_sensitive"])) * lvl
            self.history.append({"word": word, "typed": self.typed, "points": 0, "best": best,
                                 "level": lvl, "skipped": True, "timeout": True})
            self.pending = False
        self.queue = []
        self.status_m.config(text="")
        done = sum(1 for h in self.history if not h.get("skipped"))
        entry = {"team": self.team or "(no name)", "score": self.score, "words": done,
                 "date": time.strftime("%Y-%m-%d %H:%M"), "seconds": self.cfg["timer_seconds"]}
        entries = lb_load(self.cfg["leaderboard_file"])
        entries.append(entry)
        err = lb_save(self.cfg["leaderboard_file"], entries)
        self.show_results(msg, entry, lb_sorted(entries), err)

    def append_line(self, widget, segments):
        for txt, tag in segments:
            tags = (tag,)
            if has_rtl(txt):
                tags += ("fabold" if tag == "curword" else "fa",)
            widget.insert("end-1c", txt, tags)
        widget.insert("end-1c", "\n")

    def leaderboard_lines(self, widget, ranked, limit, mine=None):
        if not ranked:
            self.append_line(widget, [("# no runs yet", "comment")])
            return
        self.append_line(widget, [("leaderboard", "var"), (" = [", "plain")])
        for e in ranked[:limit]:
            segs = [("    (", "plain"), (str(lb_rank(ranked, e)), "num"), (", ", "plain"),
                    (f'"{display(e["team"])}"', "str"), (", ", "plain"), (str(e["score"]), "num"),
                    ("),", "plain"), (f"   # {e.get('date', '')}", "comment")]
            if e is mine:
                segs.append(("   \u25C0 this run", "ok"))
            self.append_line(widget, segs)
        if len(ranked) > limit:
            self.append_line(widget, [(f"    # ... {len(ranked) - limit} more", "comment")])
        self.append_line(widget, [("]", "plain")])

    def show_results(self, msg, entry, ranked, err):
        t = self.text
        t.delete("1.0", "end")
        A = lambda segs: self.append_line(t, segs)
        done = [h for h in self.history if not h.get("skipped")]
        perfect = sum(1 for h in done if h["points"] == h["best"])
        skipped = sum(1 for h in self.history if h.get("skipped") and not h.get("timeout"))
        unfinished = sum(1 for h in self.history if h.get("timeout"))
        A([("import", "kw"), (" time", "module")])
        A([])
        A([(f"# {msg}   team: {display(entry['team'])}", "comment")])
        A([("print", "func"), ("(", "paren"), (f'"Final score: {self.score}"', "curword"), (")", "paren")])
        t.tag_add("curbar", "4.0", "4.end+1c")
        A([(f"# rank {lb_rank(ranked, entry)} of {len(ranked)}   |   {len(done)} typed, "
            f"{perfect} perfect, {skipped} skipped"
            + (f", {unfinished} unfinished" if unfinished else "")
            + (f", {self.penalties} penalt{'y' if self.penalties == 1 else 'ies'} "
               f"(-{self.penalties * self.cfg['penalty']})" if self.penalties else ""), "comment")])
        if err:
            A([(f"# could not save the leaderboard: {err}", "bad")])
        A([])
        self.leaderboard_lines(t, ranked, 10, entry)
        A([])
        if not self.history:
            A([("results", "var"), (" = []", "plain")])
        else:
            A([("results", "var"), (" = [", "plain")])
            for h in self.history:
                if h.get("skipped"):
                    note, tag = (f"   # {'time ran out' if h.get('timeout') else 'skipped'}  x{h['level']}",
                                 "comment")
                else:
                    p, b = h["points"], h["best"]
                    note = f"   # {p:+d} / {b}  x{h['level']}"
                    tag = "ok" if p == b else ("bad" if p <= 0 else "func")
                A([("    (", "plain"), (f'"{display(h["word"])}"', "str"), (", ", "plain"),
                   (f'"{display(h["typed"])}"', "str"), ("),", "plain"), (note, tag)])
            A([("]", "plain")])
        t.config(insertwidth=0)
        self.cur_line, self.results_mode = 4, True
        self.update_gutter()
        t.yview_moveto(0)

    def show_leaderboard(self):
        if self.running or self.overlay:
            return
        ov = tk.Frame(self.editor_frame, bg=BG, highlightthickness=2, highlightbackground=STATUS_BG)
        ov.place(relx=0.5, rely=0.5, relwidth=0.88, relheight=0.94, anchor="center")
        head = tk.Frame(ov, bg=TITLE_BG)
        head.pack(fill="x")
        tk.Label(head, text="\u2605  Leaderboard", bg=TITLE_BG, fg="#ffffff", padx=16, pady=8,
                 font=("Segoe UI", 20, "bold")).pack(side="left")
        FlatButton(head, "Close", self.close_overlay).pack(side="right", padx=10, pady=6)
        sb = tk.Scrollbar(ov)
        sb.pack(side="right", fill="y")
        body = tk.Text(ov, bg=BG, fg=FG, font=self.code_font, bd=0, highlightthickness=0, padx=14,
                       pady=8, wrap="none", spacing1=2, spacing3=2, cursor="arrow",
                       yscrollcommand=sb.set)
        body.pack(fill="both", expand=True)
        sb.config(command=body.yview)
        self.apply_tags(body)
        self.leaderboard_lines(body, lb_sorted(lb_load(self.cfg["leaderboard_file"])), 50)
        body.config(state="disabled")
        body.bind("<Escape>", lambda e: (self.close_overlay(), "break")[1])
        body.focus_set()
        self.overlay = ov

    def begin(self, new):
        if self.running or self.overlay:
            return
        self.ask_team(self.new_run if new else self.start_run)

    def ask_team(self, proceed):
        card = "#252526"
        ov = tk.Frame(self.editor_frame, bg=card, highlightthickness=2,
                      highlightbackground=STATUS_BG, padx=48, pady=30)
        ov.place(relx=0.5, rely=0.42, anchor="center")
        big = tkfont.Font(family=self.fa_font.actual("family"), size=24)
        tk.Label(ov, text="Team name", bg=card, fg="#ffffff", font=("Segoe UI", 24, "bold")).pack()
        entry = tk.Entry(ov, font=big, width=22, justify="center", bg="#3c3c3c", fg=FG,
                         insertbackground=FG, relief="flat")
        entry.pack(pady=(16, 4), ipady=6)
        entry.insert(0, self.team)
        entry.select_range(0, "end")
        preview = tk.Label(ov, bg=card, fg="#9d9d9d", font=big, height=1)
        preview.pack()
        hint = tk.Label(ov, bg=card, fg=BAD, font=("Segoe UI", 13), height=1)
        hint.pack()
        row = tk.Frame(ov, bg=card)
        row.pack(pady=(10, 0))

        def confirm():
            name = entry.get().strip()[:30]
            if not name:
                hint.config(text="Please enter a team name")
                entry.focus_set()
                return
            self.team = name
            self.close_overlay()
            proceed()

        def update_preview(_e=None):
            text = entry.get()
            preview.config(text=display(text) if has_rtl(text) else "")
            hint.config(text="")

        FlatButton(row, "\u25B6  Start run", confirm).pack(side="left", padx=6)
        FlatButton(row, "Cancel", self.close_overlay).pack(side="left", padx=6)
        entry.bind("<Return>", lambda e: confirm())
        entry.bind("<Escape>", lambda e: self.close_overlay())
        entry.bind("<KeyRelease>", update_preview)
        update_preview()
        self.overlay = ov
        entry.focus_force()

    def close_overlay(self):
        if self.overlay:
            self.overlay.destroy()
            self.overlay = None
        self.text.focus_set()

    def put_segments(self, lineno, segments, current=False):
        t = self.text
        t.delete(f"{lineno}.0", f"{lineno}.end")
        for txt, tag in segments:
            tags = (tag,)
            if has_rtl(txt):
                tags += ("fabold" if tag == "curword" else "fa",)
            t.insert(f"{lineno}.end", txt, tags)
        if current:
            t.tag_add("curline", f"{lineno}.0", f"{lineno}.end+1c")

    @staticmethod
    def print_segments(typed, suffix=None):
        segs = [("print", "func"), ("(", "paren"), ('"', "str"), (display(typed), "str"),
                ('"', "str"), (")", "paren")]
        if suffix:
            segs.append(suffix)
        return segs

    def render_current(self):
        L = self.cur_line
        self.put_segments(L, self.print_segments(self.typed), current=True)
        rtl = SHAPE and is_rtl_text(self.typed)
        self.text.mark_set("insert", f"{L}.0+7c" if rtl else f"{L}.end-2c")
        now = has_rtl(self.typed)
        if now != self.last_rtl:
            self.last_rtl = now
            self.update_gutter()

    def finish_line(self, suffix):
        L, t = self.cur_line, self.text
        self.put_segments(L, self.print_segments(self.typed, suffix))
        t.tag_remove("curline", f"{L}.0", f"{L}.end+1c")
        t.tag_remove("curword", f"{L-1}.0", f"{L-1}.end")
        t.tag_remove("curbar", f"{L-1}.0", f"{L-1}.end+1c")
        t.tag_add("comment", f"{L-1}.0", f"{L-1}.end")
        self.pending = False

    def generate_block(self):
        nxt = self.bag.next()
        if nxt is None:
            self.exhausted = True
            return None
        t, L = self.text, self.tail
        junk = self.next_junk() if self.cfg["junk_code"] else []
        t.insert(f"{L}.end", "\n" * (len(junk) + 4))
        for i, line in enumerate(junk):
            self.put_segments(L + 2 + i, code_segments(line))
        c = L + len(junk) + 3
        self.put_segments(c + 1, self.print_segments(""))
        self.tail = c + 1
        blk = {"word": nxt[0], "pts": nxt[1], "c": c, "p": c + 1}
        if self.cfg["cryptic"]:
            blk["glyphs"] = [self.new_cell() for _ in range(max(3, min(len(nxt[0]), 14)))]
            self.put_segments(c, [("".join(blk["glyphs"]), "cryptic")])
        return blk

    def new_cell(self):
        cell = random.choice(self.cfg["cryptic_glyphs"])
        if self.cfg["cryptic_style"] == "glitch":
            for _ in range(random.choice((0, 1, 1, 1, 2))):
                cell += random.choice(_MARKS)
        return cell

    def cryptic_tick(self):
        self.cryp_id = None
        if not (self.running and self.cfg["cryptic"]):
            return
        for blk in self.queue:
            g = blk["glyphs"]
            roll = random.random()
            if roll < 0.12:
                g[:] = [self.new_cell() for _ in g]
            elif roll >= 0.25:
                for i in random.sample(range(len(g)), random.randint(1, max(1, len(g) // 2))):
                    g[i] = self.new_cell()
            segs = []
            for ch in g:
                r = random.random()
                if r < 0.06:
                    segs.append((random.choice(GLITCH_NOISE), "cryptic"))
                elif r < 0.20:
                    segs.append((ch, random.choice(list(GLITCH_COLORS))))
                else:
                    segs.append((ch, "cryptic"))
            self.put_segments(blk["c"], segs)
        self.cryp_id = self.after(random.choice(GLITCH_DELAYS), self.cryptic_tick)

    def fill_queue(self):
        while not self.exhausted and len(self.queue) < LOOK:
            blk = self.generate_block()
            if blk:
                self.queue.append(blk)

    def advance(self):
        self.fill_queue()
        if not self.queue:
            self.end_run("No more words!")
            return
        blk = self.queue.pop(0)
        word, pts = blk["word"], blk["pts"]
        self.current, self.typed, self.pending = (word, pts), "", True
        self.cur_line = blk["p"]
        left = self.skips_left()
        label = [(f"   ({pts} pt{'s' if pts > 1 else ''})", f"pt{pts}"),
                 (f"   skips left: {left}", "skipinfo" if left else "bad")]
        self.put_segments(blk["c"], [(f"\u25B6 {display(word)}", "curword")] + label)
        self.text.tag_add("curbar", f"{blk['c']}.0", f"{blk['c']}.end+1c")
        self.show_status()
        self.last_rtl = False
        self.render_current()
        self.update_gutter()
        self.scroll_to_current()

    def skips_left(self):
        return max(0, self.cfg["max_skips"] - self.skips_used)

    def show_status(self):
        if self.current and self.running:
            pts = self.current[1]
            self.status_m.config(text=f"Next word: {pts} point{'s' if pts > 1 else ''}"
                                      f"   |   Skips left: {self.skips_left()}")

    def next_junk(self):
        lines = []
        for k in range(random.choice([1, 1, 2])):
            if not self.junk_bag:
                self.junk_bag = random.sample(JUNK, len(JUNK))
            if k:
                lines.append("")
            lines += self.junk_bag.pop()
        return lines

    def scroll_to_current(self):
        if self.anim:
            self.after_cancel(self.anim)
        self.update_idletasks()

        def step():
            self.anim = None
            bb = self.text.bbox(f"{self.cur_line - 1}.0")
            target = self.text.winfo_height() * 0.3
            if (bb is not None and bb[1] <= target) or self.text.yview()[1] >= 1.0:
                return
            dist = 40 if bb is None else bb[1] - target
            self.text.yview_scroll(int(max(3, dist // 5)), "pixels")
            self.anim = self.after(12, step)
        step()

    def set_fullscreen(self, on):
        self.fullscreen = on
        self.attributes("-fullscreen", on)

    def on_key(self, e):
        if e.keysym == "F11":
            self.set_fullscreen(not self.fullscreen)
            return "break"
        if e.keysym == "Escape":
            self.set_fullscreen(False)
            return "break"
        if not self.running:
            moves = {"Down": ("scroll", 1, "units"), "Up": ("scroll", -1, "units"),
                     "Next": ("scroll", 1, "pages"), "Prior": ("scroll", -1, "pages"),
                     "Home": ("moveto", 0), "End": ("moveto", 1)}
            if e.keysym in moves:
                self.text.yview(*moves[e.keysym])
        if self.running and self.pending:
            if e.keysym in ("Return", "KP_Enter"):
                self.submit()
            elif e.keysym == "BackSpace":
                self.typed = self.typed[:-1]
                self.render_current()
            elif e.char and e.char.isprintable() and len(self.typed) < MAX_LEN:
                self.typed += e.char
                self.render_current()
        return "break"

    def submit(self):
        word, pts = self.current
        cs = self.cfg["case_sensitive"]
        if not normalize(self.typed, cs):
            if self.skips_left() == 0:
                self.status_m.config(text="No skips left - type something (a wrong answer is fine)")
                self.after(2500, self.show_status)
                return
            self.skips_used += 1
            best = len(normalize(word, cs)) * pts
            self.history.append({"word": word, "typed": self.typed, "points": 0, "best": best,
                                 "level": pts, "skipped": True})
            self.finish_line(("  # skipped", "comment"))
            self.advance()
            return
        points, best = score_word(word, self.typed, pts, cs)
        self.score += points
        self.history.append({"word": word, "typed": self.typed, "points": points, "best": best,
                             "level": pts})
        tag = "ok" if points == best else ("bad" if points <= 0 else "func")
        mark = "\u2713" if points == best else ("\u2717" if points <= 0 else "~")
        self.finish_line((f"  # {mark} {points:+d} / {best}", tag))
        self.refresh_labels()
        self.advance()


if __name__ == "__main__":
    try:
        config = load_config()
        SHAPE = config["rtl"] == "reshape"
        if SHAPE and arabic_reshaper is None and any(
                has_rtl(w) for ws in config["words"].values() for w in ws):
            raise ValueError("Persian words need two extra packages.\n"
                             "Run this once:  pip install arabic-reshaper python-bidi")
    except (OSError, ValueError) as e:
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("Word Game", f"Could not start with {os.path.basename(CONFIG_PATH)}:\n{e}")
        sys.exit(1)
    App(config).mainloop()
