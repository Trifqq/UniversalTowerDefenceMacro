"""Content pages: Main (controls and log), Macro Configs, Settings.

Pages are built the first time they are shown and not updated while hidden.
"""

import re
import tkinter as tk

from engine import DEFAULT_SETTINGS
from .theme import (BG, BLUE, BLUE_HOVER, BLUE_OUT, BTN_GREY, BTN_GREY_HOVER, BTN_GREY_OUT, DIM,
                    GREEN, GREEN_HOVER, GREEN_OUT, MUTED, OUTLINE, RED, RED_HOVER, RED_OUT, TEXT,
                    font, rounded_points)
from .widgets import Pill, draw_icon

LOG_TAGS = {
    "Key": "key",
    "Mouse": "mouse",
    "Scroll": "mouse",
    "Error": "warn",
    "Stopped": "warn",
    "Recording": "rec",
}
LOG_KEEP = 400


class MainPage(tk.Frame):
    def __init__(self, parent, shell):
        super().__init__(parent, bg=BG)
        self.shell = shell
        a = shell.animator

        left = tk.Frame(self, bg=BG, width=150)
        left.pack(side="left", fill="y", padx=(12, 8), pady=12)
        left.pack_propagate(False)
        tk.Label(left, text="Macro", bg=BG, fg=TEXT, font=font(12, True), anchor="w").pack(fill="x")
        self.active_label = tk.Label(left, text="No macro loaded", bg=BG, fg=MUTED, font=font(8),
                                     anchor="w", wraplength=140, justify="left")
        self.active_label.pack(fill="x", pady=(1, 8))

        self.record_btn = Pill(left, a, "Record", BLUE, BLUE_HOVER, BLUE_OUT, shell.toggle_record,
                               height=32, bg=BG)
        self.play_btn = Pill(left, a, "Play", GREEN, GREEN_HOVER, GREEN_OUT, shell.play, height=32, bg=BG)
        self.stop_btn = Pill(left, a, "Stop", BTN_GREY, BTN_GREY_HOVER, BTN_GREY_OUT, shell.stop_play,
                             height=32, bg=BG)
        self.load_btn = Pill(left, a, "Load", BTN_GREY, BTN_GREY_HOVER, BTN_GREY_OUT, shell.load_dialog,
                             height=32, bg=BG)
        for btn in (self.record_btn, self.play_btn, self.stop_btn, self.load_btn):
            btn.pack(fill="x", pady=3)
        self.stop_btn.set_enabled(False)

        right = tk.Frame(self, bg=BG)
        right.pack(side="left", fill="both", expand=True, padx=(0, 12), pady=12)
        tk.Label(right, text="Activity", bg=BG, fg=MUTED, font=font(9, True), anchor="w").pack(fill="x")
        box = tk.Frame(right, bg=OUTLINE)
        box.pack(fill="both", expand=True, pady=(4, 0))
        self.log = tk.Text(box, bg="#050505", fg=MUTED, relief="flat", bd=0, padx=8, pady=6,
                           font=("Consolas", 9), wrap="word", state="disabled", highlightthickness=0,
                           cursor="arrow")
        self.log.pack(fill="both", expand=True, padx=1, pady=1)
        for tag, color in (("key", "#8ab4ff"), ("mouse", "#9be59b"), ("warn", "#ff8a80"),
                           ("rec", "#ffb74d"), ("sys", "#b0b0b0")):
            self.log.tag_configure(tag, foreground=color)
        self.refresh_log()

    # ----- state ----------------------------------------------------------------
    def set_active(self, name):
        self.active_label.config(text=f"Loaded: {name}" if name else "No macro loaded")

    def set_recording(self, recording):
        self.record_btn.set_text("Recording..." if recording else "Record")
        self.record_btn.set_enabled(not recording)
        self.play_btn.set_enabled(not recording)
        self.load_btn.set_enabled(not recording)

    def set_playing(self, playing):
        self.play_btn.set_enabled(not playing)
        self.stop_btn.set_enabled(playing)
        self.record_btn.set_enabled(not playing)

    # ----- log ------------------------------------------------------------------
    def refresh_log(self):
        self.log.config(state="normal")
        self.log.delete("1.0", "end")
        for line in self.shell.log_lines:
            self._write(line)
        self.log.config(state="disabled")
        self.log.see("end")

    def append_log(self, line):
        self.log.config(state="normal")
        self._write(line)
        lines = int(self.log.index("end-1c").split(".")[0])
        if lines > LOG_KEEP:
            self.log.delete("1.0", f"{lines - LOG_KEEP}.0")
        self.log.config(state="disabled")
        self.log.see("end")

    def _write(self, line):
        tag = "sys"
        for prefix, t in LOG_TAGS.items():
            if line.startswith(prefix):
                tag = t
                break
        self.log.insert("end", line + "\n", tag)


class ConfigsPage(tk.Frame):
    def __init__(self, parent, shell):
        super().__init__(parent, bg=BG)
        self.shell = shell
        a = shell.animator

        left = tk.Frame(self, bg=BG, width=190)
        left.pack(side="left", fill="y", padx=(12, 8), pady=12)
        left.pack_propagate(False)
        tk.Label(left, text="Saved Macros", bg=BG, fg=TEXT, font=font(11, True), anchor="w").pack(fill="x")
        frame = tk.Frame(left, bg=OUTLINE)
        frame.pack(fill="both", expand=True, pady=(6, 0))
        self.listbox = tk.Listbox(frame, bg="#050505", fg=TEXT, selectbackground="#262626",
                                  selectforeground=TEXT, relief="flat", bd=0, highlightthickness=0,
                                  activestyle="none", font=font(9), exportselection=False)
        self.listbox.pack(side="left", fill="both", expand=True, padx=1, pady=1)
        scroll = tk.Scrollbar(frame, command=self.listbox.yview)
        scroll.pack(side="right", fill="y")
        self.listbox.config(yscrollcommand=scroll.set)
        self.listbox.bind("<<ListboxSelect>>", lambda e: self._show_selected())

        right = tk.Frame(self, bg=BG)
        right.pack(side="left", fill="both", expand=True, padx=(8, 12), pady=12)
        card = tk.Frame(right, bg=OUTLINE)
        card.pack(fill="both", expand=True)
        inner = tk.Frame(card, bg="#050505")
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        self.preview = tk.Canvas(inner, bg="#050505", highlightthickness=0, bd=0, height=180)
        self.preview.pack(fill="x", padx=14, pady=(14, 6))
        self.preview.bind("<Configure>", lambda e: self._draw_preview())
        self.name_label = tk.Label(inner, text="Select a macro", bg="#050505", fg=TEXT, font=font(11, True))
        self.name_label.pack(anchor="w", padx=14)
        self.meta_label = tk.Label(inner, text="", bg="#050505", fg=MUTED, font=font(8))
        self.meta_label.pack(anchor="w", padx=14, pady=(1, 10))

        buttons = tk.Frame(inner, bg="#050505")
        buttons.pack(fill="x", padx=14, pady=(0, 14))
        self.load_btn = Pill(buttons, a, "Load", GREEN, GREEN_HOVER, GREEN_OUT, self._load,
                             height=34, bg="#050505")
        self.load_btn.pack(fill="x")
        self.delete_btn = Pill(buttons, a, "Delete Config", RED, "#e53935", "#5c0f0f", self._delete,
                               height=34, radius=12, bg="#050505")
        self.delete_btn.pack(fill="x", pady=(8, 0))
        self.load_btn.set_enabled(False)
        self.delete_btn.set_enabled(False)

    # ----- data -------------------------------------------------------------------
    def refresh(self, keep_index=None):
        self.listbox.delete(0, "end")
        for m in self.shell.macros:
            self.listbox.insert("end", m["name"])
        if keep_index is not None and 0 <= keep_index < len(self.shell.macros):
            self.listbox.selection_set(keep_index)
        self._show_selected()

    def show(self):
        self.refresh(keep_index=self.shell.active_index)

    def _selected(self):
        sel = self.listbox.curselection()
        return sel[0] if sel else None

    def _show_selected(self):
        idx = self._selected()
        self.load_btn.set_enabled(idx is not None)
        self.delete_btn.set_enabled(idx is not None)
        if idx is None:
            self.name_label.config(text="Select a macro")
            self.meta_label.config(text="")
        else:
            m = self.shell.macros[idx]
            self.name_label.config(text=m["name"])
            self.meta_label.config(text=f"{len(m['steps'])} steps  ·  saved {m.get('created', '')}")
        self._draw_preview()

    def _draw_preview(self):
        """Stock image: dark gradient with a simple target icon. Redrawn on selection/resize only."""
        c = self.preview
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        if w <= 2:
            return
        bands = 16
        for i in range(bands):
            shade = 10 + int(16 * i / bands)
            col = f"#{shade:02x}{shade:02x}{shade:02x}"
            c.create_rectangle(0, i * h / bands, w, (i + 1) * h / bands + 1, fill=col, outline=col)
        c.create_polygon(rounded_points(8, 8, w - 8, h - 8, 14), smooth=True, fill="", outline=OUTLINE)
        draw_icon(c, w / 2, h / 2, "main", "#5a5a5a", size=56)
        if self._selected() is None:
            c.create_text(w / 2, h - 18, text="No macro selected", fill=DIM, font=font(8))

    # ----- actions ------------------------------------------------------------------
    def _load(self):
        idx = self._selected()
        if idx is not None:
            self.shell.set_active(idx)
            self.shell.show_page("main")

    def _delete(self):
        idx = self._selected()
        if idx is not None:
            self.shell.delete_macro(idx)


HOTKEY_ROWS = [
    ("play", "Start hotkey", "Starts playing the loaded macro."),
    ("stop", "Stop hotkey", "Stops a macro that is playing."),
    ("record_stop", "Record hotkey", "Press to start recording, press again to stop."),
]


class SettingsPage(tk.Frame):
    def __init__(self, parent, shell):
        super().__init__(parent, bg=BG)
        self.shell = shell
        self.capturing = None   # action currently waiting for a key press
        self.buttons = {}

        box = tk.Frame(self, bg=BG)
        box.pack(fill="both", expand=True, padx=20, pady=16)
        tk.Label(box, text="Settings", bg=BG, fg=TEXT, font=font(13, True), anchor="w").pack(fill="x")
        tk.Label(box, text="Playback", bg=BG, fg=MUTED, font=font(9, True), anchor="w").pack(fill="x", pady=(12, 4))
        loop_row = tk.Frame(box, bg=BG)
        loop_row.pack(fill="x", pady=4)
        loop_text = tk.Frame(loop_row, bg=BG)
        loop_text.pack(side="left", fill="x", expand=True)
        tk.Label(loop_text, text="Macro Loop", bg=BG, fg=TEXT, font=font(10, True), anchor="w").pack(fill="x")
        tk.Label(loop_text, text="On: the macro repeats until you press Stop. Off: it plays once.",
                 bg=BG, fg=MUTED, font=font(8), anchor="w").pack(fill="x")
        self.loop_btn = Pill(loop_row, shell.animator, "", BTN_GREY, BTN_GREY_HOVER, BTN_GREY_OUT,
                             command=self.toggle_loop, height=32, bg=BG)
        self.loop_btn.config(width=130)
        self.loop_btn.pack(side="right")

        tk.Label(box, text="Hotkeys", bg=BG, fg=MUTED, font=font(9, True), anchor="w").pack(fill="x", pady=(12, 4))

        for action, label, hint in HOTKEY_ROWS:
            row = tk.Frame(box, bg=BG)
            row.pack(fill="x", pady=4)
            text = tk.Frame(row, bg=BG)
            text.pack(side="left", fill="x", expand=True)
            tk.Label(text, text=label, bg=BG, fg=TEXT, font=font(10, True), anchor="w").pack(fill="x")
            tk.Label(text, text=hint, bg=BG, fg=MUTED, font=font(8), anchor="w").pack(fill="x")
            btn = Pill(row, shell.animator, "", BTN_GREY, BTN_GREY_HOVER, BTN_GREY_OUT,
                       command=lambda a=action: self.start_capture(a), height=32, bg=BG)
            btn.config(width=130)
            btn.pack(side="right")
            self.buttons[action] = btn

        self.status = tk.Label(box, text="Click a hotkey, then press the new key. Esc cancels.",
                               bg=BG, fg=MUTED, font=font(8), anchor="w")
        self.status.pack(fill="x", pady=(14, 6))
        Pill(box, shell.animator, "Reset to defaults", BTN_GREY, BTN_GREY_HOVER, BTN_GREY_OUT,
             command=self.reset, height=32, bg=BG).pack(anchor="w", ipadx=12)

        self.bind("<KeyPress>", self._on_key)
        self.refresh()

    def toggle_loop(self):
        if self.shell.settings:
            self.shell.set_macro_loop(not self.shell.settings.get("macro_loop", False))
            self.refresh()

    def refresh(self):
        if self.shell.settings:
            on = self.shell.settings.get("macro_loop", False)
            self.loop_btn.set_text("Loop: On" if on else "Loop: Off")
        for action, btn in self.buttons.items():
            btn.set_text(self.shell.settings["hotkeys"][action].upper() if self.shell.settings else "-")

    def start_capture(self, action):
        self.capturing = action
        self.buttons[action].set_text("Press a key...")
        self.status.config(text="Press the new key (Esc cancels).", fg=TEXT)
        self.shell.pause_hotkeys()     # so pressing the old key doesn't trigger it while rebinding
        self.focus_set()

    def _finish_capture(self, message=None, error=False):
        self.capturing = None
        self.shell.resume_hotkeys()
        self.refresh()
        if message:
            self.status.config(text=message, fg="#ff8a80" if error else MUTED)

    def _on_key(self, event):
        if not self.capturing:
            return
        if event.keysym == "Escape":
            self._finish_capture("Cancelled.")
            return
        key = event.keysym.lower()
        if not (re.fullmatch(r"f([1-9]|1[0-2])", key) or re.fullmatch(r"[a-z0-9]", key)):
            self._finish_capture("Only F1-F12 and single letters or digits can be used.", error=True)
            return
        error = self.shell.set_hotkey(self.capturing, key)
        if error:
            self._finish_capture(error, error=True)
        else:
            self._finish_capture(f"Set to {key.upper()}.")

    def reset(self):
        if self.capturing:
            return
        self.shell.reset_hotkeys()
        self.refresh()
        self.status.config(text="Restored F4, F5 and F6.", fg=MUTED)
