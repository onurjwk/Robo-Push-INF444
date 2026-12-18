"""ALGORITHMS screen: how each solver works, for the presentation's questions.

    left   SOLVERS + CONCEPTS   (BFS, four A* variants, heuristics, deadlocks)
    center the selected topic   (Idea · Frontier · Optimal? · Time / memory · ...)
    right  AT A GLANCE          properties, and values measured by the experiment
    footer NAVIGATE | TRY IT | CONTROLS

ENTER on a solver ("Try it") opens PROBLEMS with that solver selected.
"""

from __future__ import annotations

from dataclasses import dataclass

import pygame

from ..analysis import format_value
from ..game import Direction
from ..solvers import LABELS
from .charts import draw_marker
from .painter import Keycap, arrow_cap
from .theme import ACCENT, CARD, DIM, ITEM_H, MUTED, OK, TEXT, S

MEASURE_SIZE, MEASURE_BOXES = 8, 3

A_PREV = arrow_cap(Direction.UP, "Previous", pygame.K_UP)
A_NEXT = arrow_cap(Direction.DOWN, "Next", pygame.K_DOWN)
A_TRY = Keycap("enter", "ENTER", "Try it", pygame.K_RETURN)
A_DIGITS = Keycap("digits", "1-7", "Topic", pygame.K_1)
A_HOME = Keycap("esc", "ESC", "Home", pygame.K_ESCAPE)
A_QUIT = Keycap("q", "Q", "Quit", pygame.K_q)


@dataclass(frozen=True)
class Topic:
    title: str
    subtitle: str
    solver: str | None  # key in SOLVERS, None for a concept page
    sections: tuple[tuple[str, str], ...]
    glance: tuple[tuple[str, str], ...]


TOPICS = [
    Topic(
        "BFS", "Blind search · the baseline", "bfs",
        (
            ("Idea", "Explores in rings: all states 1 move from the start, then 2 moves, then 3… "
                     "The first solved state it meets is reached with the fewest moves."),
            ("Frontier", "FIFO queue. A visited set remembers every state already discovered, "
                         "so no state is queued twice."),
            ("Optimal?", "Yes, in moves: every move costs 1 and states leave the queue by depth. "
                         "Complete, since the state space is finite."),
            ("Time / memory", "O(b^d) states for branching factor b and solution depth d, and it keeps "
                              "all of them: memory grows as fast as time."),
            ("Here", "Goal test when a state is generated (one level earlier). No heuristic, so its "
                     "b* is the highest of the five solvers."),
        ),
        (("Complete", "yes"), ("Optimal", "yes (moves)"), ("Frontier", "FIFO queue"), ("Heuristic", "none"),
         ("Pruning", "no")),
    ),
    Topic(
        "A* · Manhattan", "Informed search · simple heuristic", "astar_manhattan",
        (
            ("Idea", "Always expands the state with the lowest f = g + h: g = moves made so far, "
                     "h = estimate of the moves still needed."),
            ("Heuristic", "For each crate, the Manhattan distance to its NEAREST target, summed. A push moves "
                          "one crate one cell, so h never overestimates."),
            ("Frontier", "Binary heap ordered by f (ties: smaller h first). Entries with an outdated g are "
                         "skipped when popped (lazy deletion)."),
            ("Optimal?", "Yes: h is admissible and consistent (one move changes h by at most 1), so the "
                         "first goal taken from the heap is optimal."),
            ("Weakness", "Two crates may count the same target, while each target takes one crate: "
                         "the estimate is often far too low."),
        ),
        (("Complete", "yes"), ("Optimal", "yes (moves)"), ("Frontier", "binary heap"), ("Heuristic", "Manhattan"),
         ("Pruning", "no")),
    ),
    Topic(
        "A* · Matching", "Informed search · stronger heuristic", "astar_matching",
        (
            ("Idea", "Same A*, better h: every crate gets its OWN target, and the assignment with the "
                     "smallest total Manhattan distance is used."),
            ("Heuristic", "Minimum-cost assignment, Hungarian algorithm, O(k³) for k crates. Always ≥ "
                          "Manhattan, and still a lower bound of the true cost."),
            ("Optimal?", "Yes, admissible and consistent. A larger admissible h makes A* expand fewer "
                         "states (up to ties): Matching dominates Manhattan."),
            ("Time / memory", "Fewer states, but each h costs more, so the time gain is smaller than the "
                              "state gain. h is cached per crate layout."),
            ("Example", "Two crates beside one target, the other target far away: Manhattan counts the "
                        "near target twice, Matching sends one crate to the far one."),
        ),
        (("Complete", "yes"), ("Optimal", "yes (moves)"), ("Frontier", "binary heap"), ("Heuristic", "Matching"),
         ("Pruning", "no")),
    ),
    Topic(
        "A* · Matching + pruning", "Matching + deadlock detection", "astar_pruning",
        (
            ("Idea", "A push that makes the level unsolvable is never queued: the whole dead subtree "
                     "below it disappears from the search."),
            ("Deadlocks", "Dead cell: a crate there can never reach a target (corners, walls without a "
                          "target). 2×2 block: crates and walls frozen together off target."),
            ("Optimal?", "Yes: both tests are sound, they only remove states that cannot lead to a "
                         "solution. Same solutions, less search."),
            ("Time / memory", "Dead cells are computed once per level (backward search from the targets); "
                              "each push then costs one extra test."),
            ("In the app", "Live view (L): red ghost crates are the pushes being pruned. Chart 5 shows the "
                           "states saved against plain Matching."),
        ),
        (("Complete", "yes"), ("Optimal", "yes (moves)"), ("Frontier", "binary heap"), ("Heuristic", "Matching"),
         ("Pruning", "dead cells, 2×2")),
    ),
    Topic(
        "A* · Walk + pruning", "Pushes AND walks in the estimate", "astar_walk",
        (
            ("Idea", "Matching already finds the number of pushes almost exactly, but more than half of "
                     "an optimal plan is walking. Walk adds the walking to h."),
            ("Robot term", "Before its next push the robot must walk next to SOME crate: Matching + that "
                           "walk. These moves are walks, so Matching never counted them."),
            ("Single crate", "Per level, a table gives the exact cost (walks + pushes, walls included) to "
                             "bring ONE crate alone onto a target. h is the max of both parts."),
            ("Optimal?", "Yes: the max of admissible, consistent heuristics is admissible and consistent. "
                         "A crate that can never reach a target gives h = dead: pruned."),
            ("Measured", "At the start h sees 57 % of the true cost, against 43 % for Matching "
                         "(experiment medians): fewer states, the lowest b*."),
        ),
        (("Complete", "yes"), ("Optimal", "yes (moves)"), ("Frontier", "binary heap"), ("Heuristic", "Walk"),
         ("Pruning", "dead cells, 2×2")),
    ),
    Topic(
        "Heuristics", "What makes A* fast and still optimal", None,
        (
            ("Admissible", "h never overestimates the true remaining cost h*. Then the first goal A* takes "
                           "out of the frontier is optimal."),
            ("Consistent", "h(s) ≤ cost(s, s') + h(s') for every move: f never decreases along a path, so "
                           "each state is closed only once."),
            ("Dominance", "If h2 ≥ h1 and both are admissible, A* with h2 expands no more states than with "
                          "h1 (up to ties). Matching ≥ Manhattan."),
            ("Measured", "b*: branching factor of a uniform tree with as many nodes, 1 = perfect. h0 / "
                         "length: share of the true cost seen at the start."),
            ("Limits", "Manhattan and Matching count pushes only and ignore the walls; Walk adds the "
                       "robot's walking, yet h stays well below the true cost."),
        ),
        (("Used by", "the 4 A* solvers"), ("Admissible", "all three"), ("Consistent", "all three"),
         ("Cost of h", "O(k) · O(k³) · +O(cells)")),
    ),
    Topic(
        "Deadlocks", "States from which no solution exists", None,
        (
            ("Why", "Most of a Sokoban search space is dead: a crate pushed into a corner never comes "
                    "out, but a plain search keeps exploring behind it."),
            ("Dead cells", "Static: pull a crate backwards from every target; cells it never reaches are "
                           "dead. Computed once per level."),
            ("Frozen 2×2", "Dynamic: a square of crates and walls can no longer move; if one of its crates "
                           "is off target, the level is lost."),
            ("Sound", "Each test only rejects real dead ends, so optimality is kept. Not every deadlock "
                      "is found (crates blocking each other along a wall)."),
            ("In the app", "X shows the dead cells of the level. In manual play, a deadlocking push is "
                           "reported at once (Z: undo)."),
        ),
        (("Used by", "A* + pruning"), ("Dead cells", "once per level"), ("2×2 test", "at each push"),
         ("Sound", "yes")),
    ),
]


class AlgoScene:
    """Mixin for App: the algorithms screen."""

    def init_algos(self) -> None:
        self.algo_idx = 0

    def open_algos(self) -> None:
        self.cancel_search()
        self.scene = "algos"
        self.reload_dataset()

    def try_topic(self) -> None:
        topic = TOPICS[self.algo_idx]
        if topic.solver is None:
            return
        self.solver_idx = self.solver_keys.index(topic.solver)
        self.open_menu()
        self.menu_tip = f"{LABELS[topic.solver]} selected · pick a level"

    def handle_algos_key(self, key: int, char: str) -> bool:
        if key == pygame.K_q:
            return False
        if char and char.isdigit() and 1 <= int(char) <= len(TOPICS):
            self.algo_idx = int(char) - 1
        elif key in (pygame.K_UP, pygame.K_w, pygame.K_LEFT):
            self.algo_idx = (self.algo_idx - 1) % len(TOPICS)
        elif key in (pygame.K_DOWN, pygame.K_s, pygame.K_RIGHT, pygame.K_TAB):
            self.algo_idx = (self.algo_idx + 1) % len(TOPICS)
        elif key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.try_topic()
        elif key == pygame.K_ESCAPE:
            self.go_home()
        return True

    def handle_algos_click(self, target) -> None:
        if target[0] == "topic":
            if target[1] == self.algo_idx:
                self.try_topic()
            else:
                self.algo_idx = target[1]

    # -------------------------------------------------------------- drawing
    def draw_algos(self) -> None:
        self.draw_header()
        self.draw_topic_list()
        self.draw_topic()
        self.draw_glance()
        self.draw_algos_footer()

    def draw_topic_list(self) -> None:
        r = self.r_left
        y = self.card(r, "SOLVERS", ACCENT)
        for i, topic in enumerate(TOPICS):
            if i > 0 and topic.solver is None and TOPICS[i - 1].solver is not None:
                y += S(6)
                self.blit_text("CONCEPTS", self.F.caps, DIM, "midtop", (r.centerx, y))
                y += S(24)
            item = pygame.Rect(r.left + S(14), y, r.width - S(28), S(ITEM_H) + S(4))
            selected = i == self.algo_idx
            if selected:
                self.selection(item, ACCENT)
            mark = (item.left + S(20), item.centery)
            if topic.solver:
                draw_marker(self.screen, topic.solver, mark, S(5), CARD, ring=False)
            else:
                pygame.draw.circle(self.screen, DIM, mark, S(3))
            font = self.F.body_b if selected else self.F.body
            title = self.fit(topic.title, font, item.width - S(48))
            self.blit_text(title, font, TEXT if selected else MUTED, "midleft", (item.left + S(36), item.centery))
            self.click_rects.append((item, ("topic", i)))
            y += S(ITEM_H) + S(6)

    def draw_topic(self) -> None:
        r = self.r_board
        self.card(r)
        topic = TOPICS[self.algo_idx]
        pad = S(24)
        y = r.top + S(18)
        x = r.left + pad
        if topic.solver:
            draw_marker(self.screen, topic.solver, (x + S(7), y + S(15)), S(7), CARD, ring=False)
            x += S(24)
        self.blit_text(self.fit(topic.title, self.F.title, r.right - pad - x), self.F.title, TEXT, "topleft", (x, y))
        y += S(36)
        self.blit_text(self.fit(topic.subtitle, self.F.body, r.width - 2 * pad), self.F.body, MUTED, "topleft",
                       (r.left + pad, y))
        y += S(32)
        head_w = S(112)
        text_x = r.left + pad + head_w
        text_w = r.right - pad - text_x
        line_h = S(18)
        gap = S(12)
        space = r.bottom - S(10) - y
        # the longest wrapping that fits the card (narrow window: texts are cut with "…")
        for max_lines in (4, 3, 2):
            wrapped = [self.wrap(text, self.F.small, text_w, max_lines) for _h, text in topic.sections]
            if sum(len(w) * line_h + gap for w in wrapped) - gap <= space:
                break
        for (head, _text), lines in zip(topic.sections, wrapped):
            if y + len(lines) * line_h > r.bottom - S(10):
                break
            self.blit_text(head.upper(), self.F.caps, ACCENT, "topleft", (r.left + pad, y + S(2)))
            for line in lines:
                self.blit_text(line, self.F.small, TEXT, "topleft", (text_x, y))
                y += line_h
            y += gap

    def measured_rows(self, topic: Topic) -> list[tuple[str, str]]:
        ds = self.dataset
        if ds is None or MEASURE_BOXES not in ds.boxes(MEASURE_SIZE):
            return []
        n, k = MEASURE_SIZE, MEASURE_BOXES
        if topic.solver:
            s = topic.solver
            return [
                ("Expanded", format_value("expanded", ds.point("expanded", n, k, s))),
                ("Time", format_value("time", ds.point("time", n, k, s))),
                ("In memory", format_value("memory", ds.point("memory", n, k, s))),
                ("b*", format_value("bstar", ds.point("bstar", n, k, s))),
                ("Solved", format_value("solved", ds.point("solved", n, k, s))),
            ]

        def ratio(r):
            return r["h0"] / r["length"] if r["h0"] is not None and r["length"] else None

        if topic.title == "Heuristics":
            rows = []
            for s, name in (("astar_manhattan", "Manhattan"), ("astar_matching", "Matching")):
                v = ds.median_of(n, k, s, ratio)
                rows.append((f"h0/len · {name}", f"{v:.2f}" if v is not None else "—"))
            for s, name in (("astar_manhattan", "Manhattan"), ("astar_matching", "Matching")):
                rows.append((f"b* · {name}", format_value("bstar", ds.point("bstar", n, k, s))))
            return rows
        pruned = ds.median_of(n, k, "astar_pruning", lambda r: r["pruned"])
        _shared, differ = ds.length_check()
        return [
            ("Pruned pushes", f"{pruned:,.0f}" if pruned is not None else "—"),
            ("States saved", format_value("pruning", ds.point("pruning", n, k, "astar_pruning"))),
            ("Solutions changed", "none" if not differ else str(differ)),
        ]

    def draw_glance(self) -> None:
        r = self.r_right
        y = self.card(r, "AT A GLANCE")
        topic = TOPICS[self.algo_idx]
        for label, value in topic.glance:
            y = self.row(r, y, label, value, OK if value.startswith("yes") or value == "both" else TEXT)
        y = self.divider(r, y)
        self.blit_text(f"MEASURED · {MEASURE_SIZE}×{MEASURE_SIZE}, {MEASURE_BOXES} CRATES", self.F.caps, DIM,
                       "midtop", (r.centerx, y))
        y += S(24)
        rows = self.measured_rows(topic)
        if not rows:
            self.blit_text("No experiment data yet", self.F.small, MUTED, "midtop", (r.centerx, y))
            return
        for label, value in rows:
            if y + S(26) > r.bottom - S(26):
                break
            y = self.row(r, y, label, value)
        self.blit_text("median of the seeds · see STATISTICS", self.F.small, DIM, "midbottom",
                       (r.centerx, r.bottom - S(10)))

    def draw_algos_footer(self) -> None:
        r = self.r_move
        self.card(r, "NAVIGATE")
        self.key_grid([[A_PREV], [A_NEXT]], r, r.top + S(38))

        topic = TOPICS[self.algo_idx]
        r = self.r_ctrl
        self.card(r, "CONTROLS")
        self.key_grid([[A_TRY, A_DIGITS], [A_HOME, A_QUIT]], r, r.top + S(38),
                      disabled=set() if topic.solver else {"enter"})

        r = self.r_status
        y = self.card(r, "TRY IT")
        inner = r.width - S(32)
        if topic.solver:
            head = f"Try {topic.title}"
            text = "ENTER opens PROBLEMS with this solver selected. Pick a level: ENTER solves it, L shows the search live."
        else:
            head = "Concept page"
            text = ("In the game: H shows the heatmap of the explored states, "
                    "C compares the five solvers.") if topic.title == "Heuristics" else \
                   "In the game: X shows the dead cells; L with A* + pruning shows the pruned pushes in red."
        self.blit_text(self.fit(head, self.F.head, inner), self.F.head, TEXT, "midtop", (r.centerx, y))
        y += S(28)
        for line in self.wrap(text, self.F.small, inner, 3):
            self.blit_text(line, self.F.small, MUTED, "midtop", (r.centerx, y))
            y += S(17)
