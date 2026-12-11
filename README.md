![NO SIGNAL preliminary round](poster.jpg)

# NO SIGNAL — Preliminary Round

Local game used for the preliminary round of **NO SIGNAL**, a contest held by the Artificial Intelligence Scientific Association, College of Farabi, University of Tehran, at the Faculty of Engineering.

Teams of three students — any major, no programming required — get everyday words across without saying them outright. A word shows up inside a fake code editor; the team describes it, and the player at the keyboard types it before the timer runs out. This round was on Monday, 26 Mehr 1405, from 12:30 to 14:00, on the upper floor of the Faculty of Engineering. The top eight teams went on to a head-to-head final.

## Run

Python 3 with Tkinter (ships with the python.org installers on Windows and macOS).

Persian words are drawn right to left only if these packages are installed:

```bash
pip install arabic-reshaper python-bidi
```

Install a Persian font such as Vazirmatn and set its name in `persian_font` inside `config.json`.

From this folder:

```bash
python word_game.pyw
```

On Windows, double-click `word_game.pyw`. Another config file can be passed as the first argument. The window opens fullscreen. **F11** toggles fullscreen, **Esc** leaves it. Press **Start**, type the highlighted word, and press **Enter**.

Edit words, the timer, and scoring, then launch the game from:

```bash
python config_editor.pyw
```

## How a run works

One machine, one team. Words are levels 1, 2, and 3; a higher level is worth more. The score for a guess is `(word length − edit distance) × level`. A guess wrong in more than half the letters scores 0. **Enter** on an empty line skips the word, up to `max_skips`. The **Penalty** button subtracts `penalty` points. When time runs out, the result is appended to `leaderboard.json`.

`config.json` holds `timer_seconds`, the `words` lists, the `bag` draw recipe, `penalty`, `max_skips`, fonts, and the cryptic-word effect (`cryptic_style`: `glitch` or `symbols`).
