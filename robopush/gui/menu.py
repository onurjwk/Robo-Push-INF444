"""PROBLEMS menu: open a sample level or build one from a seed.

Same symmetric grid as the game screen:
    left   SAMPLE LEVELS  (levels/ and the seeds saved in levels/generated/)
    center PREVIEW        (the focused level, drawn by the game's own renderer)
    right  SEED GENERATOR (seed, size N, crates -> level code seed-N-k)
    footer NAVIGATE keys | selection info | MENU keys
ESC goes back to HOME; SPACE resumes the level in progress.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

import pygame

from ..game import Direction
from ..generator import CODE_RE, MAX_SIZE, MIN_SIZE, generate, level_code, max_boxes, parse_code
from ..level import Level, load_levels
from ..solvers.deadlock import dead_squares
from ..solvers.heuristics import h_matching
from .painter import Keycap, arrow_cap, fit_board
from .theme import (
    ACCENT,
    DIM,
    FIELD_BG,
    FIELD_EDGE,
    ITEM_H,
    LEGEND_H,
    MAX_TILE,
    MUTED,
    OK,
    STEP_BG,
    STEP_HOVER,
    TEXT,
    WARN,
    S,
)

SEED_DIGITS = 9
FIELDS = ("seed", "size", "crates")

M_UP = arrow_cap(Direction.UP, "Up", pygame.K_UP)
M_DOWN = arrow_cap(Direction.DOWN, "Down", pygame.K_DOWN)
M_LESS = arrow_cap(Direction.LEFT, "Less", pygame.K_LEFT)
M_MORE = arrow_cap(Direction.RIGHT, "More", pygame.K_RIGHT)
M_TAB = Keycap("tab", "TAB", "Switch panel", pygame.K_TAB)
M_DIGITS = Keycap("digits", "0-9", "Type seed", pygame.K_0)
M_ERASE = Keycap("bksp", "BKSP", "Erase", pygame.K_BACKSPACE)
M_RANDOM = Keycap("r", "R", "Random seed", pygame.K_r)
M_PLAY = Keycap("enter", "ENTER", "Play", pygame.K_RETURN)
M_RESUME = Keycap("space", "SPACE", "Resume", pygame.K_SPACE)
M_HOME = Keycap("esc", "ESC", "Home", pygame.K_ESCAPE)
M_QUIT = Keycap("q", "Q", "Quit", pygame.K_q)


@dataclass
class GenSettings:
    """Seed generator parameters (menu, G / N / P keys, CLI)."""

    seed: int = 0
    size: int = 8
    boxes: int = 3

    @property
    def code(self) -> str:
        return level_code(self.seed, self.size, self.boxes)

    @staticmethod
    def random_seed() -> int:
        return random.SystemRandom().randrange(100_000)


@dataclass
class Preview:
    level: Level | None
    dead: int = 0
    h: int = 0
    error: str = ""


class MenuScene:
    """Mixin for App: menu state, input and drawing."""

    def init_menu(self) -> None:
        self.menu_focus = "samples"  # or "seed"
        self.menu_sel = 0
        self.menu_scroll = 0
        self.seed_field = 0
        self.seed_text = str(self.gen.seed)
        self.seed_fresh = True  # next typed digit replaces the field
        self.menu_note = ""
        self._previews: dict[tuple, Preview] = {}
        self.refresh_samples()

    # ----------------------------------------------------------------- data
    def refresh_samples(self) -> None:
        saved: list[Level] = []
        if self.generated_dir.is_dir():
            try:
                saved = load_levels(self.generated_dir)
            except (FileNotFoundError, ValueError):
                saved = []
        self.samples: list[tuple[Level, bool]] = [(lvl, False) for lvl in self.levels] + [(lvl, True) for lvl in saved]
        self.menu_sel = min(self.menu_sel, len(self.samples) - 1)

    def seed_preview(self) -> Preview:
        g = self.gen
        key = (g.seed, g.size, g.boxes)
        if key not in self._previews:
            try:
                lvl = generate(*key)
                self._previews[key] = Preview(lvl, len(dead_squares(lvl)), h_matching(lvl, lvl.initial))
            except (ValueError, RuntimeError) as exc:
                self._previews[key] = Preview(None, error=str(exc))
            if len(self._previews) > 64:
                self._previews.pop(next(iter(self._previews)))
        return self._previews[key]

    def sample_preview(self) -> Preview:
        lvl = self.samples[self.menu_sel][0]
        key = ("sample", id(lvl))
        if key not in self._previews:
            self._previews[key] = Preview(lvl, len(dead_squares(lvl)), h_matching(lvl, lvl.initial))
        return self._previews[key]

    def focused_preview(self) -> Preview:
        return self.seed_preview() if self.menu_focus == "seed" else self.sample_preview()

    # ---------------------------------------------------------------- input
    def open_menu(self) -> None:
        self.cancel_search()
        self.scene = "menu"
        self.refresh_samples()
        if self.seed is not None:  # come back on the seed panel with the current level
            self.menu_focus = "seed"
            self.seed_text = str(self.gen.seed)
            self.seed_fresh = True
        elif self.sample_idx is not None:
            self.menu_focus = "samples"
            self.menu_sel = self.sample_idx
        self.menu_note = ""

    def menu_play(self) -> None:
        self.menu_tip = ""
        if self.menu_focus == "samples":
            self.load_sample(self.menu_sel)
            return
        if not self.commit_seed_text():
            return
        p = self.seed_preview()
        if p.level is None:
            self.menu_note = p.error
            return
        self.open_seed(self.gen.seed, self.gen.size, self.gen.boxes)

    def commit_seed_text(self) -> bool:
        """Apply the seed field (a seed or a full code). Returns False if invalid."""
        text = self.seed_text.strip()
        if CODE_RE.match(text):
            try:
                self.gen.seed, self.gen.size, self.gen.boxes = parse_code(text)
            except ValueError as exc:
                self.menu_note = str(exc)
                return False
            self.seed_text = str(self.gen.seed)
            self.menu_note = ""
            return True
        if text.isdigit():
            self.gen.seed = int(text)
            self.menu_note = ""
            return True
        self.menu_note = "Type a seed (digits) or a code like 48213-8-3"
        return False

    def type_char(self, ch: str) -> None:
        self.menu_focus = "seed"
        self.seed_field = 0
        if self.seed_fresh:
            self.seed_text = ""
            self.seed_fresh = False
        if len(self.seed_text) < SEED_DIGITS + 8:
            self.seed_text += ch
        if self.seed_text.isdigit() or CODE_RE.match(self.seed_text):
            self.commit_seed_text()

    def adjust(self, delta: int) -> None:
        g = self.gen
        field = FIELDS[self.seed_field]
        if field == "seed":
            self.commit_seed_text()
            g.seed = max(0, min(10**SEED_DIGITS - 1, g.seed + delta))
            self.seed_text = str(g.seed)
            self.seed_fresh = True
        elif field == "size":
            g.size = max(MIN_SIZE, min(MAX_SIZE, g.size + delta))
            g.boxes = min(g.boxes, max_boxes(g.size))
        else:
            g.boxes = max(1, min(max_boxes(g.size), g.boxes + delta))
        self.menu_note = ""

    def menu_move(self, delta: int) -> None:
        if self.menu_focus == "samples":
            self.menu_sel = (self.menu_sel + delta) % len(self.samples)
        else:
            self.commit_seed_text()
            self.seed_field = (self.seed_field + delta) % len(FIELDS)
            self.seed_fresh = True

    def handle_menu_key(self, key: int, char: str) -> bool:
        if key == pygame.K_q:
            return False
        if char and (char.isdigit() or (char == "-" and self.menu_focus == "seed")):
            self.type_char(char)
        elif key == pygame.K_0:  # clicked "0-9" keycap: focus the seed field
            self.menu_focus, self.seed_field = "seed", 0
        elif key == pygame.K_TAB:
            if self.menu_focus == "seed":
                self.commit_seed_text()
            self.menu_focus = "seed" if self.menu_focus == "samples" else "samples"
            self.seed_fresh = True
        elif key in (pygame.K_UP, pygame.K_w):
            self.menu_move(-1)
        elif key in (pygame.K_DOWN, pygame.K_s):
            self.menu_move(1)
        elif key in (pygame.K_LEFT, pygame.K_a, pygame.K_RIGHT, pygame.K_d):
            # Less / More always act on the seed generator, whichever panel has focus
            if self.menu_focus != "seed":
                self.menu_focus = "seed"
                self.seed_fresh = True
            self.adjust(1 if key in (pygame.K_RIGHT, pygame.K_d) else -1)
        elif key == pygame.K_BACKSPACE:
            self.menu_focus, self.seed_field = "seed", 0
            self.seed_text = "" if self.seed_fresh else self.seed_text[:-1]
            self.seed_fresh = False
            if self.seed_text.isdigit():
                self.commit_seed_text()
        elif key == pygame.K_r:
            self.gen.seed = GenSettings.random_seed()
            self.seed_text = str(self.gen.seed)
            self.seed_fresh = True
            self.menu_focus, self.seed_field = "seed", 0
            self.menu_note = ""
        elif key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.menu_play()
        elif key == pygame.K_SPACE and self.has_game:
            self.scene = "game"
        elif key == pygame.K_ESCAPE:
            self.go_home()
        return True

    # -------------------------------------------------------------- drawing
    def draw_menu(self) -> None:
        self.draw_header()
        self.draw_sample_list()
        self.draw_menu_preview()
        self.draw_seed_card()
        self.draw_menu_footer()

    def draw_sample_list(self) -> None:
        r = self.r_left
        active = self.menu_focus == "samples"
        y = self.card(r, "SAMPLE LEVELS", ACCENT if active else DIM)
        rows: list[tuple[str, int]] = []  # ("item", index) or ("caption", -1)
        for i, (_lvl, saved) in enumerate(self.samples):
            if saved and (i == 0 or not self.samples[i - 1][1]):
                rows.append(("caption", -1))
            rows.append(("item", i))
        item_h = S(ITEM_H)
        visible = max(1, (r.bottom - S(16) - y) // item_h)
        sel_row = next(k for k, (kind, i) in enumerate(rows) if kind == "item" and i == self.menu_sel)
        if sel_row < self.menu_scroll:
            self.menu_scroll = max(0, sel_row - (1 if sel_row and rows[sel_row - 1][0] == "caption" else 0))
        elif sel_row >= self.menu_scroll + visible:
            self.menu_scroll = sel_row - visible + 1
        self.menu_scroll = max(0, min(self.menu_scroll, max(0, len(rows) - visible)))

        number = 0
        for kind, i in rows[: self.menu_scroll]:
            number += kind == "item"
        for kind, i in rows[self.menu_scroll : self.menu_scroll + visible]:
            item = pygame.Rect(r.left + S(14), y, r.width - S(28), item_h - S(2))
            if kind == "caption":
                self.blit_text("SAVED SEEDS", self.F.caps, DIM, "midleft", (item.left + S(8), item.centery + S(2)))
                y += item_h
                continue
            number += 1
            lvl, saved = self.samples[i]
            selected = i == self.menu_sel
            if selected:
                self.selection(item, ACCENT, strong=active)
            tag = "S" if saved else str(number)
            self.blit_text(tag, self.F.small, DIM, "midleft", (item.left + S(14), item.centery))
            size = f"{lvl.width}×{lvl.height}"
            sw = self.blit_text(size, self.F.small, MUTED, "midright", (item.right - S(12), item.centery)).width
            font = self.F.body_b if selected else self.F.body
            name = lvl.name.replace(f" · {lvl.width}×{lvl.height}", "")  # the size is shown on the right
            name = self.fit(name, font, item.width - S(48) - sw)
            self.blit_text(name, font, TEXT if selected else MUTED, "midleft", (item.left + S(36), item.centery))
            self.click_rects.append((item, ("sample", i)))
            y += item_h
        hidden = len(rows) - self.menu_scroll - visible
        if hidden > 0:
            self.blit_text(f"{hidden} more below", self.F.tiny, DIM, "midtop", (r.centerx, y))

    def draw_menu_preview(self) -> None:
        r = self.r_board
        self.board_frame(r)
        p = self.focused_preview()
        title = "PREVIEW · SEED LEVEL" if self.menu_focus == "seed" else "PREVIEW · SAMPLE LEVEL"
        self.blit_text(title, self.F.caps, DIM, "midtop", (r.centerx, r.top + S(14)))
        area = pygame.Rect(r.left, r.top + S(30), r.width, r.height - S(30) - S(LEGEND_H))
        if p.level is None:
            for k, line in enumerate(self.wrap(p.error, self.F.body_b, r.width - S(60), 3)):
                self.blit_text(line, self.F.body_b, WARN, "center", (r.centerx, area.centery + k * S(22)))
            return
        lvl = p.level
        tile, origin = fit_board(lvl, area, S(MAX_TILE), S(16))
        self.draw_level(lvl, lvl.initial, tile, origin)
        info = (
            f"{lvl.width}×{lvl.height}  ·  {len(lvl.initial.boxes)} crate{'s' if len(lvl.initial.boxes) > 1 else ''}"
            f"  ·  {p.dead} dead cell{'s' if p.dead != 1 else ''}  ·  h · Matching = {p.h}"
        )
        cy = r.bottom - S(LEGEND_H) // 2 - S(4)
        self.blit_text(self.fit(info, self.F.small, r.width - S(32)), self.F.small, MUTED, "center", (r.centerx, cy))

    def draw_seed_card(self) -> None:
        r = self.r_right
        active = self.menu_focus == "seed"
        y = self.card(r, "SEED GENERATOR", ACCENT if active else DIM)
        g = self.gen
        blink = pygame.time.get_ticks() // 500 % 2 == 0
        for k, field in enumerate(FIELDS):
            item = pygame.Rect(r.left + S(14), y, r.width - S(28), S(36))
            selected = k == self.seed_field
            if selected:
                self.selection(item, ACCENT, strong=active)
            label = {"seed": "Seed", "size": "Size", "crates": "Crates"}[field]
            self.blit_text(label, self.F.body_b if selected else self.F.body, TEXT if selected else MUTED,
                           "midleft", (item.left + S(16), item.centery))
            self.click_rects.append((item, ("field", k)))
            if field == "seed":
                box = pygame.Rect(0, 0, S(128), S(26))
                box.midright = (item.right - S(10), item.centery)
                pygame.draw.rect(self.screen, FIELD_BG, box, border_radius=S(6))
                edge = ACCENT if active and selected else FIELD_EDGE
                pygame.draw.rect(self.screen, edge, box, max(1, S(1)), border_radius=S(6))
                shown = self.fit(self.seed_text or "", self.F.mono_b, box.width - S(18))
                tr = self.blit_text(shown, self.F.mono_b, TEXT, "midleft", (box.left + S(8), box.centery))
                if active and selected and blink:
                    x = tr.right + S(2) if self.seed_text else box.left + S(8)
                    pygame.draw.line(self.screen, ACCENT, (x, box.top + S(5)), (x, box.bottom - S(6)), max(1, S(2)))
            else:
                value = f"{g.size} × {g.size}" if field == "size" else str(g.boxes)
                self.stepper(item, value, k)
            y += S(40)

        y = self.divider(r, y)
        self.blit_text("Level code", self.F.body, MUTED, "topleft", (r.left + S(20), y))
        self.blit_text(g.code, self.F.mono_b, ACCENT, "topright", (r.right - S(20), y - S(1)))
        y += S(30)
        notes = [
            f"Size {MIN_SIZE}–{MAX_SIZE} · up to {max_boxes(g.size)} crates at {g.size}×{g.size}.",
        ]
        for note in notes:
            for line in self.wrap(note, self.F.small, r.width - S(40)):
                if y + S(18) > r.bottom - S(8):
                    return
                self.blit_text(line, self.F.small, DIM, "topleft", (r.left + S(20), y))
                y += S(18)
            y += S(4)

    def stepper(self, item: pygame.Rect, value: str, field: int) -> None:
        right = item.right - S(10)
        rr = pygame.Rect(0, 0, S(24), S(24))
        rr.midright = (right, item.centery)
        lr = pygame.Rect(0, 0, S(24), S(24))
        lr.midright = (right - S(104), item.centery)
        for rect, delta in ((lr, -1), (rr, 1)):
            hover = rect.collidepoint(pygame.mouse.get_pos())
            pygame.draw.rect(self.screen, STEP_HOVER if hover else STEP_BG, rect, border_radius=S(6))
            cx, cy, a = rect.centerx, rect.centery, S(5)
            tip = (cx + delta * a, cy)
            pygame.draw.polygon(self.screen, TEXT, [tip, (cx - delta * a, cy - a), (cx - delta * a, cy + a)])
            self.click_rects.append((rect, ("step", field, delta)))
        self.blit_text(value, self.F.mono_b, TEXT, "center", ((lr.right + rr.left) // 2, item.centery))

    def draw_menu_footer(self) -> None:
        r = self.r_move
        self.card(r, "NAVIGATE")
        self.key_grid([[M_UP], [M_LESS, M_DOWN, M_MORE]], r, r.top + S(38))

        r = self.r_ctrl
        self.card(r, "MENU")
        self.key_grid([[M_TAB, M_DIGITS, M_ERASE, M_RANDOM], [M_PLAY, M_RESUME, M_HOME, M_QUIT]], r, r.top + S(38),
                      disabled=set() if self.has_game else {"space"})

        r = self.r_status
        y = self.card(r, "SELECTION")
        inner_w = r.width - S(32)
        if self.menu_focus == "samples":
            lvl, saved = self.samples[self.menu_sel]
            built_in = sum(1 for _l, s in self.samples if not s)
            where = "Saved seed level" if saved else f"Sample level {self.menu_sel + 1} of {built_in}"
            name, sub, color = lvl.name, where, TEXT
        else:
            g = self.gen
            name = f"Seed {g.seed}"
            sub = f"{g.size}×{g.size} · {g.boxes} crate{'s' if g.boxes > 1 else ''} · code {g.code}"
            color = ACCENT
        self.blit_text(self.fit(name, self.F.head, inner_w), self.F.head, color, "midtop", (r.centerx, y + S(4)))
        self.blit_text(self.fit(sub, self.F.small, inner_w), self.F.small, MUTED, "midtop", (r.centerx, y + S(32)))
        if self.menu_note:
            for k, line in enumerate(self.wrap(self.menu_note, self.F.small, inner_w)):
                self.blit_text(line, self.F.small, WARN, "midbottom", (r.centerx, r.bottom - S(28) + k * S(16)))
        elif self.menu_tip:
            self.blit_text(self.fit(self.menu_tip, self.F.small, inner_w), self.F.small, OK, "midbottom",
                           (r.centerx, r.bottom - S(28)))
            self.blit_text("ENTER: play  ·  TAB: switch panel", self.F.small, DIM, "midbottom", (r.centerx, r.bottom - S(10)))
        else:
            self.blit_text("ENTER: play  ·  TAB: switch panel", self.F.small, OK, "midbottom", (r.centerx, r.bottom - S(28)))
            self.blit_text("Type digits for a seed, or a full code", self.F.small, DIM, "midbottom", (r.centerx, r.bottom - S(10)))

    def handle_menu_click(self, target) -> None:
        kind = target[0]
        if kind == "sample":
            i = target[1]
            if self.menu_focus == "samples" and i == self.menu_sel:
                self.menu_play()  # second click on the selected level opens it
            else:
                self.menu_focus, self.menu_sel = "samples", i
        elif kind == "field":
            self.commit_seed_text()
            self.menu_focus, self.seed_field = "seed", target[1]
            self.seed_fresh = True
        elif kind == "step":
            self.menu_focus, self.seed_field = "seed", target[1]
            self.adjust(target[2])
