"""Records keyboard, mouse buttons, scrolling and mouse movement as macro steps (pynput).

Mouse movement is stored as RELATIVE deltas, so camera movement in games with a locked
cursor (hold right-click and move) replays correctly. Movement is sampled at up to 60/s
without losing any distance: pending deltas are carried into the next sample.
"""

import threading
import time

from pynput import keyboard as pk
from pynput import mouse as pm

MIN_GAP = 0.005          # gaps shorter than this are not stored as waits
MOVE_INTERVAL = 1 / 60   # movement is flushed at most this often
LOG_MOVE_INTERVAL = 0.5  # the log shows aggregated movement at most this often


def _key_info(key):
    """Return (name, vk) for a pynput key, or (None, None) if it should be ignored."""
    vk = getattr(key, "vk", None)
    if vk is None and getattr(key, "value", None) is not None:
        vk = getattr(key.value, "vk", None)
    char = getattr(key, "char", None)
    if char and char.isprintable():
        return char, vk
    name = getattr(key, "name", None)  # e.g. 'ctrl_l', 'enter', 'f6'
    if name:
        return name, vk
    if vk is not None:
        return f"vk{vk}", vk
    return None, None


class Recorder:
    def __init__(self, ignore_keys=(), on_event=None, ignore_point=None):
        self.ignore_keys = {k.lower() for k in ignore_keys}  # e.g. the hotkeys
        self.on_event = on_event or (lambda text: None)
        self.ignore_point = ignore_point  # callable(x, y) -> True for clicks to skip (the overlay)
        self.steps = []
        self.running = False
        self._lock = threading.Lock()
        self._last_time = 0.0
        self._last_abs = None
        self._pending = [0, 0]
        self._last_flush = 0.0
        self._last_log = 0.0
        self._mouse_listener = None
        self._key_listener = None

    # ----- control -------------------------------------------------------------
    def start(self):
        self.steps = []
        self._last_time = time.monotonic()
        self._last_abs = None
        self._pending = [0, 0]
        self.running = True
        self._mouse_listener = pm.Listener(on_move=self._on_move, on_click=self._on_click,
                                           on_scroll=self._on_scroll)
        self._key_listener = pk.Listener(on_press=self._on_press, on_release=self._on_release)
        self._mouse_listener.start()
        self._key_listener.start()

    def stop(self):
        """Stop listening and return the recorded steps (pending movement and trailing waits flushed/removed)."""
        with self._lock:
            self._flush_move()
        self.running = False
        for listener in (self._mouse_listener, self._key_listener):
            if listener:
                listener.stop()
        with self._lock:
            steps = list(self.steps)
        while steps and steps[-1]["type"] == "wait":
            steps.pop()
        return steps

    # ----- internals (call with self._lock held) ------------------------------------
    def _add(self, step):
        now = time.monotonic()
        gap = now - self._last_time
        self._last_time = now
        if gap >= MIN_GAP and self.steps:
            self.steps.append({"type": "wait", "seconds": round(gap, 3)})
        self.steps.append(step)

    def _flush_move(self):
        dx, dy = self._pending
        if dx or dy:
            self._add({"type": "mouse_move", "dx": int(dx), "dy": int(dy)})
        self._pending = [0, 0]

    def _log(self, text):
        self.on_event(text)

    # ----- mouse ------------------------------------------------------------------
    def _on_move(self, x, y):
        if not self.running:
            return
        with self._lock:
            if self._last_abs is not None:
                self._pending[0] += x - self._last_abs[0]
                self._pending[1] += y - self._last_abs[1]
            self._last_abs = (x, y)
            now = time.monotonic()
            if now - self._last_flush >= MOVE_INTERVAL:
                self._last_flush = now
                if self._pending != [0, 0]:
                    dx, dy = self._pending
                    self._flush_move()
                    if now - self._last_log >= LOG_MOVE_INTERVAL:
                        self._last_log = now
                        self._log(f"Mouse moved ({dx:+d}, {dy:+d})")

    def _on_click(self, x, y, button, pressed):
        if not self.running or button.name not in ("left", "right", "middle"):
            return
        if self.ignore_point and self.ignore_point(x, y):
            return  # clicks on the recording overlay are not part of the macro
        with self._lock:
            self._flush_move()
            kind = "mouse_down" if pressed else "mouse_up"
            self._add({"type": kind, "x": int(x), "y": int(y), "button": button.name})
        self._log(f"Mouse {button.name} {'down' if pressed else 'up'} at {int(x)}, {int(y)}")

    def _on_scroll(self, x, y, dx, dy):
        if not self.running or not dy:
            return
        with self._lock:
            self._flush_move()
            self._add({"type": "scroll", "dy": int(dy)})
        self._log(f"Scroll {'up' if dy > 0 else 'down'}")

    # ----- keyboard -------------------------------------------------------------------
    def _on_press(self, key):
        self._key_event(key, pressed=True)

    def _on_release(self, key):
        self._key_event(key, pressed=False)

    def _key_event(self, key, pressed):
        if not self.running:
            return
        name, vk = _key_info(key)
        if not name or name.lower() in self.ignore_keys:
            return
        with self._lock:
            self._flush_move()
            step = {"type": "key_down" if pressed else "key_up", "key": name}
            if vk is not None:
                step["vk"] = int(vk)
            self._add(step)
        self._log(f"Key {name} {'pressed' if pressed else 'released'}")
