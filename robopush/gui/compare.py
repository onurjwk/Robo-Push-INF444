"""COMPARE pop-up (C in the game): the five solvers on the current level.

The solvers that have not run on this level yet are run one after the other in
the background (cached runs are reused). Three small multiples share the rows:
expanded states, run time and states kept in memory, each on its own log axis
(dot plot: a dot on a log axis, not a bar, so lengths are never misread as
ratios). A run that hit the time limit is a hollow dot with a "≥" value.

ENTER replays the selected solver's solution; ESC closes the panel.
"""

from __future__ import annotations

import math

import pygame

from ..game import Direction
from ..solvers import LABELS, SOLVERS, SearchResult
from .charts import draw_marker, tick_text
from .painter import Keycap, arrow_cap
from .theme import ACCENT, AXIS, BAD, CARD, DIM, DIVIDER, GRID, MUTED, OK, SELECT_BG, TEXT, WARN, S

COMPARE_TIME_LIMIT = 15.0
C_UP = arrow_cap(Direction.UP, "Up", pygame.K_UP)
C_DOWN = arrow_cap(Direction.DOWN, "Down", pygame.K_DOWN)
C_REPLAY = Keycap("enter", "ENTER", "Replay it", pygame.K_RETURN)
C_CLOSE = Keycap("esc", "ESC", "Close", pygame.K_ESCAPE)

PANELS = [
    ("EXPANDED STATES", "states taken from the frontier", lambda r: r.expanded),
    ("RUN TIME", "milliseconds", lambda r: r.elapsed * 1000),
    ("IN MEMORY", "states kept (visited set)", lambda r: r.stored),
]


def value_text(panel: int, v: float, limit: bool) -> str:
    prefix = "≥ " if limit else ""
    if panel == 1:
        return prefix + (f"{v:.2f} ms" if v < 10 else f"{v:,.0f} ms")
    return prefix + (f"{v:,.0f}" if v < 100_000 else tick_text(round(v / 1000) * 1000))


class CompareScene:
    """Mixin for App: the compare pop-up of the game screen."""

    def open_compare(self) -> None:
        if self.live is not None:
            self.live = None
            self.set_message("Live search stopped for the comparison", WARN)
        self.popup = "compare"
        self.compare_sel = self.solver_idx
        self.compare_cancelled = False

    def compare_queue(self) -> list[str]:
        return [k for k in self.solver_keys if k not in self.runs]

    def tick_compare(self) -> None:
        """Start the next solver that has no run on this level (one at a time)."""
        if self.popup != "compare" or self.solving or self.compare_cancelled:
            return
        queue = self.compare_queue()
        if queue:
            self.start_solver(name=queue[0], store=True, time_limit=COMPARE_TIME_LIMIT)

    def close_compare(self) -> None:
        if self.solving and self._solve_mode == "store":
            self._solve_token += 1  # stop the comparison run, keep the replay
            self.solving = False
        self.popup = None

    def handle_compare_key(self, key: int) -> bool:
        n = len(self.solver_keys)
        if key in (pygame.K_UP, pygame.K_w):
            self.compare_sel = (self.compare_sel - 1) % n
        elif key in (pygame.K_DOWN, pygame.K_s, pygame.K_TAB):
            self.compare_sel = (self.compare_sel + 1) % n
        elif key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.replay_from_compare()
        elif key in (pygame.K_ESCAPE, pygame.K_c):
            self.close_compare()
        elif key == pygame.K_q:
            return False
        return True

    def replay_from_compare(self) -> None:
        name = self.solver_keys[self.compare_sel]
        res = self.runs.get(name)
        if res is None or not res.solved:
            return
        self.close_compare()
        self.solver_idx = self.compare_sel
        self.playback = self.make_playback(name, res)
        self.last_tick = pygame.time.get_ticks()
        self.set_message(f"{res.solver}: {res.length}-move solution", OK)

    def handle_compare_click(self, target) -> None:
        if target[0] == "cmp_row":
            if target[1] == self.compare_sel:
                self.replay_from_compare()
            else:
                self.compare_sel = target[1]
        elif target[0] == "outside":
            self.close_compare()

    # -------------------------------------------------------------- drawing
    def draw_compare_popup(self) -> None:
        self.scrim()
        p = self.popup_rect(0.9, 0.86)
        self.click_rects.append((self.screen.get_rect(), ("outside",)))
        self.card(p)
        self.click_rects.append((p, ("inside",)))
        pad = S(24)
        keys = self.solver_keys
        done = [k for k in keys if k in self.runs]
        self.blit_text("COMPARE THE FIVE SOLVERS ON THIS LEVEL", self.F.caps, DIM, "topleft", (p.left + pad, p.top + S(16)))
        name = self.fit(self.level.name, self.F.title, p.width // 2)
        self.blit_text(name, self.F.title, TEXT, "topleft", (p.left + pad, p.top + S(34)))

        # progress, right side of the header
        running = self._solve_name if self.solving and self._solve_mode == "store" else None
        if running:
            secs = (pygame.time.get_ticks() - self._solve_started) / 1000
            dots = "." * (1 + pygame.time.get_ticks() // 400 % 3)
            status = f"Running {LABELS[running]} ({len(done) + 1}/{len(keys)}){dots}  {secs:.1f} s"
            color = ACCENT
        elif self.solving:
            status, color = "Waiting for the current search…", ACCENT
        elif len(done) == len(keys):
            status, color = f"{len(keys)} / {len(keys)} solvers done", OK
        else:
            status, color = f"{len(done)} / {len(keys)} done · stopped", WARN
        self.blit_text(status, self.F.body_b, color, "topright", (p.right - pad, p.top + S(20)))
        self.bar(pygame.Rect(p.right - pad - S(220), p.top + S(48), S(220), S(8)), len(done) / len(keys), color)

        # rows and the three panels
        top = p.top + S(84)
        keys_top = p.bottom - S(74)
        summary_h = S(48)
        label_w = S(240)
        row_h = min(S(60), (keys_top - summary_h - top - S(56)) // len(keys))
        panels_left = p.left + pad + label_w
        panel_gap = S(22)
        panel_w = (p.right - pad - panels_left - 2 * panel_gap) // 3
        rows_top = top + S(44)
        for i, k in enumerate(keys):
            row = pygame.Rect(p.left + pad - S(8), rows_top + i * row_h, p.width - 2 * pad + S(16), row_h)
            if i == self.compare_sel:
                pygame.draw.rect(self.screen, SELECT_BG, row, border_radius=S(8))
                pygame.draw.rect(self.screen, ACCENT, (row.left, row.top + S(8), S(3), row.height - S(16)),
                                 border_radius=S(2))
            draw_marker(self.screen, k, (p.left + pad + S(10), row.centery), S(6), CARD, ring=False)
            self.blit_text(self.fit(LABELS[k], self.F.body_b, label_w - S(40)), self.F.body_b, TEXT, "midleft",
                           (p.left + pad + S(26), row.centery - S(8)))
            res = self.runs.get(k)
            if res is None:
                sub, sub_color = ("running…" if k == running else "waiting"), DIM
            elif res.solved:
                sub, sub_color = f"solution: {res.length} moves", MUTED
            else:
                sub, sub_color = ("time limit" if res.status == "limit" else res.status), WARN
            self.blit_text(sub, self.F.small, sub_color, "midleft", (p.left + pad + S(26), row.centery + S(10)))
            self.click_rects.append((row, ("cmp_row", i)))
        for j, (title, unit, fn) in enumerate(PANELS):
            x = panels_left + j * (panel_w + panel_gap)
            self.draw_compare_panel(pygame.Rect(x, top, panel_w, S(44) + row_h * len(keys) + S(30)), title, unit,
                                    fn, j, rows_top, row_h)
        self.draw_compare_summary(pygame.Rect(p.left + pad, keys_top - summary_h - S(8), p.width - 2 * pad, summary_h))
        self.key_grid([[C_UP, C_DOWN, C_REPLAY, C_CLOSE]], p, keys_top,
                      disabled=set() if self.runs.get(keys[self.compare_sel], None) and
                      self.runs[keys[self.compare_sel]].solved else {"enter"})

    def draw_compare_panel(self, r: pygame.Rect, title: str, unit: str, fn, j: int, rows_top: int, row_h: int) -> None:
        self.blit_text(title, self.F.caps, DIM, "topleft", (r.left, r.top))
        self.blit_text(unit, self.F.small, MUTED, "topleft", (r.left, r.top + S(17)))
        runs: dict[str, SearchResult] = {k: v for k, v in self.runs.items() if k in SOLVERS}
        vals = [fn(res) for res in runs.values() if fn(res) > 0]
        track = pygame.Rect(r.left + S(8), rows_top, r.width - S(16), row_h * len(self.solver_keys))
        if not vals:
            return
        lo = math.floor(math.log10(min(vals)))
        hi = math.ceil(math.log10(max(vals)))
        if hi - lo < 2:
            lo -= 1 if hi - lo == 1 else 2
            hi = max(hi, lo + 2)

        def xmap(v: float) -> int:
            t = (math.log10(max(v, 10.0**lo)) - lo) / (hi - lo)
            return round(track.left + t * track.width)

        line = max(1, S(1))
        for e in range(lo, hi + 1):
            x = xmap(10.0**e)
            pygame.draw.line(self.screen, GRID, (x, track.top), (x, track.bottom), line)
            self.blit_text(tick_text(10.0**e), self.F.small, DIM, "midtop", (x, track.bottom + S(4)))
        pygame.draw.line(self.screen, AXIS, (track.left, track.bottom), (track.right, track.bottom), line)
        for i, k in enumerate(self.solver_keys):
            res = runs.get(k)
            if res is None:
                continue
            v = fn(res)
            cy = rows_top + i * row_h + row_h // 2
            x = xmap(v) if v > 0 else track.left
            pygame.draw.line(self.screen, DIVIDER, (track.left, cy), (x, cy), max(1, S(2)))
            limit = res.status == "limit"
            draw_marker(self.screen, k, (x, cy), S(6), SELECT_BG if i == self.compare_sel else CARD, hollow=limit)
            text = value_text(j, v, limit)
            tw = self.F.small.size(text)[0]
            if x + S(12) + tw <= r.right:
                self.blit_text(text, self.F.small, TEXT, "midleft", (x + S(12), cy))
            else:
                self.blit_text(text, self.F.small, TEXT, "midright", (x - S(12), cy - S(13)))

    def draw_compare_summary(self, r: pygame.Rect) -> None:
        pygame.draw.line(self.screen, DIVIDER, (r.left, r.top), (r.right, r.top), max(1, S(1)))
        solved = {k: res for k, res in self.runs.items() if res.solved}
        lines: list[tuple[str, tuple]] = []
        if solved:
            lengths = {res.length for res in solved.values()}
            n = len(solved)
            if len(lengths) == 1:
                lines.append((f"Same solution length for the {n} solver{'s' if n > 1 else ''} that finished: "
                              f"{lengths.pop()} moves (all optimal).", OK))
            else:
                lines.append((f"Different lengths: {sorted(lengths)}. A bug: every solver here is optimal.", BAD))
            if len(solved) > 1:
                fewest = min(solved, key=lambda k: solved[k].expanded)
                most = max(solved, key=lambda k: solved[k].expanded)
                ratio = solved[most].expanded / max(1, solved[fewest].expanded)
                fastest = min(solved, key=lambda k: solved[k].elapsed)
                lines.append((f"Fewest states: {LABELS[fewest]} ({ratio:,.0f}× fewer than {LABELS[most]}) · "
                              f"fastest: {LABELS[fastest]}", TEXT))
        else:
            lines.append(("Results appear here as the solvers finish. Hollow dot = stopped at the time limit (≥).", MUTED))
        y = r.top + S(8)
        for text, color in lines:
            self.blit_text(self.fit(text, self.F.body, r.width), self.F.body, color, "topleft", (r.left, y))
            y += S(21)
