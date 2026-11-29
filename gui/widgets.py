"""Custom canvas widgets: pill buttons, minimal icons, and the animated sidebar."""

import tkinter as tk

from .anim import ease_in_out, ease_out_cubic
from .theme import (BTN_GREY, DIM, MUTED, OUTLINE, RED, SIDEBAR, TEXT, font, lerp_color,
                    rounded_points)

EXPANDED_W = 184
COLLAPSED_W = 56
ANIM_MS = 240
ROW_H = 44
TOP = 8


class Pill(tk.Canvas):
    """Rounded button; the fill fades between colours on hover. Redraws only when colour changes."""

    def __init__(self, parent, animator, text, base, hover, outline, command=None,
                 height=34, radius=12, size=10, bg=SIDEBAR):
        super().__init__(parent, height=height, bg=bg, highlightthickness=0, bd=0, cursor="hand2")
        self.animator = animator
        self.text = text
        self.base, self.hover_color, self.outline_color = base, hover, outline
        self.command = command
        self.radius = radius
        self.size = size
        self._cur = base
        self._target = base
        self._enabled = True
        self._key = f"pill-{id(self)}"
        self.bind("<Enter>", lambda e: self._fade_to(self.hover_color))
        self.bind("<Leave>", lambda e: self._fade_to(self.base))
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<Configure>", lambda e: self._draw())

    def set_text(self, text):
        self.text = text
        self._draw()

    def set_enabled(self, enabled):
        self._enabled = enabled
        self._cur = self.base if enabled else BTN_GREY
        self._target = self._cur
        self.config(cursor="hand2" if enabled else "arrow")
        self._draw()

    def _press(self, _event):
        if self._enabled and self.command:
            self.command()

    def _fade_to(self, color):
        if not self._enabled or color == self._target:
            return
        self._target = color
        start = self._cur

        def step(t):
            self._cur = lerp_color(start, color, t)
            self._draw()

        self.animator.add(self._key, 200, step, ease=ease_in_out)

    def _draw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w <= 2 or h <= 2:
            return
        self.create_polygon(rounded_points(1, 1, w - 1, h - 1, self.radius), smooth=True,
                            fill=self._cur, outline=self.outline_color, width=1)
        self.create_text(w // 2, h // 2, text=self.text, fill=TEXT if self._enabled else DIM,
                         font=font(self.size, bold=True))


def draw_icon(canvas, cx, cy, kind, color, size=14):
    """Minimal line icons."""
    r = size / 2
    if kind == "main":  # target: ring and centre dot
        canvas.create_oval(cx - r, cy - r, cx + r, cy + r, outline=color, width=1.5)
        canvas.create_oval(cx - 2, cy - 2, cx + 2, cy + 2, fill=color, outline=color)
    elif kind == "configs":  # three list lines
        for dy in (-r * 0.6, 0, r * 0.6):
            canvas.create_line(cx - r, cy + dy, cx + r, cy + dy, fill=color, width=1.5)
    elif kind == "settings":  # two sliders
        for dy, knob in ((-r * 0.5, -r * 0.4), (r * 0.5, r * 0.4)):
            canvas.create_line(cx - r, cy + dy, cx + r, cy + dy, fill=color, width=1.5)
            canvas.create_oval(cx + knob - 2, cy + dy - 2, cx + knob + 2, cy + dy + 2,
                               fill=color, outline=color)
    elif kind == "chevron_left":
        canvas.create_line(cx + 2, cy - 4, cx - 2, cy, cx + 2, cy + 4, fill=color, width=1.5)
    elif kind == "chevron_right":
        canvas.create_line(cx - 2, cy - 4, cx + 2, cy, cx - 2, cy + 4, fill=color, width=1.5)


class TabList(tk.Canvas):
    """Sidebar tab list. The selected tab grows and gets bolder, and shows a short preview."""

    def __init__(self, parent, animator, tabs, on_select):
        super().__init__(parent, bg=SIDEBAR, highlightthickness=0, bd=0)
        self.animator = animator
        self.tabs = tabs              # list of (key, label, icon, preview)
        self.on_select = on_select
        self.selected = tabs[0][0]
        self.hover = None
        self.grow = {key: 0.0 for key, *_ in tabs}
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", lambda e: self._set_hover(None))
        self.bind("<ButtonPress-1>", self._on_click)
        self.bind("<Configure>", lambda e: self._draw())
        self.grow[self.selected] = 1.0

    def _index_at(self, y):
        offset = y - TOP
        if offset < 0 or offset % ROW_H >= ROW_H - 4:
            return None
        idx = offset // ROW_H
        return idx if idx < len(self.tabs) else None

    def _on_motion(self, event):
        idx = self._index_at(event.y)
        self._set_hover(self.tabs[idx][0] if idx is not None else None)

    def _set_hover(self, key):
        if key != self.hover:
            self.hover = key
            self._draw()

    def _on_click(self, event):
        idx = self._index_at(event.y)
        if idx is not None:
            self.select(self.tabs[idx][0])

    def select(self, key):
        if key == self.selected:
            return
        old = self.selected
        self.selected = key
        self.animator.add(f"grow-{key}", ANIM_MS, lambda t: self._set_grow(key, t), ease=ease_out_cubic)
        self.animator.add(f"shrink-{old}", ANIM_MS, lambda t: self._set_grow(old, 1 - t), ease=ease_out_cubic)
        self.on_select(key)

    def _set_grow(self, key, value):
        self.grow[key] = value
        self._draw()

    def _draw(self):
        self.delete("all")
        w = self.winfo_width()
        if w <= 2:
            return
        labels = w > 120
        for i, (key, label, icon, _preview) in enumerate(self.tabs):
            y = TOP + i * ROW_H
            g = self.grow[key]
            is_sel = key == self.selected
            if is_sel or key == self.hover:
                self.create_polygon(rounded_points(6, y, w - 6, y + ROW_H - 6, 10), smooth=True,
                                    fill="#0c0c0c" if is_sel else "#070707",
                                    outline=OUTLINE if is_sel else "#1c1c1c", width=1)
            color = TEXT if is_sel else MUTED
            draw_icon(self, 28, y + (ROW_H - 6) / 2, icon, color, size=13 + 2 * g)
            if labels:
                self.create_text(48, y + (ROW_H - 6) / 2, text=label, anchor="w", fill=color,
                                 font=font(10 + 2 * g, bold=g > 0.5))
        if labels:
            idx = next(i for i, (k, *_) in enumerate(self.tabs) if k == self.selected)
            y = TOP + len(self.tabs) * ROW_H + 8
            self.create_text(16, y, text=self.tabs[idx][3], anchor="nw", width=max(w - 32, 80),
                             fill=MUTED, font=font(8))


class Toggle(tk.Canvas):
    """Chevron in an outlined box that retracts/extends the sidebar."""

    def __init__(self, parent, on_click):
        super().__init__(parent, width=COLLAPSED_W, height=48, bg=SIDEBAR, highlightthickness=0, bd=0,
                         cursor="hand2")
        self.on_click = on_click
        self.expanded = True
        self.hover = False
        self.bind("<ButtonPress-1>", lambda e: self.on_click())
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))
        self._draw()

    def _set_hover(self, value):
        self.hover = value
        self._draw()

    def set_state(self, expanded):
        self.expanded = expanded
        self._draw()

    def _draw(self):
        self.delete("all")
        self.create_rectangle(14, 10, 42, 38, outline="#6a6a6a" if self.hover else OUTLINE, width=1)
        draw_icon(self, 28, 24, "chevron_left" if self.expanded else "chevron_right", TEXT, size=8)


class Sidebar(tk.Frame):
    """Left navigation column. Width animates between expanded and collapsed."""

    def __init__(self, parent, animator, tabs, on_select, on_exit):
        super().__init__(parent, bg=SIDEBAR, width=EXPANDED_W)
        self.pack_propagate(False)
        self.animator = animator
        self.width = EXPANDED_W
        self.expanded = True
        self.toggle = Toggle(self, self.toggle_expanded)
        self.toggle.pack(fill="x", pady=(6, 0))
        self.tabs = TabList(self, animator, tabs, on_select)
        self.tabs.pack(fill="both", expand=True)
        self.exit_btn = Pill(self, animator, "Exit Macro", RED, "#e53935", "#5c0f0f",
                             command=on_exit, height=34, radius=12, size=10)
        self.exit_btn.pack(fill="x", padx=10, pady=10)

    def toggle_expanded(self):
        self.expanded = not self.expanded
        self.toggle.set_state(self.expanded)
        start = self.width
        end = EXPANDED_W if self.expanded else COLLAPSED_W

        def step(t):
            self.width = start + (end - start) * t
            self.config(width=int(self.width))

        self.animator.add("sidebar", ANIM_MS, step, ease=ease_out_cubic)
        self.exit_btn.set_text("Exit Macro" if self.expanded else "Exit")
