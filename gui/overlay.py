"""Always-on-top recording bar, styled after the Xbox Game Bar capture overlay."""

import time
import tkinter as tk

from .theme import MUTED, OUTLINE, RED, TEXT, font
from .widgets import Pill

BAR_BG = "#080808"
WIDTH, HEIGHT = 330, 44


class RecordOverlay(tk.Toplevel):
    def __init__(self, root, animator, on_finish):
        super().__init__(root)
        self.overrideredirect(True)          # no window chrome, like a game overlay
        self.attributes("-topmost", True)
        self.configure(bg=OUTLINE)
        self._running = False
        self._t0 = time.monotonic()
        self.rect = None

        x = (self.winfo_screenwidth() - WIDTH) // 2
        self.geometry(f"{WIDTH}x{HEIGHT}+{x}+12")

        inner = tk.Frame(self, bg=BAR_BG)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        dot = tk.Canvas(inner, width=12, height=12, bg=BAR_BG, highlightthickness=0, bd=0)
        dot.create_oval(2, 2, 10, 10, fill=RED, outline=RED)
        dot.pack(side="left", padx=(12, 6))

        self.timer = tk.Label(inner, text="00:00", bg=BAR_BG, fg=TEXT, font=font(10, True))
        self.timer.pack(side="left")
        tk.Label(inner, text="Macro in progress", bg=BAR_BG, fg=MUTED, font=font(9)).pack(
            side="left", padx=10)

        Pill(inner, animator, "Finish", "#0a0a0a", "#2a0a0a", RED, command=on_finish,
             height=28, radius=10, size=9, bg=BAR_BG).pack(side="right", padx=10, pady=8, fill="y")

    def start(self):
        self._running = True
        self._t0 = time.monotonic()
        self._tick()

    def _tick(self):
        if not self._running:
            return
        secs = int(time.monotonic() - self._t0)
        self.timer.config(text=f"{secs // 60:02d}:{secs % 60:02d}")
        self._update_rect()
        # Re-assert topmost: if the game or another window pushes the bar down, bring it back.
        self.attributes("-topmost", True)
        self.lift()
        self.after(500, self._tick)

    def _update_rect(self):
        # Refreshed on the Tk thread only; the input listener reads the stored tuple.
        self.rect = (self.winfo_rootx(), self.winfo_rooty(),
                     self.winfo_rootx() + self.winfo_width(), self.winfo_rooty() + self.winfo_height())

    def contains(self, x, y):
        """Thread-safe: True if a screen point is over this bar, so its own clicks aren't recorded."""
        rect = self.rect
        return rect is not None and rect[0] <= x <= rect[2] and rect[1] <= y <= rect[3]

    def close(self):
        self._running = False
        self.destroy()
