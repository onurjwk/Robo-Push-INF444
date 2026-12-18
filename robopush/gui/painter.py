"""Drawing toolkit shared by the menu and the game screen.

  - text helpers (fit, wrap), cards, rows, bars
  - pixel-art keycaps: drawn on a low-resolution canvas, scaled up with
    nearest-neighbour so they stay crisp pixel art at any UI scale
  - the board renderer: loads editable 16x16 pixel-art PNG sprites from
    `robopush/assets/sprites/` and scales them with nearest-neighbour
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pygame

from ..game import Direction
from ..level import Level, Pos, State
from .theme import (
    ACCENT,
    BAR_BG,
    BG,
    BOARD_BG,
    CARD,
    CARD_EDGE,
    CARD_EDGE_W,
    DIM,
    DIVIDER,
    FIELD_EDGE,
    HEAT_HIGH,
    HEAT_LOW,
    HEAT_TEXT,
    KEY_ARROW_W,
    KEY_CELL_W,
    KEY_H,
    KEY_MIN_W,
    KEY_ROW_H,
    MUTED,
    PX_FACE,
    PX_FACE_HOVER,
    PX_FACE_OFF,
    PX_FACE_PRESSED,
    PX_LED,
    PX_LIGHT,
    PX_OUTLINE,
    PX_SIDE,
    PX_SIDE_PRESSED,
    PX_TEXT,
    PX_TEXT_PRESSED,
    ROW_H,
    SCRIM,
    SELECT_BG,
    SELECT_BG_WEAK,
    STEP_HOVER,
    TEXT,
    WARN,
    Fonts,
    S,
    keycap_pixel,
)

PRESS_MS = 150
SPRITES_DIR = Path(__file__).resolve().parents[1] / "assets" / "sprites"
SPRITE_FILES = {
    "floor": "floor.png",
    "wall": "wall.png",
    "goal": "goal.png",
    "box": "box.png",
    "box_done": "box_done.png",
    "pruned": "pruned.png",
    "dead": "dead.png",
    "robot": "player.png",
}
_BASE_SPRITES: dict[str, pygame.Surface] | None = None


def load_base_sprites() -> dict[str, pygame.Surface]:
    """Load the editable 16x16 PNG sprites from `robopush/assets/sprites/`."""
    global _BASE_SPRITES
    if _BASE_SPRITES is None:
        _BASE_SPRITES = {
            key: pygame.image.load(str(SPRITES_DIR / filename))
            for key, filename in SPRITE_FILES.items()
        }
    return _BASE_SPRITES


@dataclass(frozen=True)
class Keycap:
    id: str
    legend: str  # text printed on the key ("" for arrow keys)
    label: str  # action printed under the key
    key: int  # key code sent when the cap is clicked
    arrow: Direction | None = None


def arrow_cap(d: Direction, label: str, key: int) -> Keycap:
    return Keycap(d.name.lower(), "", label, key, d)


# 7x7 pixel arrow pointing up; other directions are exact 90° rotations.
ARROW_BITMAP = (
    "...#...",
    "..###..",
    ".#####.",
    "#######",
    "..###..",
    "..###..",
    "..###..",
)
ARROW_ROTATION = {Direction.UP: 0, Direction.LEFT: 90, Direction.DOWN: 180, Direction.RIGHT: 270}


def short_count(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 10_000:
        return f"{n // 1000}k"
    if n >= 1000:
        return f"{n / 1000:.1f}k"
    return str(n)


def heat_color(t: float) -> tuple[int, int, int, int]:
    r, g, b = (round(lo + (hi - lo) * t) for lo, hi in zip(HEAT_LOW, HEAT_HIGH))
    return r, g, b, round(70 + 140 * t)


def fit_board(level: Level, area: pygame.Rect, max_tile: int, pad: int) -> tuple[int, tuple[int, int]]:
    """Largest tile size that fits the level in `area`; returns (tile, top-left origin)."""
    tile = min((area.width - 2 * pad) // level.width, (area.height - 2 * pad) // level.height)
    tile = max(6, min(max_tile, tile))
    snapped = (tile // 16) * 16
    if snapped >= 16 and snapped >= round(tile * 0.85):
        tile = snapped
    origin = (area.centerx - level.width * tile // 2, area.centery - level.height * tile // 2)
    return tile, origin


def build_sprites(t: int) -> dict[str, pygame.Surface]:
    """Board icons for a tile of t pixels, scaled nearest-neighbour from 16x16 PNGs."""
    return {name: pygame.transform.scale(surf, (t, t)) for name, surf in load_base_sprites().items()}


class Painter:
    """Mixin with every drawing primitive. Needs self.screen and self.F (Fonts)."""

    screen: pygame.Surface
    F: Fonts

    def init_painter(self) -> None:
        self.F = Fonts()
        self._keycap_cache: dict[tuple, pygame.Surface] = {}
        self._sprites: dict[int, dict[str, pygame.Surface]] = {}
        self.pressed: dict[str, int] = {}
        self.key_rects: list[tuple[pygame.Rect, Keycap]] = []
        self.click_rects: list[tuple[pygame.Rect, object]] = []  # other clickable areas

    # ------------------------------------------------------------------ text
    def blit_text(self, text: str, font, color, anchor: str, pos) -> pygame.Rect:
        surf = font.render(text, True, color)
        rect = surf.get_rect(**{anchor: pos})
        self.screen.blit(surf, rect)
        return rect

    @staticmethod
    def fit(text: str, font, max_w: int) -> str:
        if font.size(text)[0] <= max_w:
            return text
        while text and font.size(text + "…")[0] > max_w:
            text = text[:-1]
        return text + "…"

    def wrap(self, text: str, font, max_w: int, max_lines: int = 2) -> list[str]:
        lines: list[str] = []
        current = ""
        for word in text.split():
            trial = f"{current} {word}".strip()
            if font.size(trial)[0] <= max_w or not current:
                current = trial
            else:
                lines.append(current)
                current = word
        if current:
            lines.append(current)
        if len(lines) > max_lines:
            lines = lines[:max_lines]
            lines[-1] = self.fit(lines[-1] + " …", font, max_w)
        return [self.fit(line, font, max_w) for line in lines]

    # ----------------------------------------------------------------- cards
    def card(self, rect: pygame.Rect, title: str | None = None, title_color=DIM) -> int:
        """Draw a card; returns the y just below its title."""
        pygame.draw.rect(self.screen, CARD, rect, border_radius=S(12))
        pygame.draw.rect(self.screen, CARD_EDGE, rect, max(1, S(CARD_EDGE_W)), border_radius=S(12))
        if not title:
            return rect.top + S(16)
        r = self.blit_text(title, self.F.caps, title_color, "midtop", (rect.centerx, rect.top + S(12)))
        return r.bottom + S(10)

    def row(self, rect: pygame.Rect, y: int, label: str, value: str, color=TEXT) -> int:
        self.blit_text(label, self.F.body, MUTED, "topleft", (rect.left + S(20), y))
        value = self.fit(value, self.F.body_b, rect.width - S(150))
        self.blit_text(value, self.F.body_b, color, "topright", (rect.right - S(20), y))
        return y + S(ROW_H)

    def divider(self, rect: pygame.Rect, y: int) -> int:
        pygame.draw.line(self.screen, DIVIDER, (rect.left + S(20), y + S(6)), (rect.right - S(20), y + S(6)), max(1, S(1)))
        return y + S(18)

    def bar(self, rect: pygame.Rect, frac: float, color, ticks: list[float] | None = None) -> None:
        pygame.draw.rect(self.screen, BAR_BG, rect, border_radius=rect.height // 2)
        if frac > 0:
            fill = rect.copy()
            fill.width = max(rect.height, round(rect.width * min(1.0, frac)))
            pygame.draw.rect(self.screen, color, fill, border_radius=rect.height // 2)
        for t in ticks or []:
            x = rect.left + round(rect.width * t)
            y = rect.top - S(3)
            pygame.draw.polygon(self.screen, WARN, [(x, y - S(5)), (x - S(4), y), (x + S(4), y)])

    def selection(self, item: pygame.Rect, color, strong: bool = True) -> None:
        """Highlight of a selected list item: tinted background and a colored bar."""
        pygame.draw.rect(self.screen, SELECT_BG if strong else SELECT_BG_WEAK, item, border_radius=S(8))
        if strong:
            bar = pygame.Rect(item.left, item.top + S(6), S(3), item.height - S(12))
            pygame.draw.rect(self.screen, color, bar, border_radius=S(2))

    def segmented(self, options: list[str], selected: int, pos: tuple[int, int], target: str,
                  anchor: str = "center") -> pygame.Rect:
        """Segmented control (one choice among a few); each segment is a click target (target, i)."""
        font = self.F.caps
        pad = S(14)
        widths = [font.size(o)[0] + 2 * pad for o in options]
        outer = pygame.Rect(0, 0, sum(widths), S(30))
        setattr(outer, anchor, pos)
        pygame.draw.rect(self.screen, BG, outer, border_radius=S(8))
        mouse = pygame.mouse.get_pos()
        x = outer.left
        for i, (text, w) in enumerate(zip(options, widths)):
            seg = pygame.Rect(x, outer.top, w, outer.height)
            inner = seg.inflate(-S(5), -S(5))
            if i == selected:
                pygame.draw.rect(self.screen, SELECT_BG, inner, border_radius=S(6))
                pygame.draw.rect(self.screen, ACCENT, inner, max(1, S(2)), border_radius=S(6))
            elif seg.collidepoint(mouse):
                pygame.draw.rect(self.screen, STEP_HOVER, inner, border_radius=S(6))
            self.blit_text(text, font, TEXT if i == selected else MUTED, "center", seg.center)
            self.click_rects.append((seg, (target, i)))
            x += w
        pygame.draw.rect(self.screen, FIELD_EDGE, outer, max(1, S(1)), border_radius=S(8))
        return outer

    def scrim(self) -> None:
        """Darken everything drawn so far (behind a pop-up panel)."""
        shade = pygame.Surface(self.screen.get_size(), pygame.SRCALPHA)
        shade.fill(SCRIM)
        self.screen.blit(shade, (0, 0))

    def popup_rect(self, frac_w: float = 0.92, frac_h: float = 0.9) -> pygame.Rect:
        w, h = self.screen.get_size()
        r = pygame.Rect(0, 0, round(w * frac_w), round(h * frac_h))
        r.center = (w // 2, h // 2)
        return r

    # --------------------------------------------------------------- keycaps
    def keycap_width(self, cap: Keycap) -> int:
        """Width on the keycap canvas (in keycap pixels)."""
        p = keycap_pixel()
        if cap.arrow:
            return round(S(KEY_ARROW_W) / p)
        base = round(S(KEY_MIN_W) / p)
        if len(cap.legend) <= 1:
            return base
        return max(base, self.F.pixel.size(cap.legend)[0] + round(S(20) / p))

    def keycap_surface(self, cap: Keycap, pressed: bool, hover: bool, lit: bool, enabled: bool) -> pygame.Surface:
        """Pixel-art keycap: dark outline, light face, 3D bottom edge, stepped corners."""
        cache_key = (cap.id, cap.legend, pressed, hover, lit, enabled)
        if cache_key in self._keycap_cache:
            return self._keycap_cache[cache_key]

        p = keycap_pixel()
        w, h = self.keycap_width(cap), round(S(KEY_H) / p)
        surf = pygame.Surface((w, h), pygame.SRCALPHA)

        def chamfered(rect: pygame.Rect, color) -> None:
            pygame.draw.rect(surf, color, rect.inflate(-2, 0))
            pygame.draw.rect(surf, color, rect.inflate(0, -2))

        drop = 2 if pressed else 0  # a pressed key sinks into its base
        side_h = 1 if pressed else 3
        body = pygame.Rect(0, drop, w, h - drop)
        chamfered(body, PX_OUTLINE)
        inner = body.inflate(-2, -2)
        chamfered(inner, PX_SIDE_PRESSED if pressed else PX_SIDE)
        face = pygame.Rect(inner.left, inner.top, inner.width, inner.height - side_h)
        if not enabled:
            face_color = PX_FACE_OFF
        else:
            face_color = PX_FACE_PRESSED if pressed else (PX_FACE_HOVER if hover else PX_FACE)
        chamfered(face, face_color)
        if not pressed and enabled:
            pygame.draw.line(surf, PX_LIGHT, (face.left + 1, face.top), (face.right - 2, face.top))
            pygame.draw.line(surf, PX_LIGHT, (face.left, face.top + 1), (face.left, face.bottom - 2))
        if lit:  # toggle indicator, like a Caps Lock LED
            pygame.draw.rect(surf, PX_LED, (face.right - 4, face.top + 2, 2, 2))

        color = PX_TEXT_PRESSED if pressed else PX_TEXT
        glyph = self.arrow_glyph(cap.arrow, color) if cap.arrow else self.F.pixel.render(cap.legend, False, color)
        surf.blit(glyph, glyph.get_rect(center=(face.centerx, face.centery + (0 if cap.arrow else 1))))

        big = pygame.transform.scale_by(surf, p)
        self._keycap_cache[cache_key] = big
        return big

    @staticmethod
    def arrow_glyph(d: Direction, color) -> pygame.Surface:
        size = len(ARROW_BITMAP)
        glyph = pygame.Surface((size, size), pygame.SRCALPHA)
        for y, line in enumerate(ARROW_BITMAP):
            for x, ch in enumerate(line):
                if ch == "#":
                    glyph.set_at((x, y), color)
        return pygame.transform.rotate(glyph, ARROW_ROTATION[d])

    def keycap(self, cap: Keycap, center_x: int, top: int, lit: bool = False, enabled: bool = True) -> pygame.Rect:
        now = pygame.time.get_ticks()
        pressed = enabled and now - self.pressed.get(cap.id, -10_000) < PRESS_MS
        p = keycap_pixel()
        rect = pygame.Rect(0, 0, self.keycap_width(cap) * p, round(S(KEY_H) / p) * p)
        rect.midtop = (center_x, top)
        hover = enabled and rect.collidepoint(pygame.mouse.get_pos())
        self.screen.blit(self.keycap_surface(cap, pressed, hover, lit, enabled), rect)
        label_color = (TEXT if pressed or lit else MUTED) if enabled else DIM
        self.blit_text(cap.label, self.F.small, label_color, "midtop", (center_x, rect.bottom + S(4)))
        if enabled:
            self.key_rects.append((rect, cap))
        return rect

    def key_grid(
        self,
        rows: list[list[Keycap]],
        zone: pygame.Rect,
        top: int,
        lit: set[str] | None = None,
        disabled: set[str] | None = None,
    ) -> None:
        lit = lit or set()
        disabled = disabled or set()
        p = keycap_pixel()
        for r, caps in enumerate(rows):
            y = top + r * S(KEY_ROW_H)
            cells = [max(S(KEY_CELL_W), self.keycap_width(c) * p + S(12)) for c in caps]
            x = zone.centerx - sum(cells) // 2
            for cap, cell in zip(caps, cells):
                self.keycap(cap, x + cell // 2, y, cap.id in lit, cap.id not in disabled)
                x += cell

    # ------------------------------------------------------------------ board
    def sprites(self, tile: int) -> dict[str, pygame.Surface]:
        if tile not in self._sprites:
            if len(self._sprites) > 8:  # window resized many times: drop old sizes
                self._sprites.clear()
            self._sprites[tile] = build_sprites(tile)
        return self._sprites[tile]

    def board_frame(self, rect: pygame.Rect) -> None:
        self.card(rect)
        pygame.draw.rect(self.screen, BOARD_BG, rect.inflate(-S(8), -S(8)), border_radius=S(10))

    def draw_level(
        self,
        level: Level,
        state: State,
        tile: int,
        origin: tuple[int, int],
        *,
        dead: frozenset[Pos] | None = None,
        heat: tuple[dict, int] | None = None,
        pruned: tuple[Pos, ...] = (),
    ) -> None:
        """Draw a level: floor, overlays (dead cells, heatmap), walls, goals, crates, robot.

        heat = (visit counts per cell, count that gets the hottest color).
        """
        t = tile
        ox, oy = origin
        sp = self.sprites(t)
        screen = self.screen

        def at(p: Pos) -> tuple[int, int]:
            return ox + p[1] * t, oy + p[0] * t

        for p in level.floor:
            screen.blit(sp["floor"], at(p))

        if dead:
            for p in dead:
                screen.blit(sp["dead"], at(p))

        counts, top = heat if heat else ({}, 1)
        if counts:
            cell = pygame.Surface((t, t), pygame.SRCALPHA)
            for p, c in counts.items():
                cell.fill(heat_color(min(1.0, c / max(1, top))))
                screen.blit(cell, at(p))

        for p in level.walls:
            screen.blit(sp["wall"], at(p))
        for p in level.goals:
            screen.blit(sp["goal"], at(p))
        for p in pruned:
            screen.blit(sp["pruned"], at(p))
        for p in state.boxes:
            screen.blit(sp["box_done" if p in level.goals else "box"], at(p))
        screen.blit(sp["robot"], at(state.player))

        if counts and t >= S(36):  # visit counts, so runs can be compared in absolute terms
            for p, c in counts.items():
                x, y = at(p)
                self.blit_text(short_count(c), self.F.tiny, HEAT_TEXT, "topleft", (x + S(3), y + S(1)))

    def dead_swatch(self, x: int, cy: int) -> None:
        size = S(16)
        sw = pygame.Rect(x, cy - size // 2, size, size)
        sp = self.sprites(size)
        self.screen.blit(sp["floor"], sw)
        self.screen.blit(sp["dead"], sw)

    def pruned_swatch(self, x: int, cy: int) -> None:
        size = S(16)
        sw = pygame.Rect(x, cy - size // 2, size, size)
        sp = self.sprites(size)
        self.screen.blit(sp["floor"], sw)
        self.screen.blit(sp["pruned"], sw)

    def heat_swatch(self, x: int, cy: int, width: int) -> None:
        for i in range(width):
            r, g, b, _a = heat_color(i / max(1, width - 1))
            pygame.draw.line(self.screen, (r, g, b), (x + i, cy - S(5)), (x + i, cy + S(5)))
