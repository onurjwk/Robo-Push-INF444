"""STATISTICS screen: the results of the experiment (results/experiment.csv).

Same symmetric grid as the other screens:
    left   CHARTS            six charts (up/down or 1-6)
    center PREVIEW           room-size filter + the selected chart (hover: values)
    right  DATASET           what was measured, and FINDINGS computed from the data
    footer NAVIGATE | HOW TO READ | CONTROLS

ENTER (or a click on the preview) opens the chart in a pop-up panel: large
chart with hover tooltip, T switches to the table view, E exports a PNG
(English and French) to results/figures/ for the report.
"""

from __future__ import annotations

from pathlib import Path

import pygame

from ..analysis import CHARTS, EXPERIMENT_CSV, METRICS, Dataset
from ..game import Direction
from .charts import APP_STYLE, ChartGeom, draw_chart, draw_hover, draw_table, export_png, figure_path
from .painter import Keycap, arrow_cap
from .theme import ACCENT, BAD, DIM, DIVIDER, ITEM_H, MUTED, OK, TEXT, WARN, S, get_scale

S_PREV = arrow_cap(Direction.UP, "Prev chart", pygame.K_UP)
S_NEXT = arrow_cap(Direction.DOWN, "Next chart", pygame.K_DOWN)
S_SMALLER = arrow_cap(Direction.LEFT, "Room −", pygame.K_LEFT)
S_LARGER = arrow_cap(Direction.RIGHT, "Room +", pygame.K_RIGHT)
S_OPEN = Keycap("enter", "ENTER", "Open", pygame.K_RETURN)
S_TABLE = Keycap("t", "T", "Table", pygame.K_t)
S_EXPORT = Keycap("e", "E", "Export PNG", pygame.K_e)
S_DIGITS = Keycap("digits", "1-6", "Chart", pygame.K_1)
S_HOME = Keycap("esc", "ESC", "Home", pygame.K_ESCAPE)
S_QUIT = Keycap("q", "Q", "Quit", pygame.K_q)
S_CLOSE = Keycap("esc", "ESC", "Close", pygame.K_ESCAPE)
TOAST_MS = 5000


class StatsScene:
    """Mixin for App: statistics screen and the chart pop-up."""

    def init_stats(self, path: Path = EXPERIMENT_CSV) -> None:
        self.dataset_path = path
        self.dataset: Dataset | None = None
        self._ds_stamp: tuple | None = None
        self.chart_idx = 0
        self.stat_size = 8
        self.popup: str | None = None  # "chart" | "compare"
        self.popup_table = False
        self.toast = ("", OK, 0)
        self._chart_cache: dict[tuple, tuple[pygame.Surface, ChartGeom | None]] = {}
        self.reload_dataset()

    # ---------------------------------------------------------------- data
    def reload_dataset(self) -> None:
        """(Re)load the experiment CSV when it changed on disk (the experiment may still be running)."""
        try:
            st = self.dataset_path.stat()
            stamp = (st.st_mtime_ns, st.st_size)
        except OSError:
            stamp = None
        if stamp == self._ds_stamp:
            return
        self._ds_stamp = stamp
        self.dataset = Dataset.load(self.dataset_path) if stamp else None
        self._chart_cache.clear()
        sizes = self.stat_sizes()
        if sizes and self.stat_size not in sizes:
            self.stat_size = 8 if 8 in sizes else sizes[0]

    def stat_sizes(self) -> list[int]:
        return self.dataset.sizes if self.dataset else []

    @property
    def chart_key(self) -> str:
        return CHARTS[self.chart_idx]

    def chart_surface(self, size: tuple[int, int], table: bool) -> tuple[pygame.Surface, ChartGeom | None]:
        key = (self.chart_key, self.stat_size, size, table, id(self.dataset), get_scale())
        if key not in self._chart_cache:
            if len(self._chart_cache) > 24:
                self._chart_cache.clear()
            surf = pygame.Surface(size)
            if table:
                draw_table(surf, self.F, self.dataset, self.chart_key, self.stat_size)
                geom = None
            else:
                geom = draw_chart(surf, self.F, self.dataset, self.chart_key, self.stat_size)
            self._chart_cache[key] = (surf, geom)
        return self._chart_cache[key]

    def draw_chart_area(self, rect: pygame.Rect, table: bool = False, clip: pygame.Rect | None = None) -> None:
        """Blit the (cached) chart in rect, then the hover crosshair and tooltip."""
        surf, geom = self.chart_surface(rect.size, table)
        self.screen.blit(surf, rect)
        if geom is None or self.dataset is None or not geom.xs:
            return
        moved = geom.moved(rect.left, rect.top)
        idx = moved.column_at(pygame.mouse.get_pos()) if pygame.mouse.get_focused() else None
        if idx is not None:
            draw_hover(self.screen, moved, idx, self.F, self.dataset, self.chart_key, self.stat_size,
                       APP_STYLE, clip or rect)

    # -------------------------------------------------------------- actions
    def open_stats(self) -> None:
        self.cancel_search()
        self.scene = "stats"
        self.popup = None
        self.reload_dataset()

    def select_chart(self, idx: int) -> None:
        self.chart_idx = idx % len(CHARTS)

    def change_size(self, delta: int) -> None:
        sizes = self.stat_sizes()
        if not sizes:
            return
        i = sizes.index(self.stat_size) if self.stat_size in sizes else 0
        self.stat_size = sizes[max(0, min(len(sizes) - 1, i + delta))]

    def export_chart(self) -> None:
        if self.dataset is None:
            self.toast = ("No data to export yet", WARN, pygame.time.get_ticks())
            return
        try:
            key, n, folder = self.chart_key, self.stat_size, self.figures_dir
            path = export_png(self.dataset, key, n, figure_path(key, n, "en", folder))
            export_png(self.dataset, key, n, figure_path(key, n, "fr", folder), lang="fr")
        except (pygame.error, OSError) as exc:
            self.toast = (f"Export failed: {exc}", BAD, pygame.time.get_ticks())
            return
        self.toast = (f"Saved results/figures/{path.name} (+ French _fr)", OK, pygame.time.get_ticks())

    def handle_stats_key(self, key: int, char: str) -> bool:
        if key == pygame.K_q:
            return False
        if self.popup == "chart":
            return self.handle_chart_popup_key(key, char)
        if char and char.isdigit() and 1 <= int(char) <= len(CHARTS):
            self.select_chart(int(char) - 1)
        elif key in (pygame.K_UP, pygame.K_w):
            self.select_chart(self.chart_idx - 1)
        elif key in (pygame.K_DOWN, pygame.K_s, pygame.K_TAB):
            self.select_chart(self.chart_idx + 1)
        elif key in (pygame.K_LEFT, pygame.K_a):
            self.change_size(-1)
        elif key in (pygame.K_RIGHT, pygame.K_d):
            self.change_size(1)
        elif key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            self.popup, self.popup_table = "chart", False
        elif key == pygame.K_t:
            self.popup, self.popup_table = "chart", True
        elif key == pygame.K_e:
            self.export_chart()
        elif key == pygame.K_ESCAPE:
            self.go_home()
        return True

    def handle_chart_popup_key(self, key: int, char: str) -> bool:
        if char and char.isdigit() and 1 <= int(char) <= len(CHARTS):
            self.select_chart(int(char) - 1)
        elif key in (pygame.K_UP, pygame.K_w):
            self.select_chart(self.chart_idx - 1)
        elif key in (pygame.K_DOWN, pygame.K_s, pygame.K_TAB):
            self.select_chart(self.chart_idx + 1)
        elif key in (pygame.K_LEFT, pygame.K_a):
            self.change_size(-1)
        elif key in (pygame.K_RIGHT, pygame.K_d):
            self.change_size(1)
        elif key == pygame.K_t:
            self.popup_table = not self.popup_table
        elif key == pygame.K_e:
            self.export_chart()
        elif key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_KP_ENTER):
            self.popup = None
        return True

    def handle_stats_click(self, target) -> None:
        kind = target[0]
        if kind == "chart":
            if target[1] == self.chart_idx and self.popup is None:
                self.popup, self.popup_table = "chart", False
            self.select_chart(target[1])
        elif kind == "room":
            self.stat_size = self.stat_sizes()[target[1]]
        elif kind == "view":
            self.popup_table = target[1] == 1
        elif kind == "preview":
            self.popup, self.popup_table = "chart", False
        elif kind == "outside":
            self.popup = None

    # -------------------------------------------------------------- drawing
    def draw_stats(self) -> None:
        self.draw_header()
        self.draw_chart_list()
        self.draw_chart_preview()
        self.draw_dataset_card()
        self.draw_stats_footer()

    def draw_chart_list(self) -> None:
        r = self.r_left
        y = self.card(r, "CHARTS", ACCENT)
        for i, key in enumerate(CHARTS):
            item = pygame.Rect(r.left + S(14), y, r.width - S(28), S(ITEM_H) + S(4))
            selected = i == self.chart_idx
            if selected:
                self.selection(item, ACCENT)
            self.blit_text(str(i + 1), self.F.small, DIM, "midleft", (item.left + S(14), item.centery))
            font = self.F.body_b if selected else self.F.body
            title = self.fit(METRICS[key].title, font, item.width - S(48))
            self.blit_text(title, font, TEXT if selected else MUTED, "midleft", (item.left + S(36), item.centery))
            self.click_rects.append((item, ("chart", i)))
            y += S(ITEM_H) + S(6)
        y = self.divider(r, y)
        m = METRICS[self.chart_key]
        scale = "log scale: one grid line = ×10" if m.log else "linear scale"
        better = "lower is better" if m.better == "lower" else "higher is better"
        for line in (scale, better):
            self.blit_text(self.fit(line, self.F.small, r.width - S(40)), self.F.small, DIM, "topleft", (r.left + S(20), y))
            y += S(18)
        note = "Data: results/experiment.csv"
        self.blit_text(self.fit(note, self.F.small, r.width - S(40)), self.F.small, DIM, "bottomleft",
                       (r.left + S(20), r.bottom - S(12)))

    def room_control(self, pos: tuple[int, int], anchor: str = "center") -> pygame.Rect | None:
        sizes = self.stat_sizes()
        if not sizes:
            return None
        sel = sizes.index(self.stat_size) if self.stat_size in sizes else 0
        return self.segmented([f"{n}×{n}" for n in sizes], sel, pos, "room", anchor)

    def draw_chart_preview(self) -> None:
        r = self.r_board
        self.card(r)
        top = r.top + S(14)
        ctrl = self.room_control((r.centerx, top), "midtop")
        if ctrl is not None:
            self.blit_text("ROOM", self.F.caps, DIM, "midright", (ctrl.left - S(10), ctrl.centery))
        area = pygame.Rect(r.left + S(10), top + S(40), r.width - S(20), r.height - S(40) - S(14) - S(30))
        self.draw_chart_area(area)
        self.click_rects.insert(0, (area, ("preview",)))  # below the room control in click order
        hint = "Click or ENTER: larger panel with tooltips · T: table"
        self.blit_text(self.fit(hint, self.F.small, r.width - S(30)), self.F.small, DIM, "midbottom",
                       (r.centerx, r.bottom - S(12)))

    def draw_dataset_card(self) -> None:
        r = self.r_right
        y = self.card(r, "DATASET")
        ds = self.dataset
        if ds is None:
            for line in self.wrap("No experiment data yet. Run it once (about 15 minutes, resumable):", self.F.body,
                                  r.width - S(40), 3):
                self.blit_text(line, self.F.body, MUTED, "topleft", (r.left + S(20), y))
                y += S(21)
            self.blit_text("python -m robopush.experiment", self.F.small, ACCENT, "topleft", (r.left + S(20), y + S(6)))
            return
        y = self.row(r, y, "Runs", f"{len(ds.rows):,}")
        y = self.row(r, y, "Seeds per cell", str(ds.seeds))
        y = self.row(r, y, "Time limit", f"{ds.time_limit:g} s")
        hits = ds.limit_hits
        y = self.row(r, y, "Hit the limit", f"{hits} runs", WARN if hits else TEXT)
        shared, differ = ds.length_check()
        y = self.row(r, y, "Optimal lengths", "all agree" if not differ else f"{differ} differ", OK if not differ else BAD)
        y = self.divider(r, y)
        self.blit_text(f"FINDINGS · {self.stat_size}×{self.stat_size}", self.F.caps, DIM, "midtop", (r.centerx, y))
        y += S(22)
        bottom = r.bottom - S(10)
        for finding in ds.findings(self.stat_size):
            lines = self.wrap(finding, self.F.small, r.width - S(48), 4)
            if y + len(lines) * S(17) > bottom:
                break
            pygame.draw.circle(self.screen, ACCENT, (r.left + S(24), y + S(8)), S(3))
            for line in lines:
                self.blit_text(line, self.F.small, TEXT, "topleft", (r.left + S(34), y))
                y += S(17)
            y += S(6)

    def draw_stats_footer(self) -> None:
        r = self.r_move
        self.card(r, "NAVIGATE")
        self.key_grid([[S_PREV], [S_SMALLER, S_NEXT, S_LARGER]], r, r.top + S(38))

        r = self.r_ctrl
        self.card(r, "CONTROLS")
        self.key_grid([[S_OPEN, S_TABLE, S_EXPORT, S_DIGITS], [S_HOME, S_QUIT]], r, r.top + S(38))

        r = self.r_status
        y = self.card(r, "HOW TO READ")
        m = METRICS[self.chart_key]
        inner = r.width - S(32)
        self.blit_text(self.fit(m.title, self.F.head, inner), self.F.head, TEXT, "midtop", (r.centerx, y))
        y += S(28)
        for line in self.wrap(m.explain, self.F.small, inner, 3):
            self.blit_text(line, self.F.small, MUTED, "midtop", (r.centerx, y))
            y += S(17)
        self.draw_toast(r.centerx, r.bottom - S(10), inner)

    def draw_toast(self, cx: int, bottom: int, width: int) -> None:
        text, color, since = self.toast
        if text and pygame.time.get_ticks() - since < TOAST_MS:
            self.blit_text(self.fit(text, self.F.small, width), self.F.small, color, "midbottom", (cx, bottom))

    # ---------------------------------------------------------------- popup
    def draw_chart_popup(self) -> None:
        self.scrim()
        p = self.popup_rect()
        self.click_rects.append((self.screen.get_rect(), ("outside",)))  # a click outside closes it
        self.card(p)
        self.click_rects.append((p, ("inside",)))
        pad = S(24)
        m = METRICS[self.chart_key]
        title = f"{m.title} · {self.stat_size}×{self.stat_size} room"
        self.blit_text(f"CHART {self.chart_idx + 1} OF {len(CHARTS)}", self.F.caps, DIM, "topleft", (p.left + pad, p.top + S(16)))
        self.blit_text(title, self.F.title, TEXT, "topleft", (p.left + pad, p.top + S(34)))
        view = self.segmented(["CHART", "TABLE"], 1 if self.popup_table else 0, (p.right - pad, p.top + S(22)), "view",
                              "topright")
        ctrl = self.room_control((view.left - S(16), view.top), "topright")
        if ctrl is not None:
            self.blit_text("ROOM", self.F.caps, DIM, "midright", (ctrl.left - S(10), ctrl.centery))
        text_w = (ctrl.left if ctrl else view.left) - p.left - pad - S(30)
        y = p.top + S(72)
        for line in self.wrap(m.explain, self.F.body, max(S(200), text_w), 2):
            self.blit_text(line, self.F.body, MUTED, "topleft", (p.left + pad, y))
            y += S(21)
        keys_top = p.bottom - S(74)
        area = pygame.Rect(p.left + pad, y + S(12), p.width - 2 * pad, keys_top - S(28) - (y + S(12)))
        pygame.draw.line(self.screen, DIVIDER, (area.left, area.top - S(6)), (area.right, area.top - S(6)), max(1, S(1)))
        self.draw_chart_area(area, self.popup_table, clip=p)
        table_cap = Keycap("t", "T", "Chart" if self.popup_table else "Table", pygame.K_t)
        self.key_grid([[S_PREV, S_NEXT, S_SMALLER, S_LARGER, table_cap, S_EXPORT, S_CLOSE]], p, keys_top)
        self.draw_toast(p.centerx, keys_top - S(4), p.width - 2 * pad)
