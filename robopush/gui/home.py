"""HOME screen: the first screen of the app, three sections side by side.

    PROBLEMS    (1) sample levels + seed generator, then the game screen
    STATISTICS  (2) results of the experiment, charts in pop-up panels
    ALGORITHMS  (3) how each solver works, with measured values

Footer: NAVIGATE keys | DATASET summary | SHORTCUTS keys.
"""

from __future__ import annotations

from dataclasses import dataclass

import pygame

from ..game import Direction
from ..generator import MAX_BOXES, MAX_SIZE
from ..level import parse_level
from .charts import draw_marker
from .painter import Keycap, arrow_cap
from .theme import ACCENT, AXIS, CARD, DIM, DIVIDER, GOAL, MUTED, SELECT_BG_WEAK, SOLVER_COLORS, TEXT, S

H_PREV = arrow_cap(Direction.LEFT, "Previous", pygame.K_LEFT)
H_NEXT = arrow_cap(Direction.RIGHT, "Next", pygame.K_RIGHT)
H_OPEN = Keycap("enter", "ENTER", "Open", pygame.K_RETURN)
H_QUIT = Keycap("q", "Q", "Quit", pygame.K_q)

ICON_LEVEL = parse_level("######\n#@ $.#\n######", "icon")


@dataclass(frozen=True)
class Section:
    key: str  # scene opened
    title: str
    text: str
    digit: str


SECTIONS = [
    Section("menu", "PROBLEMS", "Play a sample level or build one from a seed, then let each solver search it.", "1"),
    Section("stats", "STATISTICS", "Results of the experiment: states, time, memory and success rate, as charts.", "2"),
    Section("algos", "ALGORITHMS", "How BFS and A* work here: heuristics, deadlocks, cost, with measured values.", "3"),
]
SHORTCUTS = [Keycap(s.digit, s.digit, s.title.capitalize(), getattr(pygame, f"K_{s.digit}")) for s in SECTIONS]


class HomeScene:
    """Mixin for App: the home screen."""

    def init_home(self) -> None:
        self.home_sel = 0
        self._home_hover: int | None = None

    def open_section(self, idx: int) -> None:
        key = SECTIONS[idx].key
        self.home_sel = idx
        if key == "menu":
            self.open_menu()
        elif key == "stats":
            self.open_stats()
        else:
            self.open_algos()

    def go_home(self) -> None:
        self.cancel_search()
        self.popup = None
        self.scene = "home"
        self.reload_dataset()

    def handle_home_key(self, key: int, char: str) -> bool:
        if key == pygame.K_q:
            return False
        if char in ("1", "2", "3"):
            self.open_section(int(char) - 1)
        elif key in (pygame.K_LEFT, pygame.K_a, pygame.K_UP):
            self.home_sel = (self.home_sel - 1) % len(SECTIONS)
        elif key in (pygame.K_RIGHT, pygame.K_d, pygame.K_DOWN, pygame.K_TAB):
            self.home_sel = (self.home_sel + 1) % len(SECTIONS)
        elif key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            self.open_section(self.home_sel)
        return True

    # -------------------------------------------------------------- facts
    def section_facts(self, key: str) -> list[str]:
        ds = self.dataset
        if key == "menu":
            built_in = len(self.levels)
            saved = sum(1 for _l, s in self.samples if s)
            facts = [f"{built_in} sample levels" + (f" · {saved} saved seeds" if saved else ""),
                     f"Seed levels up to {MAX_SIZE}×{MAX_SIZE}, {MAX_BOXES} crates",
                     "Solve, replay, watch the search live"]
            if self.has_game:
                facts[-1] = f"In progress: {self.level.name}"
            return facts
        if key == "stats":
            if ds is None:
                return ["No experiment data yet", "python -m robopush.experiment"]
            rooms = " · ".join(f"{n}×{n}" for n in ds.sizes)
            return [f"{len(ds.rows):,} runs · {ds.seeds} seeds per cell", f"Rooms {rooms}", "6 charts · table view · PNG export"]
        return ["BFS · A* (Manhattan, Matching, Walk)", "Deadlock pruning (dead cells, 2×2)", "Complete? Optimal? Cost?"]

    # ------------------------------------------------------------ drawing
    def draw_home(self) -> None:
        self.draw_header()
        area = pygame.Rect(self.r_left.left, self.r_left.top, self.r_right.right - self.r_left.left, self.r_left.height)
        gap = self.r_board.left - self.r_left.right
        w = (area.width - 2 * gap) // 3
        rects = []
        for i in range(len(SECTIONS)):
            r = pygame.Rect(area.left + i * (w + gap), area.top, w, area.height)
            if i == len(SECTIONS) - 1:
                r.width = area.right - r.left
            rects.append(r)
        mouse = pygame.mouse.get_pos()
        hover = next((i for i, r in enumerate(rects) if r.collidepoint(mouse)), None) if pygame.mouse.get_focused() else None
        if hover is not None and hover != self._home_hover:  # the mouse entered a card: select it
            self.home_sel = hover
        self._home_hover = hover
        for i, (sec, r) in enumerate(zip(SECTIONS, rects)):
            self.draw_section_card(r, sec, i == self.home_sel)
            self.click_rects.append((r, ("section", i)))
        self.draw_home_footer()

    def draw_section_card(self, r: pygame.Rect, sec: Section, selected: bool) -> None:
        if selected:
            pygame.draw.rect(self.screen, SELECT_BG_WEAK, r, border_radius=S(12))
            pygame.draw.rect(self.screen, ACCENT, r, max(2, S(3)), border_radius=S(12))
        else:
            self.card(r)
        pad = S(22)
        icon_h = min(S(128), r.height // 3)
        icon = pygame.Rect(r.left + pad, r.top + S(22), r.width - 2 * pad, icon_h)
        {"menu": self.icon_problems, "stats": self.icon_statistics, "algos": self.icon_algorithms}[sec.key](icon)

        y = icon.bottom + S(18)
        self.blit_text(sec.title, self.F.title, TEXT, "midtop", (r.centerx, y))
        y += S(40)
        for line in self.wrap(sec.text, self.F.body, r.width - 2 * pad, 3):
            self.blit_text(line, self.F.body, MUTED, "midtop", (r.centerx, y))
            y += S(21)
        y += S(8)
        pygame.draw.line(self.screen, DIVIDER, (r.left + pad, y), (r.right - pad, y), max(1, S(1)))
        y += S(12)
        key_top = r.bottom - S(70)
        for fact in self.section_facts(sec.key):
            if y + S(18) > key_top - S(4):
                break
            self.blit_text(self.fit(fact, self.F.small, r.width - 2 * pad), self.F.small, DIM, "midtop", (r.centerx, y))
            y += S(19)
        cap = Keycap(sec.digit, sec.digit, "Open", getattr(pygame, f"K_{sec.digit}"))
        self.keycap(cap, r.centerx, key_top, lit=selected)

    # -------------------------------------------------------------- icons
    def icon_problems(self, r: pygame.Rect) -> None:
        """A tiny level drawn with the game's own pixel-art sprites."""
        lvl = ICON_LEVEL
        tile = max(16, min(r.width // (lvl.width + 1), r.height // (lvl.height + 1)))
        tile = max(16, (tile // 16) * 16)
        origin = (r.centerx - lvl.width * tile // 2, r.centery - lvl.height * tile // 2)
        self.draw_level(lvl, lvl.initial, tile, origin)

    def icon_statistics(self, r: pygame.Rect) -> None:
        """A small line chart in the solver colors (log-like growth)."""
        box = r.inflate(-r.width // 5, -S(10))
        line = max(1, S(1))
        for j in range(4):
            y = box.bottom - j * box.height // 3
            pygame.draw.line(self.screen, DIVIDER, (box.left, y), (box.right, y), line)
        pygame.draw.line(self.screen, AXIS, box.bottomleft, box.bottomright, max(1, S(2)))
        curves = {"bfs": 1.0, "astar_manhattan": 0.72, "astar_matching": 0.6, "astar_pruning": 0.45, "astar_walk": 0.33}
        for s, top in curves.items():
            pts = []
            for i in range(5):
                t = i / 4
                x = box.left + S(8) + t * (box.width - S(16))
                y = box.bottom - S(6) - (box.height - S(16)) * top * t**1.15
                pts.append((x, y))
            for a, b in zip(pts, pts[1:]):
                pygame.draw.aaline(self.screen, SOLVER_COLORS[s], a, b, max(1, S(2)))
            for p in pts[1::2]:
                draw_marker(self.screen, s, p, S(4), CARD)

    def icon_algorithms(self, r: pygame.Rect) -> None:
        """A search tree; one branch is followed down to the goal."""
        cx = r.centerx
        levels = 3
        dy = r.height // (levels + 1)
        rad = max(4, S(7))
        nodes = [[(cx, r.top + dy // 2)]]
        widths = [0, 0.55, 0.9]
        counts = [1, 3, 6]
        for d in (1, 2):
            span = r.width * widths[d] / 2
            row = []
            for i in range(counts[d]):
                x = cx - span + (2 * span * i / (counts[d] - 1))
                row.append((round(x), r.top + dy // 2 + d * dy))
            nodes.append(row)
        path = [0, 1, 3]  # index of the followed node on each level
        line = max(1, S(2))
        for d in (1, 2):
            for i, (x, y) in enumerate(nodes[d]):
                parent = nodes[d - 1][i * len(nodes[d - 1]) // len(nodes[d])]
                on_path = i == path[d] and nodes[d - 1].index(parent) == path[d - 1]
                pygame.draw.aaline(self.screen, ACCENT if on_path else AXIS, parent, (x, y), line)
        for d, row in enumerate(nodes):
            for i, (x, y) in enumerate(row):
                on_path = i == path[d]
                goal = d == 2 and on_path
                color = GOAL if goal else ACCENT if on_path else CARD
                pygame.draw.aacircle(self.screen, AXIS if not on_path else color, (x, y), rad + max(1, S(1)))
                pygame.draw.aacircle(self.screen, color, (x, y), rad)

    # ------------------------------------------------------------- footer
    def draw_home_footer(self) -> None:
        r = self.r_move
        self.card(r, "NAVIGATE")
        self.key_grid([[H_PREV, H_NEXT], [H_OPEN]], r, r.top + S(38))

        r = self.r_ctrl
        self.card(r, "SHORTCUTS")
        self.key_grid([SHORTCUTS, [H_QUIT]], r, r.top + S(38), lit={SECTIONS[self.home_sel].digit})

        r = self.r_status
        y = self.card(r, "DATASET")
        inner = r.width - S(32)
        ds = self.dataset
        if ds is None:
            self.blit_text("No experiment yet", self.F.head, TEXT, "midtop", (r.centerx, y + S(4)))
            hint = "python -m robopush.experiment  (≈ 15 min, resumable)"
            self.blit_text(self.fit(hint, self.F.small, inner), self.F.small, MUTED, "midtop", (r.centerx, y + S(34)))
            return
        self.blit_text(f"{len(ds.rows):,} runs", self.F.head, TEXT, "midtop", (r.centerx, y + S(4)))
        sub = f"{len(ds.sizes)} rooms · {ds.seeds} seeds · {len(ds.solvers)} solvers"
        self.blit_text(self.fit(sub, self.F.small, inner), self.F.small, MUTED, "midtop", (r.centerx, y + S(32)))
        limit = f"{ds.time_limit:g} s limit per run · {ds.limit_hits} runs hit it"
        self.blit_text(self.fit(limit, self.F.small, inner), self.F.small, MUTED, "midtop", (r.centerx, y + S(50)))
