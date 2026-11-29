"""Find and bring a window (the Roblox game) to the front on Windows."""

import ctypes
import time
from ctypes import wintypes

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_SW_RESTORE = 9
_EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


def _title(hwnd):
    length = _user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    _user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def find_roblox_window():
    """Return the handle of the visible Roblox window, preferring an exact 'Roblox' title."""
    exact, partial = [], []

    def callback(hwnd, _lparam):
        if _user32.IsWindowVisible(hwnd):
            title = _title(hwnd).strip()
            if title == "Roblox":
                exact.append(hwnd)
            elif "roblox" in title.lower():
                partial.append(hwnd)
        return True

    _user32.EnumWindows(_EnumProc(callback), 0)
    matches = exact or partial
    return matches[0] if matches else None


def _force_foreground(hwnd):
    """Make hwnd the foreground window. Attaching our input thread to the current foreground
    thread is what lets Windows accept SetForegroundWindow from a background process."""
    fg = _user32.GetForegroundWindow()
    fg_thread = _user32.GetWindowThreadProcessId(fg, None) if fg else 0
    this_thread = _kernel32.GetCurrentThreadId()
    attached = False
    if fg_thread and fg_thread != this_thread:
        attached = bool(_user32.AttachThreadInput(this_thread, fg_thread, True))
    try:
        # Only restore if minimised. SW_RESTORE on a maximised window shrinks it to its normal size.
        if _user32.IsIconic(hwnd):
            _user32.ShowWindow(hwnd, _SW_RESTORE)
        _user32.BringWindowToTop(hwnd)
        _user32.SetForegroundWindow(hwnd)
    finally:
        if attached:
            _user32.AttachThreadInput(this_thread, fg_thread, False)


def bring_to_front(hwnd, attempts=6):
    """Restore and focus the window. Returns True only once Windows confirms it is in front."""
    for _ in range(attempts):
        _force_foreground(hwnd)
        time.sleep(0.12)
        if _user32.GetForegroundWindow() == hwnd:
            return True
    return False
