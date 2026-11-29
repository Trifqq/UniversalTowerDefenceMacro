"""Macro engine: validates, loads/saves the macro library, and replays steps. No GUI here.

A macro is {"name": str, "created": str, "steps": [...]}. Step types:

  mouse_move {dx, dy}                 relative movement (works with locked cursors, e.g. camera)
  mouse_down {x, y, button}           press at a screen position   (button: left/right/middle)
  mouse_up   {x, y, button}           release at a screen position
  scroll     {dy}                     wheel (positive = up)
  key_down   {key, vk}                press (key = char or pynput key name; vk = fallback code)
  key_up     {key, vk}                release
  wait       {seconds}                pause

  Older/hand-written types still work: click {x,y,button,clicks}, key {key,presses},
  hotkey {keys}, text {text}, image {image,confidence,timeout,click,if_missing}.

Files (in the saved-data folder):
  config.json  - hotkeys, loops, loop delay, macros file name
  macros.json  - {"macros": [ ... ]}
"""

import json
import time
from datetime import datetime
from pathlib import Path

from pynput import keyboard as pk
from pynput import mouse as pm

DEFAULT_SETTINGS = {
    "hotkeys": {"play": "f4", "stop": "f5", "record_stop": "f6"},
    "macro_loop": False,     # True = repeat until Stop is pressed, False = play once
    "loop_delay": 0.5,       # seconds between loops
    "macros_file": "macros.json",
}

STEP_TYPES = {"mouse_move", "mouse_down", "mouse_up", "scroll", "key_down", "key_up", "wait",
              "click", "key", "hotkey", "text", "image"}
BUTTONS = {"left", "right", "middle"}

# Games read the cursor a frame or two after it moves, so a press right after a move can land
# at the old spot or be ignored. Settle after positioning, and hold each press briefly.
SETTLE_S = 0.04
MIN_HOLD_S = 0.04


class MacroStopped(Exception):
    """Raised internally when a stop is requested."""


class ConfigError(ValueError):
    pass


# ----- validation -------------------------------------------------------------
def validate_step(step, where="step"):
    if not isinstance(step, dict):
        raise ConfigError(f"{where}: must be an object")
    kind = step.get("type")
    if kind not in STEP_TYPES:
        raise ConfigError(f"{where}: unknown step type {kind!r}")
    need = {
        "mouse_move": (("dx", "dy"),),
        "mouse_down": (("x", "y"),),
        "mouse_up": (("x", "y"),),
        "scroll": (("dy",),),
        "key_down": (("key",),),
        "key_up": (("key",),),
        "wait": (("seconds",),),
        "click": (("x", "y"),),
        "key": (("key",),),
        "hotkey": (("keys",),),
        "text": (("text",),),
        "image": (("image",),),
    }[kind]
    for group in need:
        if not all(k in step for k in group):
            raise ConfigError(f"{where}: {kind} needs {' and '.join(group)}")
    if kind == "image" and step.get("if_missing", "skip") not in ("skip", "stop", "fail"):
        raise ConfigError(f"{where}: if_missing must be skip, stop or fail")


# ----- settings and library ----------------------------------------------------
def load_settings(path):
    path = Path(path)
    settings = json.loads(json.dumps(DEFAULT_SETTINGS))
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ConfigError(f"invalid JSON in {path.name}: {exc}") from exc
        if not isinstance(data, dict):
            raise ConfigError("config.json root must be a JSON object")
        for key, value in data.items():
            if key == "hotkeys" and isinstance(value, dict):
                settings["hotkeys"].update(value)
            else:
                settings[key] = value
    return settings


def save_settings(path, settings):
    tmp = Path(str(path) + ".tmp")
    tmp.write_text(json.dumps(settings, indent=2), encoding="utf-8")
    tmp.replace(path)


def load_macros(path):
    """Return (macros, problems). Invalid macros are skipped and reported, not fatal."""
    path = Path(path)
    if not path.exists():
        return [], []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"invalid JSON in {path.name}: {exc}") from exc
    macros, problems = [], []
    for i, item in enumerate(data.get("macros", []), 1):
        try:
            name, steps = item["name"], item["steps"]
            if not isinstance(steps, list):
                raise ConfigError("steps must be a list")
            for j, step in enumerate(steps, 1):
                validate_step(step, f"step {j}")
            macros.append({"name": name, "created": item.get("created", ""), "steps": steps})
        except (KeyError, ConfigError) as exc:
            problems.append(f"macro #{i} skipped: {exc}")
    return macros, problems


def save_macros(path, macros):
    tmp = Path(str(path) + ".tmp")
    tmp.write_text(json.dumps({"macros": macros}, indent=2), encoding="utf-8")
    tmp.replace(path)  # atomic replace: a crash can't corrupt the library


def new_macro(name, steps):
    return {"name": name, "created": datetime.now().strftime("%Y-%m-%d %H:%M"), "steps": steps}


# ----- key helpers -----------------------------------------------------------------
def resolve_key(name, vk=None):
    """Turn a stored key name (+ optional virtual-key code) into a pynput key object."""
    if len(name) == 1:
        return name
    if hasattr(pk.Key, name):
        return pk.Key[name]
    if vk is not None:
        return pk.KeyCode.from_vk(int(vk))
    raise ConfigError(f"cannot replay key {name!r}")


# ----- runner ---------------------------------------------------------------------
class Macro:
    """Replays one macro. Call run() in a worker thread; stop() from any thread."""

    def __init__(self, steps, base_dir, log=print, loops=1, loop_delay=0.0):
        self.steps = steps
        self.base_dir = Path(base_dir)
        self.log = log
        self.loops = int(loops)
        self.loop_delay = float(loop_delay)
        self._stop = False
        self._mouse = pm.Controller()
        self._keys = pk.Controller()
        self._held_keys = []  # keys currently held by playback, released on stop

    def stop(self):
        self._stop = True

    def _check(self):
        if self._stop:
            raise MacroStopped()
        if self._mouse.position == (0, 0):  # failsafe: cursor pushed into the top-left corner
            raise MacroStopped("failsafe")

    def _sleep(self, seconds):
        end = time.monotonic() + seconds
        while True:
            self._check()
            remaining = end - time.monotonic()
            if remaining <= 0:
                return
            time.sleep(min(0.02, remaining))

    def run(self):
        count = 0
        self.log(f"Playing ({'until stopped' if self.loops == 0 else f'{self.loops} loop(s)'})")
        try:
            while self.loops == 0 or count < self.loops:
                count += 1
                self.log(f"Loop {count}")
                for i, step in enumerate(self.steps, 1):
                    self._check()
                    self._run_step(step, i)
                if self.loop_delay and (self.loops == 0 or count < self.loops):
                    self._sleep(self.loop_delay)
            self.log("Finished.")
        except MacroStopped as exc:
            self.log("Stopped (failsafe: cursor in corner)." if str(exc) == "failsafe" else "Stopped.")
        except Exception as exc:
            self.log(f"Error: {exc}")
            raise
        finally:
            self._release_all()

    def _release_all(self):
        """Never leave keys or buttons stuck down after a stop."""
        for key in reversed(self._held_keys):
            try:
                self._keys.release(key)
            except Exception:
                pass
        self._held_keys = []
        for button in BUTTONS:
            try:
                self._mouse.release(pm.Button[button])
            except Exception:
                pass

    def _run_step(self, step, index):
        kind = step["type"]
        m, k = self._mouse, self._keys
        if kind == "wait":
            self._sleep(float(step["seconds"]))
        elif kind == "mouse_move":
            if "dx" in step:
                m.move(int(step["dx"]), int(step["dy"]))
            else:
                m.position = (int(step["x"]), int(step["y"]))
        elif kind == "mouse_down":
            m.position = (int(step["x"]), int(step["y"]))  # go to the recorded spot first
            self._sleep(SETTLE_S)
            m.press(pm.Button[step.get("button", "left")])
            self._sleep(MIN_HOLD_S)
        elif kind == "mouse_up":
            m.position = (int(step["x"]), int(step["y"]))
            self._sleep(SETTLE_S)
            m.release(pm.Button[step.get("button", "left")])
        elif kind == "scroll":
            m.scroll(0, int(step["dy"]))
        elif kind == "key_down":
            key = resolve_key(step["key"], step.get("vk"))
            k.press(key)
            self._held_keys.append(key)
        elif kind == "key_up":
            key = resolve_key(step["key"], step.get("vk"))
            k.release(key)
            if key in self._held_keys:
                self._held_keys.remove(key)
        elif kind == "click":
            m.position = (int(step["x"]), int(step["y"]))
            self._sleep(SETTLE_S)
            m.click(pm.Button[step.get("button", "left")], int(step.get("clicks", 1)))
            self._sleep(MIN_HOLD_S)
        elif kind == "key":
            for _ in range(int(step.get("presses", 1))):
                k.press(resolve_key(step["key"]))
                k.release(resolve_key(step["key"]))
        elif kind == "hotkey":
            keys = [resolve_key(x) for x in step["keys"]]
            for key in keys:
                k.press(key)
            for key in reversed(keys):
                k.release(key)
        elif kind == "text":
            interval = float(step.get("interval", 0.02))
            for ch in step["text"]:
                k.press(ch)
                k.release(ch)
                self._sleep(interval)
        elif kind == "image":
            self._run_image_step(step, index)

    def _run_image_step(self, step, index):
        import pyautogui  # imported only when an image step exists (saves memory otherwise)

        template = self.base_dir / step["image"]
        confidence = float(step.get("confidence", 0.9))
        deadline = time.monotonic() + float(step.get("timeout", 5))
        location = None
        if not template.exists():
            self.log(f"step {index}: template file missing: {template}")
            deadline = 0
        while template.exists():
            self._check()
            try:
                location = pyautogui.locateCenterOnScreen(
                    str(template), confidence=confidence, grayscale=True)
            except pyautogui.ImageNotFoundException:
                location = None
            if location or time.monotonic() >= deadline:
                break
            self._sleep(0.2)

        if location is None:
            action = step.get("if_missing", "skip")
            msg = f"step {index}: image {step['image']} not found"
            if action == "stop":
                self.log(msg + " - stopping")
                raise MacroStopped()
            if action == "fail":
                raise RuntimeError(msg)
            self.log(msg + " - skipping")
            return
        if step.get("click", True):
            self._mouse.position = (int(location.x), int(location.y))
            self._mouse.click(pm.Button.left, 1)
        self.log(f"step {index}: found {step['image']} at {location.x},{location.y}")
