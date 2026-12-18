"""Theme: design sizes, colors, fonts and the UI scale (sharp HiDPI rendering).

Every size in this package is written in DESIGN pixels (the look at 100 %
display scaling). S(v) converts a design size to real screen pixels.

Why: on Windows with 125 % / 150 % display scaling, a DPI-unaware window is
drawn small and then stretched by Windows, which blurs text and shapes. The
app makes itself DPI-aware instead and draws everything S(...) times larger,
at the native resolution of the screen.
"""

from __future__ import annotations

import sys

import pygame

_scale = 1.0


def S(v: float) -> int:
    """Design pixels -> screen pixels."""
    return round(v * _scale)


def set_scale(value: float) -> None:
    global _scale
    _scale = value


def get_scale() -> float:
    return _scale


def enable_hidpi() -> float:
    """Make the process DPI-aware (Windows) and return the system scale (1.0, 1.25, 1.5…)."""
    if sys.platform != "win32":
        return 1.0
    try:
        import ctypes

        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor aware
        except (AttributeError, OSError):
            ctypes.windll.user32.SetProcessDPIAware()
        try:
            dpi = ctypes.windll.user32.GetDpiForSystem()
        except AttributeError:  # before Windows 10
            hdc = ctypes.windll.user32.GetDC(0)
            dpi = ctypes.windll.gdi32.GetDeviceCaps(hdc, 88)  # LOGPIXELSX
            ctypes.windll.user32.ReleaseDC(0, hdc)
        return max(1.0, dpi / 96)
    except Exception:  # never fail to start because of DPI detection
        return 1.0


# ------------------------------------------------------------- design sizes
DEFAULT_SIZE = (1240, 760)
MIN_SIZE = (1100, 690)
MARGIN = 16
GAP = 14
HEADER_H = 58
FOOTER_H = 172
SIDE_W = 280
KEY_H = 36
KEY_MIN_W = 42
KEY_ARROW_W = 52
KEY_CELL_W = 76
KEY_ROW_H = 64
ZONE_W = 5 * KEY_CELL_W + 24
ROW_H = 26
ITEM_H = 29
LEGEND_H = 30
MAX_TILE = 72
FPS = 60

# -------------------------------------------------------------------- colors
# Warm light theme: cream page and cards, coffee-brown frames, dark brown text.
BG = (236, 225, 204)  # page: cream
CARD = (250, 244, 231)  # cards: light cream
CARD_EDGE = (139, 98, 64)  # card frame: coffee brown
CARD_EDGE_W = 2  # frame width (design px)
BOARD_BG = (229, 214, 188)  # well around the board
DIVIDER = (217, 198, 168)
TEXT = (58, 40, 28)  # dark brown
MUTED = (112, 88, 66)
DIM = (156, 132, 106)
ACCENT = (160, 92, 40)  # caramel
OK = (52, 132, 84)
WARN = (190, 120, 16)
BAD = (190, 58, 46)
REPLAY_C = (118, 78, 168)
LIVE_C = (214, 92, 36)
BAR_BG = (228, 214, 190)
SELECT_BG = (238, 222, 194)  # selected item background
SELECT_BG_WEAK = (243, 233, 214)  # selected item of the panel without focus
FIELD_BG = (255, 252, 245)
FIELD_EDGE = (196, 168, 132)
STEP_BG = (232, 214, 186)  # stepper buttons in the menu
STEP_HOVER = (218, 194, 158)

# Solver identity: one fixed color AND one marker shape per solver, used on every
# screen (SOLVER card, charts, compare panel). Categorical palette in a fixed
# order, validated on the cream card and on white (worst adjacent color-blind
# distance dE 11.8). Its contrast with the background is below 3:1, so a color
# never travels alone: markers, direct labels and a table view go with it, and
# text is always drawn in the text colors, never in a series color.
SOLVER_COLORS = {
    "bfs": (0x25, 0x7D, 0xE0),  # blue
    "astar_manhattan": (0xF4, 0x72, 0x30),  # orange
    "astar_matching": (0x00, 0xB8, 0x94),  # aqua
    "astar_pruning": (0xF2, 0xA6, 0x00),  # yellow
    "astar_walk": (0xEE, 0x7F, 0xAC),  # magenta (5th slot, palette re-validated with five colors)
}
SOLVER_MARKERS = {"bfs": "circle", "astar_manhattan": "square", "astar_matching": "triangle", "astar_pruning": "diamond",
                  "astar_walk": "star"}
SOLVER_SHORT = {"bfs": "BFS", "astar_manhattan": "Manhattan", "astar_matching": "Matching", "astar_pruning": "Pruning",
                "astar_walk": "Walk"}
GRID = (232, 220, 199)  # hairline chart grid
AXIS = (190, 164, 132)  # chart baseline, crosshair
SCRIM = (52, 34, 20, 150)  # behind a pop-up panel

HEAT_LOW = (255, 224, 120)
HEAT_HIGH = (226, 56, 48)
HEAT_TEXT = (90, 30, 24)
GOAL = (52, 168, 120)  # goal node accent (home screen search tree icon)

# Pixel-art keycaps (warm: cream face, coffee outline)
PX_OUTLINE = (72, 50, 34)
PX_FACE = (250, 245, 234)
PX_FACE_HOVER = (255, 252, 244)
PX_FACE_PRESSED = (242, 210, 160)
PX_FACE_OFF = (214, 202, 184)
PX_LIGHT = (255, 255, 252)
PX_SIDE = (186, 152, 114)
PX_SIDE_PRESSED = (190, 128, 66)
PX_TEXT = (58, 40, 28)
PX_TEXT_PRESSED = (122, 64, 18)
PX_LED = (60, 170, 100)

UI_FONTS = "segoeui,helveticaneue,helvetica,arial,dejavusans"
MONO_FONTS = "consolas,menlo,dejavusansmono,monospace"
PIXEL_FONTS = "lucidaconsole,consolas,menlo,dejavusansmono,monospace"


def keycap_pixel() -> int:
    """Size of one 'pixel' of the pixel-art keycaps, in screen pixels."""
    return max(2, round(2 * _scale))


class Fonts:
    """All fonts, created for the current scale."""

    def __init__(self) -> None:
        f = pygame.font.SysFont
        self.title = f(UI_FONTS, S(26), bold=True)
        self.big = f(UI_FONTS, S(34), bold=True)
        self.head = f(UI_FONTS, S(19), bold=True)
        self.body = f(UI_FONTS, S(16))
        self.body_b = f(UI_FONTS, S(16), bold=True)
        self.small = f(UI_FONTS, S(13))
        self.caps = f(UI_FONTS, S(12), bold=True)
        self.mono = f(MONO_FONTS, S(15))
        self.mono_b = f(MONO_FONTS, S(18), bold=True)
        self.tiny = f(UI_FONTS, S(11), bold=True)
        # keycap legends are drawn on the low-resolution keycap canvas
        self.pixel = f(PIXEL_FONTS, max(8, round(10 * _scale * 2 / keycap_pixel())))
