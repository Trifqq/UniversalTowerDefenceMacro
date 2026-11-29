"""A tiny tween driver. It only schedules frames while at least one tween is running,
so an idle window uses no animation CPU at all."""

import time

FRAME_MS = 16  # ~60 fps while animating


def ease_out_cubic(t):
    return 1 - (1 - t) ** 3


def ease_in_out(t):
    return 3 * t * t - 2 * t * t * t


class Animator:
    def __init__(self, root):
        self.root = root
        self._tweens = {}   # key -> [start, duration, on_update, on_done, ease]
        self._job = None

    def add(self, key, duration_ms, on_update, on_done=None, ease=ease_out_cubic):
        """Animate from 0 to 1 over duration_ms, calling on_update(eased_value).
        Starting a tween with an existing key replaces the old one."""
        self._tweens[key] = [time.monotonic(), max(duration_ms, 1) / 1000.0, on_update, on_done, ease]
        if self._job is None:
            self._job = self.root.after(FRAME_MS, self._tick)

    def cancel(self, key):
        self._tweens.pop(key, None)

    def _tick(self):
        self._job = None
        now = time.monotonic()
        finished = []
        for key, (start, dur, update, done, ease) in list(self._tweens.items()):
            t = min(1.0, (now - start) / dur)
            try:
                update(ease(t))
            except Exception:
                finished.append(key)  # widget gone; drop the tween
                continue
            if t >= 1.0:
                finished.append(key)
                if done:
                    done()
        for key in finished:
            self._tweens.pop(key, None)
        if self._tweens:
            self._job = self.root.after(FRAME_MS, self._tick)
