"""Small styled popups."""

import tkinter as tk

from .anim import Animator
from .theme import BG, BTN_GREY, BTN_GREY_HOVER, BTN_GREY_OUT, GREEN, GREEN_HOVER, GREEN_OUT, OUTLINE, TEXT, MUTED, font
from .widgets import Pill


def ask_name(parent, animator, title, prompt, default=""):
    """Modal popup asking for a name. Returns the stripped name, or None if cancelled."""
    top = tk.Toplevel(parent)
    top.title(title)
    top.configure(bg=OUTLINE)
    top.resizable(False, False)
    top.transient(parent)
    result = {"value": None}

    inner = tk.Frame(top, bg=BG)
    inner.pack(padx=1, pady=1)
    tk.Label(inner, text=title, bg=BG, fg=TEXT, font=font(11, True)).pack(anchor="w", padx=16, pady=(14, 0))
    tk.Label(inner, text=prompt, bg=BG, fg=MUTED, font=font(9)).pack(anchor="w", padx=16, pady=(2, 8))
    entry = tk.Entry(inner, bg="#050505", fg=TEXT, insertbackground=TEXT, relief="flat",
                     highlightthickness=1, highlightbackground=OUTLINE, highlightcolor="#6a6a6a",
                     font=font(10), width=34)
    entry.insert(0, default)
    entry.pack(padx=16, ipady=5)
    entry.select_range(0, "end")

    def confirm(_event=None):
        value = entry.get().strip()
        if value:
            result["value"] = value
            top.destroy()

    def cancel(_event=None):
        top.destroy()

    row = tk.Frame(inner, bg=BG)
    row.pack(fill="x", padx=16, pady=14)
    Pill(row, animator, "Cancel", BTN_GREY, BTN_GREY_HOVER, BTN_GREY_OUT, cancel, height=32,
         bg=BG).pack(side="left", fill="x", expand=True, padx=(0, 6))
    Pill(row, animator, "Save", GREEN, GREEN_HOVER, GREEN_OUT, confirm, height=32,
         bg=BG).pack(side="left", fill="x", expand=True, padx=(6, 0))

    entry.bind("<Return>", confirm)
    entry.bind("<Escape>", cancel)
    top.bind("<Escape>", cancel)

    # centre over parent and make modal
    top.update_idletasks()
    px, py = parent.winfo_rootx(), parent.winfo_rooty()
    pw, ph = parent.winfo_width(), parent.winfo_height()
    w, h = top.winfo_reqwidth(), top.winfo_reqheight()
    top.geometry(f"+{px + (pw - w) // 2}+{py + (ph - h) // 3}")
    top.grab_set()
    entry.focus_set()
    parent.wait_window(top)
    return result["value"]
