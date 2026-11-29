"""Main window: sidebar + pages, hotkeys, record/play/save/load/delete, updates and unload."""

import os
import queue
import threading
import tkinter as tk
from collections import deque
from tkinter import messagebox

import updater
from engine import (DEFAULT_SETTINGS, ConfigError, Macro, load_macros, load_settings, new_macro,
                    save_macros, save_settings)
from pynput import keyboard as pk
from recorder import Recorder
from updater import DATA_DIR

from .anim import Animator
from .dialogs import ask_name
from .overlay import RecordOverlay
from .pages import ConfigsPage, MainPage, SettingsPage
from .theme import BG, BTN_GREY, BTN_GREY_HOVER, BTN_GREY_OUT, GREEN, GREEN_HOVER, GREEN_OUT, TEXT, font
from .widgets import Pill, Sidebar
from . import window_utils

TABS = [
    ("main", "Main", "main", "Record, play and stop macros. The activity log shows every input."),
    ("configs", "Macro Configs", "configs", "Browse saved macros, load one, or delete it."),
    ("settings", "Settings", "settings", "Coming in a future update."),
]
PAGE_CLASSES = {"main": MainPage, "configs": ConfigsPage, "settings": SettingsPage}
LOG_LIMIT = 400


class Shell:
    def __init__(self, root):
        self.root = root
        self.animator = Animator(root)
        self.queue = queue.Queue()
        self.log_lines = deque(maxlen=LOG_LIMIT)
        self.settings = None
        self.macros = []
        self.macros_path = None
        self.active_index = None
        self.player = None
        self.player_thread = None
        self.recorder = None
        self.overlay = None
        self.hotkeys = None
        self.pages = {}
        self.current = None

        root.title("Universal Tower Defence Macro")
        root.geometry("760x470")
        root.minsize(600, 380)
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.unload)

        body = tk.Frame(root, bg=BG)
        body.pack(fill="both", expand=True)
        self.sidebar = Sidebar(body, self.animator, TABS, on_select=self.show_page, on_exit=self.unload)
        self.sidebar.pack(side="left", fill="y")
        self.content = tk.Frame(body, bg=BG)
        self.content.pack(side="left", fill="both", expand=True)

        self.load_data()
        self.show_page("main")
        self.start_hotkeys()
        self.pump()

    # ----- thread hand-off -----------------------------------------------------
    def post(self, fn):
        """Run fn on the Tk thread. Safe to call from listener/worker threads."""
        self.queue.put(fn)

    def pump(self):
        try:
            while True:
                fn = self.queue.get_nowait()
                try:
                    fn()
                except Exception as exc:
                    self.log(f"Error: {exc}")
        except queue.Empty:
            pass
        self.root.after(40, self.pump)

    # ----- pages ----------------------------------------------------------------
    def show_page(self, key):
        if key not in PAGE_CLASSES:
            return
        if key not in self.pages:  # build lazily, first time only
            self.pages[key] = PAGE_CLASSES[key](self.content, self)
        for name, page in self.pages.items():
            if name != key:
                page.pack_forget()
        self.current = key
        page = self.pages[key]
        page.pack(fill="both", expand=True)
        self.sidebar.tabs.select(key)
        if key == "main":
            page.set_active(self.active_name())
            page.refresh_log()
        elif key == "configs":
            page.show()
        elif key == "settings":
            page.refresh()

    def active_name(self):
        if self.active_index is None or self.active_index >= len(self.macros):
            return None
        return self.macros[self.active_index]["name"]

    # ----- logging --------------------------------------------------------------
    def log(self, text):
        self.log_lines.append(text)
        page = self.pages.get("main")
        if page is not None and self.current == "main":
            page.append_log(text)

    def _log_from_thread(self, text):
        self.post(lambda: self.log(text))

    # ----- data -----------------------------------------------------------------
    def load_data(self):
        try:
            self.settings = load_settings(DATA_DIR / "config.json")
        except ConfigError as exc:
            self.settings = None
            self.log(f"Config error: {exc}")
            return
        self.macros_path = DATA_DIR / self.settings["macros_file"]
        try:
            self.macros, problems = load_macros(self.macros_path)
            for p in problems:
                self.log(p)
        except ConfigError as exc:
            self.macros = []
            self.log(f"Macro library error: {exc}")
        self.log(f"Loaded {len(self.macros)} saved macro(s).")

    def persist(self):
        try:
            save_macros(self.macros_path, self.macros)
        except OSError as exc:
            self.log(f"Could not save macros: {exc}")

    def _refresh_configs(self):
        page = self.pages.get("configs")
        if page is not None:
            page.refresh(keep_index=self.active_index)

    # ----- hotkeys -----------------------------------------------------------------
    def start_hotkeys(self):
        if not self.settings or self.hotkeys:
            return
        hk = self.settings["hotkeys"]

        def combo(name):
            return f"<{name}>" if len(name) > 1 else name

        self.hotkeys = pk.GlobalHotKeys({
            combo(hk["play"]): lambda: self.post(self.play),
            combo(hk["stop"]): lambda: self.post(self.stop_play),
            combo(hk["record_stop"]): lambda: self.post(self.toggle_record),
        })
        self.hotkeys.daemon = True
        self.hotkeys.start()

    def stop_hotkeys(self):
        if self.hotkeys:
            try:
                self.hotkeys.stop()
            except Exception:
                pass
            self.hotkeys = None

    def pause_hotkeys(self):
        self.stop_hotkeys()

    def resume_hotkeys(self):
        self.start_hotkeys()

    def _save_settings(self):
        try:
            save_settings(DATA_DIR / "config.json", self.settings)
        except OSError as exc:
            self.log(f"Could not save settings: {exc}")

    def set_hotkey(self, action, key):
        """Bind an action to a key. Returns an error message, or None on success."""
        hk = self.settings["hotkeys"]
        for other, value in hk.items():
            if other != action and value == key:
                names = {"play": "Start", "stop": "Stop", "record_stop": "Record"}
                return f"{key.upper()} is already the {names[other]} hotkey."
        hk[action] = key
        self._save_settings()
        self.stop_hotkeys()
        self.start_hotkeys()
        self.log(f"Hotkey set: {action.replace('_', ' ')} = {key.upper()}")
        return None

    def set_macro_loop(self, enabled):
        if not self.settings:
            return
        self.settings["macro_loop"] = bool(enabled)
        self._save_settings()
        self.log(f"Macro Loop {'on: macros repeat until Stop.' if enabled else 'off: macros play once.'}")

    def reset_hotkeys(self):
        self.settings["hotkeys"].update(DEFAULT_SETTINGS["hotkeys"])
        self._save_settings()
        self.stop_hotkeys()
        self.start_hotkeys()
        self.log("Hotkeys reset to F4, F5 and F6.")

    # ----- recording -------------------------------------------------------------------
    def toggle_record(self):
        if self.recorder:
            self.stop_recording()
        else:
            self.start_recording()

    def start_recording(self):
        if self.player_thread and self.player_thread.is_alive():
            self.log("Stop playback before recording.")
            return
        if not self.settings:
            self.log("Fix the config file first (see the log above).")
            return
        hk = self.settings["hotkeys"]
        self.overlay = RecordOverlay(self.root, self.animator,
                                     on_finish=lambda: self.post(self.stop_recording))
        self.recorder = Recorder(ignore_keys=[hk["play"], hk["stop"], hk["record_stop"]],
                                 on_event=self._log_from_thread,
                                 ignore_point=lambda x, y: self.overlay is not None and self.overlay.contains(x, y))
        self.overlay.start()
        self.recorder.start()
        if "main" in self.pages:
            self.pages["main"].set_recording(True)
        self.log(f"Recording started. Press {hk['record_stop'].upper()} or Finish to stop.")

    def stop_recording(self):
        """Finish a recording (F6 or the overlay's Finish button): name it, save it, load it."""
        if not self.recorder:
            return
        steps = self.recorder.stop()
        self.recorder = None
        if self.overlay is not None:
            self.overlay.close()
            self.overlay = None
        if "main" in self.pages:
            self.pages["main"].set_recording(False)
        if not steps:
            self.log("Nothing was recorded.")
            self._install_when_idle()
            return
        name = ask_name(self.root, self.animator, "Name your macro",
                        f"{len(steps)} steps recorded. Give it a name:",
                        default=f"Macro {len(self.macros) + 1}")
        if not name:
            self.log("Recording discarded (no name given).")
            return
        self.macros.append(new_macro(name, steps))
        self.active_index = len(self.macros) - 1  # reload: the new macro becomes the active one
        self.persist()
        self._refresh_configs()
        if "main" in self.pages:
            self.pages["main"].set_active(self.active_name())
        self.log(f"Saved and loaded '{name}' ({len(steps)} steps).")

    # ----- playback -------------------------------------------------------------------
    def play(self):
        if self.recorder or (self.player_thread and self.player_thread.is_alive()):
            return
        if self.active_index is None:
            self.log("No macro loaded. Use Load, or pick one in Macro Configs.")
            return
        if not self.settings:
            self.log("Fix the config file first (see the log above).")
            return
        # Minimise first, and only focus Roblox once the minimise has finished. Otherwise Windows
        # can hand focus back to the next window in the stack and Roblox drops into the background.
        self.root.iconify()
        self.root.after(350, self._focus_game_then_start)

    def _focus_game_then_start(self):
        hwnd = window_utils.find_roblox_window()
        if hwnd is None:
            self.log("Roblox window not found; playing on whatever is in front.")
        elif window_utils.bring_to_front(hwnd):
            self.log("Roblox is in front.")
        else:
            self.log("Could not bring Roblox to the front. Playback cancelled so inputs don't go to the desktop.")
            self.root.deiconify()
            return
        self._start_player()

    def _start_player(self):
        macro = self.macros[self.active_index]
        self.player = Macro(macro["steps"], DATA_DIR, log=self._log_from_thread,
                            loops=0 if self.settings.get("macro_loop") else 1, loop_delay=self.settings["loop_delay"])
        self.player_thread = threading.Thread(target=self._play_worker, daemon=True)
        self.player_thread.start()
        if "main" in self.pages:
            self.pages["main"].set_playing(True)

    def _play_worker(self):
        try:
            self.player.run()
        except Exception:
            pass  # already logged by Macro.run
        finally:
            self.post(self._on_play_done)

    def _on_play_done(self):
        if "main" in self.pages:
            self.pages["main"].set_playing(False)
        self._install_when_idle()

    def stop_play(self):
        if self.player:
            self.player.stop()

    # ----- library actions --------------------------------------------------------------
    def set_active(self, index):
        self.active_index = index
        if "main" in self.pages:
            self.pages["main"].set_active(self.active_name())
        self.log(f"Loaded '{self.active_name()}'.")

    def load_dialog(self):
        if not self.macros:
            self.log("No saved macros yet. Record and Save one first.")
            return
        top = tk.Toplevel(self.root)
        top.title("Load macro")
        top.configure(bg=BG)
        top.geometry("300x360")
        top.transient(self.root)
        lb = tk.Listbox(top, bg="#050505", fg=TEXT, selectbackground="#262626", relief="flat",
                        highlightthickness=0, font=font(10), activestyle="none")
        lb.pack(fill="both", expand=True, padx=12, pady=12)
        for m in self.macros:
            lb.insert("end", m["name"])

        def choose():
            sel = lb.curselection()
            if sel:
                self.set_active(sel[0])
                top.destroy()

        Pill(top, self.animator, "Load", GREEN, GREEN_HOVER, GREEN_OUT, choose, height=40,
             bg=BG).pack(fill="x", padx=12, pady=(0, 12))

    def delete_active(self):
        if self.active_index is None:
            self.log("No macro loaded to delete.")
            return
        self.delete_macro(self.active_index)

    def delete_macro(self, index):
        name = self.macros[index]["name"]
        if not messagebox.askyesno("Delete macro", f"Delete '{name}'?"):
            return
        del self.macros[index]
        if self.active_index == index:
            self.active_index = None
        elif self.active_index is not None and self.active_index > index:
            self.active_index -= 1
        self.persist()
        self._refresh_configs()
        if "main" in self.pages:
            self.pages["main"].set_active(self.active_name())
        self.log(f"Deleted '{name}'.")

    # ----- updates ---------------------------------------------------------------------
    UPDATE_CHECK_MS = 30 * 60 * 1000   # check for a new GitHub release every 30 minutes

    def check_updates(self):
        try:
            self._update_info = updater.load_info()
        except (OSError, ValueError):
            return
        if not self._update_info.get("update_url"):
            return
        self._pending_update = None
        self._installing = False
        self.root.after(10_000, self._update_tick)   # first check shortly after start

    def _update_tick(self):
        threading.Thread(target=self._update_worker, daemon=True).start()
        self.root.after(self.UPDATE_CHECK_MS, self._update_tick)

    def _update_worker(self):
        info = self._update_info
        try:
            manifest = updater.check_for_update(info["version"], info["update_url"])
        except Exception as exc:
            self._log_from_thread(f"Update check failed: {exc}")
            return
        if manifest:
            self.post(lambda: self._on_update_found(manifest))

    def _on_update_found(self, manifest):
        if self._installing:
            return
        self._pending_update = manifest
        self.log(f"Update {manifest['version']} found.")
        self._install_when_idle()

    def _is_busy(self):
        return bool(self.recorder) or bool(self.player_thread and self.player_thread.is_alive())

    def _install_when_idle(self):
        """Install automatically, but never while a recording or a macro is running."""
        if not self._pending_update or self._installing:
            return
        if self._is_busy():
            self.log("Update will install after the current recording or macro finishes.")
            return
        manifest, self._pending_update = self._pending_update, None
        self._installing = True
        self.log(f"Installing version {manifest['version']}...")
        threading.Thread(target=self._install_worker, args=(manifest,), daemon=True).start()

    def _install_worker(self, manifest):
        try:
            path = updater.download(manifest, log=self._log_from_thread)
            restart = updater.apply_update(path, log=self._log_from_thread)
        except Exception as exc:
            self._log_from_thread(f"Update failed: {exc}")
            self._installing = False
            return
        if restart:
            self.post(self.unload)  # the installer closes and relaunches the app

    # ----- unload ------------------------------------------------------------------------
    def unload(self):
        """Stop everything, release hooks and close the process completely."""
        self.stop_play()
        if self.recorder:
            self.recorder.stop()
            self.recorder = None
        if self.hotkeys:
            try:
                self.hotkeys.stop()
            except Exception:
                pass
        try:
            self.root.destroy()
        finally:
            os._exit(0)


def run():
    updater.ensure_data_dir()
    root = tk.Tk()
    shell = Shell(root)
    shell.check_updates()
    root.mainloop()
