"""Colours, fonts and drawing helpers shared by the GUI."""

BG = "#070707"            # window background
SIDEBAR = "#000000"       # sidebar background
OUTLINE = "#3a3a3a"       # grey outlines
OUTLINE_SOFT = "#1f1f1f"
TEXT = "#e8e8e8"
MUTED = "#8a8a8a"
DIM = "#4d4d4d"

BTN_GREY = "#1d1d1d"
BTN_GREY_HOVER = "#2a2a2a"
BTN_GREY_OUT = "#3d3d3d"

RED = "#b71c1c"
RED_HOVER = "#e53935"
RED_OUT = "#5c0f0f"      # darker red outline

GREEN = "#1b5e20"
GREEN_HOVER = "#2e7d32"
GREEN_OUT = "#0f3812"

BLUE = "#0d3b66"
BLUE_HOVER = "#1565c0"
BLUE_OUT = "#082340"

FONT = "Segoe UI"


def font(size, bold=False):
    return (FONT, int(size), "bold" if bold else "normal")


def hex_to_rgb(color):
    color = color.lstrip("#")
    return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))


def rgb_to_hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(round(c)))) for c in rgb)


def lerp_color(a, b, t):
    ra, rb = hex_to_rgb(a), hex_to_rgb(b)
    return rgb_to_hex(tuple(x + (y - x) * t for x, y in zip(ra, rb)))


def rounded_points(x1, y1, x2, y2, r):
    """Points for a smooth rounded rectangle, for Canvas.create_polygon(..., smooth=True)."""
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    return [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]
