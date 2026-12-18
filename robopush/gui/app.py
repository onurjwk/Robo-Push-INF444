"""Interactive 2D interface (pygame-ce).

Scenes (breadcrumb in the header: HOME › PROBLEMS › level):
  - HOME: three sections, PROBLEMS / STATISTICS / ALGORITHMS (home.py)
  - MENU (= PROBLEMS): pick a sample level or build one from a seed (menu.py)
  - STATISTICS: charts of the experiment, pop-up panels (stats.py, charts.py)
  - ALGORITHMS: how each solver works, measured values (algorithms.py)
  - GAME, with modes:
      MANUAL   the user drives the robot with the arrow keys
      SOLVING  a solver runs in a background thread (Enter)
      LIVE     the search runs step by step on screen (L): the board shows the
               state being expanded, the heatmap fills up, g/h/f and counters
               update, pruned pushes are marked in red
      REPLAY   the solution found is replayed step by step

Overlays (toggle): dead cells (X) and exploration heatmap (H: robot / crates).
Pop-up: C compares the five solvers on the level (compare.py).

Layout (symmetric, same grid for both scenes):
    header:  title | level | mode badge
    middle:  LEVEL / STEP card | board | SOLVER card
    footer:  MOVE keys | STATUS / REPLAY / LIVE | CONTROLS keys
Every key is drawn as a pixel keycap (key name on the cap, action below it);
keycaps can also be clicked. Sizes are scaled for sharp HiDPI output (theme.S).
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter

import pygame

from ..analysis import METRICS
from ..game import Direction, is_solved, replay, step
from ..generator import generate
from ..level import Level, State, to_xsb
from ..solvers import LABELS, SOLVERS, Heat, Progress, SearchResult
from ..solvers.base import HeatCursor, SearchGen
from ..solvers.deadlock import dead_squares, deadlock_reason, push_deadlock
from ..solvers.heuristics import BOX_ONLY, HEURISTICS
from .algorithms import TOPICS, AlgoScene
from .charts import FIGURES_DIR, draw_marker
from .compare import CompareScene
from .home import HomeScene
from .menu import GenSettings, MenuScene
from .painter import Keycap, Painter, arrow_cap, fit_board
from .stats import StatsScene
from .theme import (
    ACCENT,
    BAD,
    BG,
    CARD,
    DEFAULT_SIZE,
    DIM,
    FOOTER_H,
    FPS,
    GAP,
    HEADER_H,
    ITEM_H,
    LEGEND_H,
    LIVE_C,
    MARGIN,
    MAX_TILE,
    MIN_SIZE,
    MUTED,
    OK,
    REPLAY_C,
    SIDE_W,
    TEXT,
    WARN,
    ZONE_W,
    S,
    enable_hidpi,
    get_scale,
    set_scale,
)

SOLVER_TIME_LIMIT = 60.0
LIVE_MAX_STATES = 2_000_000
SPEEDS_MS = [800, 400, 200, 100, 50, 20]  # replay: ms per step
LIVE_RATES = [2, 5, 15, 50, 200, 1000, 5000, 20000]  # live: expansions per second
GENERATED_DIR = Path(__file__).resolve().parents[2] / "levels" / "generated"
HEAT_MODES = ["off", "robot", "crates"]
ARROW_CHAR = {Direction.UP: "↑", Direction.DOWN: "↓", Direction.LEFT: "←", Direction.RIGHT: "→"}

# Physical key -> keycap id (for the "pressed" animation)
KEY_IDS = {
    pygame.K_UP: "up", pygame.K_w: "up", pygame.K_PLUS: "up", pygame.K_EQUALS: "up", pygame.K_KP_PLUS: "up",
    pygame.K_DOWN: "down", pygame.K_s: "down", pygame.K_MINUS: "down", pygame.K_KP_MINUS: "down",
    pygame.K_LEFT: "left", pygame.K_a: "left",
    pygame.K_RIGHT: "right", pygame.K_d: "right",
    pygame.K_RETURN: "enter", pygame.K_KP_ENTER: "enter",
    pygame.K_TAB: "tab",
    pygame.K_z: "z", pygame.K_BACKSPACE: "z", pygame.K_u: "z",
    pygame.K_r: "r",
    pygame.K_n: "n", pygame.K_PAGEDOWN: "n",
    pygame.K_p: "p", pygame.K_PAGEUP: "p",
    pygame.K_q: "q",
    pygame.K_m: "m",
    pygame.K_SPACE: "space",
    pygame.K_HOME: "home",
    pygame.K_END: "end",
    pygame.K_ESCAPE: "esc",
    pygame.K_l: "l",
    pygame.K_x: "x",
    pygame.K_h: "h",
    pygame.K_g: "g",
    pygame.K_e: "e",
    pygame.K_c: "c",
    pygame.K_t: "t",
}

KEY_DIRS = {
    pygame.K_UP: Direction.UP,
    pygame.K_w: Direction.UP,
    pygame.K_DOWN: Direction.DOWN,
    pygame.K_s: Direction.DOWN,
    pygame.K_LEFT: Direction.LEFT,
    pygame.K_a: Direction.LEFT,
    pygame.K_RIGHT: Direction.RIGHT,
    pygame.K_d: Direction.RIGHT,
}

K_UP_MOVE = arrow_cap(Direction.UP, "Up · W", pygame.K_UP)
K_LEFT_MOVE = arrow_cap(Direction.LEFT, "Left · A", pygame.K_LEFT)
K_DOWN_MOVE = arrow_cap(Direction.DOWN, "Down · S", pygame.K_DOWN)
K_RIGHT_MOVE = arrow_cap(Direction.RIGHT, "Right · D", pygame.K_RIGHT)
K_FASTER = arrow_cap(Direction.UP, "Faster · +", pygame.K_UP)
K_SLOWER = arrow_cap(Direction.DOWN, "Slower · −", pygame.K_DOWN)
K_BACK = arrow_cap(Direction.LEFT, "Back", pygame.K_LEFT)
K_FORWARD = arrow_cap(Direction.RIGHT, "Forward", pygame.K_RIGHT)
K_STEP = arrow_cap(Direction.RIGHT, "One step", pygame.K_RIGHT)
K_HOME = Keycap("home", "HOME", "First step", pygame.K_HOME)
K_END = Keycap("end", "END", "Last step", pygame.K_END)

K_UNDO = Keycap("z", "Z", "Undo", pygame.K_z)
K_RESTART = Keycap("r", "R", "Restart", pygame.K_r)
K_SAVE = Keycap("e", "E", "Save level", pygame.K_e)
K_PLAY = Keycap("space", "SPACE", "Play / Pause", pygame.K_SPACE)
K_PAUSE = Keycap("space", "SPACE", "Pause / Run", pygame.K_SPACE)
K_EXIT = Keycap("esc", "ESC", "Exit replay", pygame.K_ESCAPE)
K_CANCEL = Keycap("esc", "ESC", "Cancel", pygame.K_ESCAPE)

GLOBAL_ROW = [
    Keycap("enter", "ENTER", "Solve", pygame.K_RETURN),
    Keycap("l", "L", "Live search", pygame.K_l),
    Keycap("tab", "TAB", "Algorithm", pygame.K_TAB),
    Keycap("c", "C", "Compare", pygame.K_c),
    Keycap("m", "M", "Menu", pygame.K_m),
]


@dataclass
class Playback:
    result: SearchResult
    frames: list[State]
    pushes: list[int]  # cumulative pushes at each frame
    push_steps: list[int]  # frame indices where a push happens
    heuristic: str | None  # heuristic of the solver that found the path
    heat_cut: list[int]  # expanded states the search needed to reach each frame
    cursor: HeatCursor | None  # heatmap of the first heat_cut[index] expansions
    index: int = 0
    playing: bool = False


def heat_timeline(heat: Heat | None, frames: list[State]) -> list[int]:
    """For every frame of the solution: how many states had been expanded when
    the search expanded it (the goal is never expanded: it gets the total)."""
    if heat is None:
        return [0] * len(frames)
    wanted = set(frames)
    when: dict[State, int] = {}
    for i, s in enumerate(heat.order):
        if s in wanted and s not in when:
            when[s] = i + 1
            if len(when) == len(wanted):
                break
    cuts, last = [], 0
    for f in frames:
        last = max(last, when.get(f, len(heat.order)))
        cuts.append(last)
    return cuts


@dataclass
class LiveRun:
    solver: str  # key in SOLVERS
    gen: SearchGen
    heat: Heat
    progress: Progress | None = None
    paused: bool = False
    budget: float = 0.0
    started: float = 0.0


class App(HomeScene, MenuScene, StatsScene, AlgoScene, CompareScene, Painter):
    def __init__(
        self,
        levels: list[Level],
        *,
        solver: str = "astar_pruning",
        gen: GenSettings | None = None,
        open_level: int | None = None,
        open_seed: bool = False,
        start: str = "home",
        scale: float | None = None,
        generated_dir: Path = GENERATED_DIR,
        experiment_csv: Path | None = None,
        figures_dir: Path = FIGURES_DIR,
    ) -> None:
        system_scale = enable_hidpi()  # before the window exists
        pygame.init()
        pygame.display.set_caption("ROBO-PUSH")
        pygame.key.set_repeat(220, 70)
        size = self.setup_scale(scale if scale else system_scale, auto=not scale)
        self.screen = pygame.display.set_mode(size, pygame.RESIZABLE)
        self.init_painter()

        self.levels = levels
        self.generated_dir = generated_dir
        self.solver_keys = list(SOLVERS)
        self.solver_idx = self.solver_keys.index(solver) if solver in SOLVERS else 0
        self._h_cache: dict[tuple, int] = {}
        self.clock = pygame.time.Clock()
        self.speed_idx = 2
        self.live_speed = 3
        self.show_dead = False
        self.heat_mode = 0
        self.last_tick = 0
        self.message = ""
        self.message_color = MUTED
        self._solve_token = 0
        self._solve_lock = threading.Lock()
        self._solve_done: tuple[int, str, SearchResult | Exception] | None = None
        self._solve_started = 0
        self._solve_mode = "replay"  # "replay" | "background" | "store" (comparison run)
        self._solve_name = ""
        self.solving = False
        self.live: LiveRun | None = None
        self.playback: Playback | None = None
        self.runs: dict[str, SearchResult] = {}  # last result of each solver on this level
        self.gen = gen or GenSettings(seed=GenSettings.random_seed())
        self.seed: int | None = None  # seed of the current level if it is a generated one
        self.sample_idx: int | None = None  # index in self.samples otherwise
        self.has_game = False
        self.scene = "home"
        self.menu_tip = ""
        self.layout()
        self.init_menu()
        self.init_home()
        if experiment_csv is not None:
            self.init_stats(experiment_csv)
        else:
            self.init_stats()
        self.init_algos()
        self.figures_dir = figures_dir
        self.compare_sel = 0
        self.compare_cancelled = False
        if open_seed:
            self.open_seed(self.gen.seed, self.gen.size, self.gen.boxes)
        elif open_level is not None:
            self.load_sample(open_level % len(self.levels))
        elif start == "menu":
            self.open_menu()
        elif start == "stats":
            self.open_stats()
        elif start == "algos":
            self.open_algos()

    @staticmethod
    def setup_scale(scale: float, auto: bool) -> tuple[int, int]:
        """Pick the UI scale (shrunk if the screen is too small) and the window size."""
        try:
            desk_w, desk_h = pygame.display.get_desktop_sizes()[0]
        except (pygame.error, IndexError):
            desk_w, desk_h = (round(DEFAULT_SIZE[0] * scale), round(DEFAULT_SIZE[1] * scale))
        avail_w, avail_h = desk_w * 0.96, desk_h * 0.88
        if auto:
            scale = max(0.75, min(scale, avail_w / MIN_SIZE[0], avail_h / MIN_SIZE[1]))
        set_scale(scale)
        w = max(S(MIN_SIZE[0]), min(S(DEFAULT_SIZE[0]), int(avail_w)))
        h = max(S(MIN_SIZE[1]), min(S(DEFAULT_SIZE[1]), int(avail_h)))
        return w, h

    # ------------------------------------------------------------------ state
    def load_sample(self, idx: int) -> None:
        """Open a sample level (levels/ or a saved seed level)."""
        self.sample_idx = idx % len(self.samples)
        self.seed = None
        self.set_level(self.samples[self.sample_idx][0])

    def open_seed(self, seed: int, size: int, boxes: int) -> None:
        level = generate(seed, size, boxes)
        self.gen.seed, self.gen.size, self.gen.boxes = seed, size, boxes
        self.seed = seed
        self.sample_idx = None
        self.set_level(level)
        self.set_message(f"Seed level · code {self.gen.code}", ACCENT)

    def step_level(self, delta: int) -> None:
        """N / P: next or previous seed (same size and crates), or sample level."""
        if self.seed is not None:
            self.open_seed(max(0, self.seed + delta), self.gen.size, self.gen.boxes)
        else:
            self.load_sample((self.sample_idx or 0) + delta)

    def new_random(self) -> None:
        self.open_seed(GenSettings.random_seed(), self.gen.size, self.gen.boxes)

    def save_level(self) -> None:
        if self.seed is None:
            self.set_message("Only seed levels can be saved", WARN)
            return
        self.generated_dir.mkdir(parents=True, exist_ok=True)
        g = self.gen
        path = self.generated_dir / f"seed_{self.seed}_{g.size}x{g.size}_{g.boxes}.txt"
        path.write_text(to_xsb(self.level), encoding="utf-8")
        self.refresh_samples()
        self.set_message(f"Saved levels/generated/{path.name}", OK)

    def set_level(self, level: Level) -> None:
        self.cancel_search()
        if level is not getattr(self, "level", None):  # R (restart) keeps the solver runs
            self.runs = {}
            self._h_cache.clear()
        self.level = level
        self.dead = dead_squares(self.level)
        self.state = self.level.initial
        self.history: list[State] = []
        self.lurd: list[str] = []
        self.moves = 0
        self.pushes = 0
        self.set_message("")
        self.has_game = True
        self.scene = "game"

    def cancel_search(self) -> None:
        self._solve_token += 1  # a running batch solve sees it and stops
        self.solving = False
        self.live = None
        self.playback = None

    def set_message(self, text: str, color=MUTED) -> None:
        self.message = text
        self.message_color = color

    @property
    def solver_key(self) -> str:
        return self.solver_keys[self.solver_idx]

    @property
    def result(self) -> SearchResult | None:
        """Last run of the SELECTED solver on this level (TAB switches between runs)."""
        return self.runs.get(self.solver_key)

    @property
    def busy(self) -> bool:
        return self.solving or self.live is not None

    def shown_state(self) -> State:
        if self.live:
            return self.live.progress.state if self.live.progress else self.level.initial
        if self.playback:
            return self.playback.frames[self.playback.index]
        return self.state

    def current_heat(self) -> Heat | None:
        if self.live:
            return self.live.heat
        if self.playback:
            return self.playback.result.heat
        return self.result.heat if self.result else None

    def h_value(self, heuristic: str, state: State) -> int:
        key = (heuristic, state.boxes if heuristic in BOX_ONLY else state)
        if key not in self._h_cache:
            self._h_cache[key] = HEURISTICS[heuristic](self.level, state)
        return self._h_cache[key]

    def mode(self) -> tuple[str, tuple[int, int, int]]:
        if self.live:
            return ("PAUSED" if self.live.paused else "LIVE"), LIVE_C
        if self.solving:
            return "SOLVING", ACCENT
        if self.playback:
            return "REPLAY", REPLAY_C
        if is_solved(self.level, self.state):
            return "SOLVED", OK
        return "MANUAL", MUTED

    # ----------------------------------------------------------------- layout
    def layout(self) -> None:
        w, h = self.screen.get_size()
        m, gap = S(MARGIN), S(GAP)
        side, zone, footer = S(SIDE_W), S(ZONE_W), S(FOOTER_H)
        self.r_header = pygame.Rect(m, m, w - 2 * m, S(HEADER_H))
        mid_top = self.r_header.bottom + gap
        footer_top = h - m - footer
        mid_h = footer_top - gap - mid_top
        self.r_left = pygame.Rect(m, mid_top, side, mid_h)
        self.r_right = pygame.Rect(w - m - side, mid_top, side, mid_h)
        bx = self.r_left.right + gap
        self.r_board = pygame.Rect(bx, mid_top, self.r_right.left - gap - bx, mid_h)
        self.r_move = pygame.Rect(m, footer_top, zone, footer)
        self.r_ctrl = pygame.Rect(w - m - zone, footer_top, zone, footer)
        sx = self.r_move.right + gap
        self.r_status = pygame.Rect(sx, footer_top, self.r_ctrl.left - gap - sx, footer)

    def board_geometry(self) -> tuple[int, tuple[int, int]]:
        r = self.r_board
        area = pygame.Rect(r.left, r.top, r.width, r.height - S(LEGEND_H))
        tile, (ox, oy) = fit_board(self.level, area, S(MAX_TILE), S(16))
        return tile, (ox, oy + S(4))

    # ----------------------------------------------------------------- manual
    def manual_move(self, d: Direction) -> None:
        if is_solved(self.level, self.state):
            return
        result = step(self.level, self.state, d)
        if result is None:
            return
        self.history.append(self.state)
        self.state, pushed = result
        self.lurd.append(d.char.upper() if pushed else d.char)
        self.moves += 1
        self.pushes += pushed
        reason = push_deadlock(self.level, self.dead, self.state.boxes, d.apply(self.state.player)) if pushed else None
        if is_solved(self.level, self.state):
            nxt = "N: next seed" if self.seed is not None else "N: next level"
            self.set_message(f"Solved in {self.moves} moves!  ·  {nxt}", OK)
        elif reason:
            self.set_message(f"Deadlock ({reason}): no way to solve from here. Z: undo", BAD)
        else:
            self.set_message("")

    def undo(self) -> None:
        if not self.history:
            return
        prev = self.history.pop()
        self.lurd.pop()
        self.pushes -= prev.boxes != self.state.boxes
        self.moves -= 1
        self.state = prev
        self.set_message("")

    # ---------------------------------------------------------- solver: batch
    def start_solver(self, background: bool = False, name: str | None = None, store: bool = False,
                     time_limit: float = SOLVER_TIME_LIMIT) -> None:
        """Run a solver (default: the selected one) in a thread.

        background=False (Enter): replay the solution when it is found.
        background=True (TAB / H with the heatmap on): only record the run, so
        its heatmap can be shown; a replay in progress switches to the new
        solver's solution at the same step.
        store=True (compare pop-up): only record the run; the replay and the
        message are left alone.
        """
        if self.solving:
            return
        if background or store:
            self._solve_token += 1
        else:
            self.cancel_search()
        self.solving = True
        self._solve_mode = "store" if store else "background" if background else "replay"
        self._solve_started = pygame.time.get_ticks()
        token = self._solve_token
        level = self.level
        name = name or self.solver_key
        self._solve_name = name
        spec = SOLVERS[name]
        if not store:
            self.set_message(f"Running {spec.label}...", ACCENT)

        def work() -> None:
            # live=True only so the thread can notice a cancel between two expansions
            try:
                gen = spec.search(level, time_limit=time_limit, heat=Heat(), live=True)
                try:
                    n = 0
                    while True:
                        next(gen)
                        n += 1
                        if n % 512 == 0 and token != self._solve_token:
                            return  # cancelled: level changed, live search started...
                except StopIteration as stop:
                    outcome: SearchResult | Exception = stop.value
            except Exception as exc:
                outcome = exc
            with self._solve_lock:
                self._solve_done = (token, name, outcome)

        threading.Thread(target=work, daemon=True).start()

    def poll_solver(self) -> None:
        with self._solve_lock:
            done, self._solve_done = self._solve_done, None
        if done is None:
            return
        token, name, outcome = done
        if token != self._solve_token:
            return
        self.solving = False
        if isinstance(outcome, NotImplementedError):
            self.set_message(f"{LABELS[name]} is not implemented yet", WARN)
        elif isinstance(outcome, Exception):
            self.set_message(f"Error: {outcome}", WARN)
            self.compare_cancelled = True  # do not retry it in a loop
        elif self._solve_mode == "store":
            outcome.solver = SOLVERS[name].label
            self.runs[name] = outcome
        else:
            self.accept_result(name, outcome, background=self._solve_mode == "background")

    def make_playback(self, name: str, result: SearchResult, index: int = 0, playing: bool = True) -> Playback:
        frames = replay(self.level, result.path or [])
        pushes = [0]
        push_steps = []
        for i in range(1, len(frames)):
            pushed = frames[i].boxes != frames[i - 1].boxes
            pushes.append(pushes[-1] + pushed)
            if pushed:
                push_steps.append(i)
        cursor = HeatCursor(result.heat) if result.heat else None
        index = min(index, len(frames) - 1)
        heuristic = SOLVERS[name].heuristic
        return Playback(result, frames, pushes, push_steps, heuristic, heat_timeline(result.heat, frames), cursor,
                        index, playing and index < len(frames) - 1)

    def accept_result(self, name: str, result: SearchResult, background: bool = False) -> None:
        spec = SOLVERS[name]
        result.solver = spec.label
        self.runs[name] = result
        if not result.solved:
            reason = "no solution exists" if result.status == "unsolvable" else "search limit reached"
            self.set_message(f"{spec.label}: {reason}", WARN)
            return
        old = self.playback
        if background and old is None:  # heatmap only, stay in manual mode
            self.set_message(f"{spec.label}: {result.expanded:,} expanded states (H: heatmap)", OK)
            return
        if background and old is not None:  # same step, other solver
            self.playback = self.make_playback(name, result, old.index, old.playing)
        else:
            self.playback = self.make_playback(name, result)
        self.last_tick = pygame.time.get_ticks()
        self.set_message(f"{spec.label}: {result.length}-move solution", OK)

    def solver_changed(self) -> None:
        """TAB: show the selected solver's run (computed in the background if needed)."""
        name = self.solver_key
        res = self.runs.get(name)
        if self.playback is not None:
            if res is None:
                self.start_solver(background=True)  # the replay goes on meanwhile
            elif res.solved:
                pb = self.playback
                self.playback = self.make_playback(name, res, pb.index, pb.playing)
                self.set_message(f"{res.solver}: {res.length}-move solution", OK)
            else:
                self.set_message(f"{res.solver} found no solution: still replaying {self.playback.result.solver}", WARN)
        elif self.heat_mode and res is None:
            self.start_solver(background=True)

    # ----------------------------------------------------------- solver: live
    def start_live(self) -> None:
        self.cancel_search()
        name = self.solver_key
        heat = Heat()
        gen = SOLVERS[name].search(self.level, heat=heat, live=True, max_states=LIVE_MAX_STATES)
        self.live = LiveRun(name, gen, heat, started=perf_counter())
        if self.heat_mode == 0:
            self.heat_mode = 1
        self.set_message(f"Live {LABELS[name]}", LIVE_C)

    def live_step(self) -> bool:
        lr = self.live
        assert lr is not None
        try:
            lr.progress = next(lr.gen)
            return True
        except StopIteration as stop:
            self.live = None
            self.accept_result(lr.solver, stop.value)
            return False

    def tick_live(self, dt_ms: int) -> None:
        lr = self.live
        if lr is None or lr.paused:
            return
        lr.budget += LIVE_RATES[self.live_speed] * dt_ms / 1000
        n = int(lr.budget)
        lr.budget -= n
        deadline = perf_counter() + 0.012  # keep the UI responsive
        for _ in range(n):
            if not self.live_step():
                return
            if perf_counter() > deadline:
                lr.budget = 0
                return

    # --------------------------------------------------------------- playback
    def playback_step(self, delta: int) -> None:
        pb = self.playback
        if pb is None:
            return
        pb.index = max(0, min(len(pb.frames) - 1, pb.index + delta))
        if pb.index == len(pb.frames) - 1:
            pb.playing = False

    def tick_playback(self) -> None:
        pb = self.playback
        if pb is None or not pb.playing:
            return
        now = pygame.time.get_ticks()
        if now - self.last_tick >= SPEEDS_MS[self.speed_idx]:
            self.last_tick = now
            self.playback_step(1)

    # ----------------------------------------------------------------- events
    def handle_key(self, key: int, char: str = "") -> bool:
        if self.scene == "home" and not char and pygame.K_1 <= key <= pygame.K_3:  # clicked keycap
            char = chr(key)
        cap_id = KEY_IDS.get(key)
        if self.scene == "menu":
            if key == pygame.K_BACKSPACE:
                cap_id = "bksp"
            elif char.isdigit() or key == pygame.K_0:
                cap_id = "digits"
        elif self.scene == "home" and char in ("1", "2", "3"):
            cap_id = char
        elif self.scene in ("stats", "algos") and (char.isdigit() or key == pygame.K_1):
            cap_id = "digits"
            char = char or "1"
        if cap_id:
            self.pressed[cap_id] = pygame.time.get_ticks()
        if self.popup == "compare":
            return self.handle_compare_key(key)
        if self.scene == "home":
            return self.handle_home_key(key, char)
        if self.scene == "menu":
            return self.handle_menu_key(key, char)
        if self.scene == "stats":
            return self.handle_stats_key(key, char)
        if self.scene == "algos":
            return self.handle_algos_key(key, char)
        return self.handle_game_key(key)

    def handle_game_key(self, key: int) -> bool:
        if key == pygame.K_q:
            return False
        if key in (pygame.K_n, pygame.K_PAGEDOWN):
            self.step_level(1)
        elif key in (pygame.K_p, pygame.K_PAGEUP):
            self.step_level(-1)
        elif key == pygame.K_m:
            self.open_menu()
        elif key == pygame.K_TAB:
            if not self.busy:
                self.solver_idx = (self.solver_idx + 1) % len(self.solver_keys)
                self.solver_changed()
        elif key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.start_solver()
        elif key == pygame.K_l:
            self.start_live()
        elif key == pygame.K_x:
            self.show_dead = not self.show_dead
        elif key == pygame.K_h:
            self.heat_mode = (self.heat_mode + 1) % len(HEAT_MODES)
            if self.heat_mode and not self.busy and self.result is None and self.playback is None:
                self.start_solver(background=True)  # nothing to show yet: compute it
        elif key == pygame.K_g:
            self.new_random()
        elif key == pygame.K_c:
            self.open_compare()
        elif key == pygame.K_e:
            self.save_level()
        elif self.live is not None:
            self.handle_live_key(key)
        elif self.playback is not None:
            self.handle_playback_key(key)
        elif not self.solving:
            self.handle_manual_key(key)
        elif key == pygame.K_ESCAPE:  # cancel a batch solve
            self.cancel_search()
            self.set_message("Search cancelled", WARN)
        return True

    def handle_manual_key(self, key: int) -> None:
        if key in KEY_DIRS:
            self.manual_move(KEY_DIRS[key])
        elif key in (pygame.K_z, pygame.K_BACKSPACE, pygame.K_u):
            self.undo()
        elif key == pygame.K_r:
            self.set_level(self.level)
        elif key == pygame.K_ESCAPE:
            self.open_menu()

    def handle_live_key(self, key: int) -> None:
        lr = self.live
        assert lr is not None
        if key == pygame.K_SPACE:
            lr.paused = not lr.paused
        elif key == pygame.K_RIGHT:
            lr.paused = True
            self.live_step()
        elif key in (pygame.K_PLUS, pygame.K_EQUALS, pygame.K_KP_PLUS, pygame.K_UP):
            self.live_speed = min(len(LIVE_RATES) - 1, self.live_speed + 1)
        elif key in (pygame.K_MINUS, pygame.K_KP_MINUS, pygame.K_DOWN):
            self.live_speed = max(0, self.live_speed - 1)
        elif key == pygame.K_ESCAPE:
            self.live = None
            self.set_message("Live search cancelled", WARN)

    def handle_playback_key(self, key: int) -> None:
        pb = self.playback
        assert pb is not None
        if key == pygame.K_SPACE:
            if pb.index == len(pb.frames) - 1:
                pb.index = 0
            pb.playing = not pb.playing
            self.last_tick = pygame.time.get_ticks()
        elif key == pygame.K_RIGHT:
            pb.playing = False
            self.playback_step(1)
        elif key == pygame.K_LEFT:
            pb.playing = False
            self.playback_step(-1)
        elif key == pygame.K_HOME:
            pb.playing = False
            pb.index = 0
        elif key == pygame.K_END:
            pb.playing = False
            pb.index = len(pb.frames) - 1
        elif key in (pygame.K_PLUS, pygame.K_EQUALS, pygame.K_KP_PLUS, pygame.K_UP):
            self.speed_idx = min(len(SPEEDS_MS) - 1, self.speed_idx + 1)
        elif key in (pygame.K_MINUS, pygame.K_KP_MINUS, pygame.K_DOWN):
            self.speed_idx = max(0, self.speed_idx - 1)
        elif key in (pygame.K_ESCAPE, pygame.K_r):
            self.playback = None
            self.set_message("")

    def handle_click(self, pos: tuple[int, int]) -> bool:
        for rect, cap in self.key_rects:
            if rect.collidepoint(pos):
                return self.handle_key(cap.key)
        # last drawn = on top: a stepper arrow wins over the field row it sits on
        for rect, target in reversed(self.click_rects):
            if rect.collidepoint(pos):
                self.dispatch_click(target)
                return True
        return True

    def dispatch_click(self, target: tuple) -> None:
        kind = target[0]
        if kind == "inside":
            return
        if kind == "crumb":
            {"home": self.go_home, "menu": self.open_menu}[target[1]]()
        elif self.popup == "compare":
            self.handle_compare_click(target)
        elif self.scene == "home" and kind == "section":
            self.open_section(target[1])
        elif self.scene == "menu":
            self.handle_menu_click(target)
        elif self.scene == "stats":
            self.handle_stats_click(target)
        elif self.scene == "algos":
            self.handle_algos_click(target)
        elif kind == "solver" and not self.busy:
            self.solver_idx = target[1]
            self.solver_changed()

    # ----------------------------------------------------------------- header
    def header_info(self) -> tuple[list[tuple[str, str | None]], str, str, tuple[int, int, int]]:
        """(breadcrumb parts with their click target, current item, badge label, badge color)."""
        home = ("HOME", "home")
        if self.scene == "home":
            return [("HOME", None)], "Choose a section", "", ACCENT
        if self.scene == "menu":
            return [home, ("PROBLEMS", None)], "Choose a level", "", ACCENT
        if self.scene == "stats":
            return [home, ("STATISTICS", None)], METRICS[self.chart_key].title, "", ACCENT
        if self.scene == "algos":
            return [home, ("ALGORITHMS", None)], TOPICS[self.algo_idx].title, "", ACCENT
        if self.seed is not None:
            where = f"SEED · CODE {self.gen.code}"
        elif self.samples[self.sample_idx or 0][1]:
            where = "SAVED SEED"
        else:
            built_in = sum(1 for _l, saved in self.samples if not saved)
            where = f"SAMPLE {(self.sample_idx or 0) + 1} / {built_in}"
        label, color = self.mode()
        if label in ("SOLVING", "LIVE"):
            label += "." * (1 + pygame.time.get_ticks() // 400 % 3)
        return [home, ("PROBLEMS", "menu"), (where, None)], self.level.name, label, color

    def draw_header(self) -> None:
        r = self.r_header
        self.card(r)
        self.blit_text("ROBO-PUSH", self.F.title, ACCENT, "midleft", (r.left + S(22), r.centery))
        crumbs, name, label, color = self.header_info()

        # breadcrumb: earlier parts are links (hover: darker), the last one is where we are
        sep = "  ›  "
        widths = [self.F.caps.size(text)[0] for text, _t in crumbs]
        total = sum(widths) + self.F.caps.size(sep)[0] * (len(crumbs) - 1)
        x = r.centerx - total // 2
        mouse = pygame.mouse.get_pos()
        for i, ((text, target), w) in enumerate(zip(crumbs, widths)):
            rect = pygame.Rect(x, 0, w, self.F.caps.get_linesize())
            rect.bottom = r.centery - S(3)
            last = i == len(crumbs) - 1
            hover = target is not None and rect.inflate(S(8), S(8)).collidepoint(mouse)
            col = ACCENT if last else (TEXT if hover else DIM)
            self.blit_text(text, self.F.caps, col, "topleft", rect.topleft)
            if target is not None:
                self.click_rects.append((rect.inflate(S(8), S(8)), ("crumb", target)))
            x += w
            if not last:
                x += self.blit_text(sep, self.F.caps, DIM, "topleft", (x, rect.top)).width
        name = self.fit(name, self.F.head, r.width - 2 * S(SIDE_W))
        self.blit_text(name, self.F.head, TEXT, "midtop", (r.centerx, r.centery - S(4)))

        if label:
            self.blit_text(label, self.F.body_b, color, "midright", (r.right - S(22), r.centery))

    # ------------------------------------------------------------- left card
    def draw_left_card(self, state: State) -> None:
        if self.live:
            self.draw_node_card(state)
        elif self.playback:
            self.draw_step_card(state)
        else:
            self.draw_level_card(state)

    def target_rows(self, r: pygame.Rect, y: int, state: State) -> int:
        n = len(state.boxes)
        on = len(state.boxes & self.level.goals)
        y = self.row(r, y, "On target", f"{on} / {n}", OK if on == n else TEXT)
        self.bar(pygame.Rect(r.left + S(20), y + S(2), r.width - S(40), S(8)), on / n, OK)
        return y + S(18)

    def draw_level_card(self, state: State) -> None:
        r = self.r_left
        y = self.card(r, "LEVEL")
        lvl = self.level
        if self.seed is not None:
            y = self.row(r, y, "Seed", str(self.seed), ACCENT)
        else:
            y = self.row(r, y, "Name", lvl.name)
        y = self.row(r, y, "Grid", f"{lvl.width} × {lvl.height}")
        y = self.divider(r, y)
        y = self.target_rows(r, y, state)
        y = self.divider(r, y)
        y = self.row(r, y, "Moves", str(self.moves))
        y = self.row(r, y, "Pushes", str(self.pushes))
        reason = deadlock_reason(lvl, state, self.dead)
        y = self.row(r, y, "Deadlock", reason or "—", BAD if reason else TEXT)
        y = self.divider(r, y)
        y = self.row(r, y, "h · Manhattan", str(self.h_value("manhattan", state)))
        y = self.row(r, y, "h · Matching", str(self.h_value("matching", state)))
        self.row(r, y, "h · Walk", str(self.h_value("walk", state)))

    def draw_step_card(self, state: State) -> None:
        pb = self.playback
        assert pb is not None
        r = self.r_left
        y = self.card(r, "STEP", REPLAY_C)
        i, last = pb.index, len(pb.frames) - 1
        if i == 0:
            action = "Start"
        else:
            d = (pb.result.path or [])[i - 1]
            action = f"{'Push' if pb.pushes[i] > pb.pushes[i - 1] else 'Move'} {ARROW_CHAR[d]}"
        h = self.h_value(pb.heuristic, state) if pb.heuristic else 0
        y = self.row(r, y, "Action", action, WARN if action.startswith("Push") else TEXT)
        y = self.row(r, y, "g · cost so far", str(i))
        y = self.row(r, y, "h · estimate", str(h) if pb.heuristic else "0 (blind)")
        y = self.row(r, y, "f = g + h", str(i + h))
        y = self.row(r, y, "h* · true cost", str(last - i), OK)
        y = self.divider(r, y)
        y = self.target_rows(r, y, state)
        self.row(r, y, "Pushes", str(pb.pushes[i]))

    def draw_node_card(self, state: State) -> None:
        lr = self.live
        assert lr is not None
        r = self.r_left
        y = self.card(r, "EXPANDING NODE", LIVE_C)
        p = lr.progress
        spec = SOLVERS[lr.solver]
        y = self.row(r, y, "g · cost so far", str(p.g) if p else "—")
        y = self.row(r, y, "h · estimate", (str(p.h) if spec.heuristic else "0 (blind)") if p else "—")
        y = self.row(r, y, "f = g + h", str(p.f) if p else "—", LIVE_C)
        if spec.prunes:
            cut = len(p.pruned_cells) if p else 0
            y = self.row(r, y, "Pruned here", str(cut), BAD if cut else TEXT)
        y = self.divider(r, y)
        y = self.target_rows(r, y, state)
        y = self.divider(r, y)
        order = "lowest f first" if spec.heuristic else "breadth first (FIFO)"
        if spec.prunes:
            order += "; deadlocked pushes are never queued"
        for line in self.wrap(f"Order: {order}", self.F.small, r.width - S(40), 3):
            self.blit_text(line, self.F.small, DIM, "topleft", (r.left + S(20), y))
            y += S(18)

    # ------------------------------------------------------------ right card
    def draw_solver_card(self) -> None:
        r = self.r_right
        y = self.card(r, "SOLVER")
        for i, key in enumerate(self.solver_keys):
            item = pygame.Rect(r.left + S(14), y, r.width - S(28), S(ITEM_H) - S(2))
            selected = i == self.solver_idx
            if selected:
                self.selection(item, ACCENT)
            font = self.F.body_b if selected else self.F.body
            label = self.fit(LABELS[key], font, item.width - S(52))
            draw_marker(self.screen, key, (item.left + S(18), item.centery), S(4.5), CARD, ring=False)
            self.blit_text(label, font, TEXT if selected else MUTED, "midleft", (item.left + S(32), item.centery))
            if key in self.runs:  # already run on this level (TAB / C reuse it)
                done = self.runs[key].solved
                pygame.draw.circle(self.screen, OK if done else WARN, (item.right - S(14), item.centery), S(3))
            self.click_rects.append((item, ("solver", i)))
            y += S(ITEM_H)
        y = self.divider(r, y)

        if self.live:
            lr = self.live
            self.blit_text("LIVE SEARCH", self.F.caps, LIVE_C, "midtop", (r.centerx, y))
            y += S(24)
            p = lr.progress
            y = self.row(r, y, "Status", "Paused" if lr.paused else "Running", WARN if lr.paused else LIVE_C)
            y = self.row(r, y, "Expanded", f"{p.expanded:,}" if p else "0")
            y = self.row(r, y, "Generated", f"{p.generated:,}" if p else "0")
            if SOLVERS[lr.solver].prunes:
                y = self.row(r, y, "Pruned", f"{p.pruned:,}" if p else "0", BAD)
            y = self.row(r, y, "Frontier", f"{p.frontier:,}" if p else "0")
            self.row(r, y, "Speed", f"{LIVE_RATES[self.live_speed]:,} exp/s")
            return

        res = self.result
        title = f"LAST RUN · {res.solver.upper()}" if res and not self.solving else "LAST RUN"
        self.blit_text(self.fit(title, self.F.caps, r.width - S(40)), self.F.caps, DIM, "midtop", (r.centerx, y))
        y += S(24)
        if self.solving:
            secs = (pygame.time.get_ticks() - self._solve_started) / 1000
            dots = "." * (1 + pygame.time.get_ticks() // 400 % 3)
            self.blit_text("Searching" + dots, self.F.body_b, ACCENT, "midtop", (r.centerx, y + S(10)))
            self.blit_text(f"{secs:.1f} s  ·  ESC: cancel", self.F.body, MUTED, "midtop", (r.centerx, y + S(36)))
            return
        if res is None:
            self.blit_text("No run yet", self.F.body, MUTED, "midtop", (r.centerx, y + S(10)))
            self.blit_text("Enter: solve  ·  L: watch it live", self.F.small, DIM, "midtop", (r.centerx, y + S(36)))
            return
        status_color = {"solved": OK, "unsolvable": WARN, "limit": WARN}.get(res.status, TEXT)
        y = self.row(r, y, "Status", res.status.capitalize(), status_color)
        y = self.row(r, y, "Solution", f"{res.length} moves" if res.length is not None else "—")
        if self.playback:
            y = self.row(r, y, "Pushes", str(self.playback.pushes[-1]))
        y = self.row(r, y, "Expanded", f"{res.expanded:,}")
        y = self.row(r, y, "Generated", f"{res.generated:,}")
        y = self.row(r, y, "Pruned", f"{res.pruned:,}" if res.pruned else "—", BAD if res.pruned else TEXT)
        self.row(r, y, "Time", f"{res.elapsed * 1000:.2f} ms" if res.elapsed < 1 else f"{res.elapsed:.2f} s")

    # ------------------------------------------------------------------ board
    def heat_counts(self) -> tuple[dict, int] | None:
        """(visit counts, color scale max) of the heatmap to draw, or None.

        In replay the heatmap follows the step: it counts only the states the
        search had expanded when it reached the shown state, on the color scale
        of the full run (so it visibly fills up as the replay advances).
        """
        heat = self.current_heat()
        if self.heat_mode == 0 or heat is None:
            return None
        robot = HEAT_MODES[self.heat_mode] == "robot"
        full = heat.player if robot else heat.boxes
        top = max(full.values(), default=1)
        pb = self.playback
        if pb is not None and pb.cursor is not None and not self.live:
            pb.cursor.seek(pb.heat_cut[pb.index])
            return (pb.cursor.player if robot else pb.cursor.boxes), top
        return full, top

    def draw_board(self, state: State) -> None:
        self.board_frame(self.r_board)
        tile, origin = self.board_geometry()
        pruned = self.live.progress.pruned_cells if self.live and self.live.progress else ()
        self.draw_level(
            self.level,
            state,
            tile,
            origin,
            dead=self.dead if self.show_dead else None,
            heat=self.heat_counts(),
            pruned=pruned,
        )
        self.draw_board_legend()

    def draw_board_legend(self) -> None:
        """One centered line under the board explaining the active overlays."""
        parts: list[tuple[str, str]] = []  # (kind, text)
        if self.show_dead:
            parts.append(("dead", f"Dead cell ({len(self.dead)})"))
        if self.live and SOLVERS[self.live.solver].prunes:
            parts.append(("pruned", "Pruned push"))
        if self.heat_mode:
            heat = self.current_heat()
            what = "robot" if HEAT_MODES[self.heat_mode] == "robot" else "crate"
            pb = self.playback
            if heat is None:
                waiting = "computing…" if self.solving else "run a solver first"
                parts.append(("text", f"Heatmap: {waiting}"))
            elif pb is not None and pb.cursor is not None and not self.live:
                n = pb.heat_cut[pb.index]
                parts.append(("heat", f"{what} cells · {n:,} of {heat.states:,} expansions to reach this step"))
            else:
                parts.append(("heat", f"{what} cells in {heat.states:,} expanded states"))
        if not parts:
            parts.append(("text", "X: dead cells  ·  H: exploration heatmap"))

        extra = {"dead": S(20), "pruned": S(22), "heat": S(62), "text": 0}
        widths = [self.F.small.size(text)[0] + extra[kind] for kind, text in parts]
        total = sum(widths) + S(24) * (len(parts) - 1)
        x = self.r_board.centerx - total // 2
        cy = self.r_board.bottom - S(LEGEND_H) // 2 - S(4)
        for (kind, text), w in zip(parts, widths):
            if kind == "dead":
                self.dead_swatch(x, cy)
            elif kind == "pruned":
                self.pruned_swatch(x, cy)
            elif kind == "heat":
                self.heat_swatch(x, cy, S(50))
            color = DIM if kind == "text" else MUTED
            self.blit_text(text, self.F.small, color, "midleft", (x + extra[kind], cy))
            x += w + S(24)

    # ----------------------------------------------------------------- footer
    def draw_move_zone(self) -> None:
        r = self.r_move
        if self.live:
            self.card(r, "SPEED & STEP")
            rows = [[K_FASTER], [K_SLOWER, K_STEP]]
        elif self.playback:
            self.card(r, "STEP & SPEED")
            rows = [[K_HOME, K_FASTER, K_END], [K_BACK, K_SLOWER, K_FORWARD]]
        else:
            self.card(r, "MOVE & LEVELS")
            what = "seed" if self.seed is not None else "level"
            prev = Keycap("p", "P", f"Prev {what}", pygame.K_p)
            nxt = Keycap("n", "N", f"Next {what}", pygame.K_n)
            rows = [[prev, K_UP_MOVE, nxt], [K_LEFT_MOVE, K_DOWN_MOVE, K_RIGHT_MOVE]]
        self.key_grid(rows, r, r.top + S(38))

    def draw_control_zone(self) -> None:
        r = self.r_ctrl
        self.card(r, "CONTROLS")
        heat_label = {"off": "Heatmap", "robot": "Heat: robot", "crates": "Heat: crates"}[HEAT_MODES[self.heat_mode]]
        k_dead = Keycap("x", "X", "Dead cells", pygame.K_x)
        k_heat = Keycap("h", "H", heat_label, pygame.K_h)
        if self.live:
            top = [K_PAUSE, K_CANCEL, k_dead, k_heat]
        elif self.playback:
            top = [K_PLAY, K_EXIT, k_dead, k_heat]
        else:
            top = [K_UNDO, K_RESTART, k_dead, k_heat, K_SAVE]
        lit = {"x"} if self.show_dead else set()
        if self.heat_mode:
            lit.add("h")
        disabled = set() if self.seed is not None else {"e"}
        self.key_grid([top, GLOBAL_ROW], r, r.top + S(38), lit, disabled)

    def draw_status_zone(self) -> None:
        r = self.r_status
        pb = self.playback
        lr = self.live
        y = self.card(r, "LIVE" if lr else "REPLAY" if pb else "STATUS", LIVE_C if lr else DIM)
        inner_w = r.width - S(32)
        bottom = r.bottom

        msg = self.message or ("Push every crate onto a target." if not (pb or lr) else "")
        color = self.message_color if self.message else MUTED
        for line in self.wrap(msg, self.F.body_b, inner_w):
            self.blit_text(line, self.F.body_b, color, "midtop", (r.centerx, y))
            y += S(20)

        if lr is not None:
            p = lr.progress
            self.blit_text(f"{p.expanded if p else 0:,} expanded", self.F.head, TEXT, "midbottom", (r.centerx, bottom - S(50)))
            secs = perf_counter() - lr.started
            info = "Paused · → steps one node" if lr.paused else f"{secs:.1f} s · frontier {p.frontier if p else 1:,}"
            self.blit_text(self.fit(info, self.F.small, inner_w), self.F.small, MUTED, "midbottom", (r.centerx, bottom - S(28)))
            self.blit_text("Board = node being expanded", self.F.small, DIM, "midbottom", (r.centerx, bottom - S(10)))
            return

        if pb is not None:
            last = len(pb.frames) - 1
            self.blit_text(f"Step {pb.index} / {last}", self.F.head, TEXT, "midbottom", (r.centerx, bottom - S(50)))
            ticks = [s / last for s in pb.push_steps] if last else []
            bar = pygame.Rect(r.left + S(16), bottom - S(40), inner_w, S(10))
            self.bar(bar, pb.index / last if last else 1.0, REPLAY_C, ticks)
            state = "Playing" if pb.playing else ("Finished" if pb.index == last else "Paused")
            info = f"{state} · {SPEEDS_MS[self.speed_idx]} ms/step · ▲ push"
            self.blit_text(self.fit(info, self.F.small, inner_w), self.F.small, MUTED, "midbottom", (r.centerx, bottom - S(10)))
            return

        self.blit_text("HISTORY", self.F.caps, DIM, "midbottom", (r.centerx, bottom - S(58)))
        history = "".join(self.lurd) or "—"
        while len(history) > 1 and self.F.mono.size(history)[0] > inner_w:
            history = "…" + history[2:]
        self.blit_text(history, self.F.mono, TEXT, "midbottom", (r.centerx, bottom - S(34)))
        hint = self.fit("a–z move · A–Z push · G: new seed", self.F.small, inner_w)
        self.blit_text(hint, self.F.small, DIM, "midbottom", (r.centerx, bottom - S(10)))

    # ------------------------------------------------------------------- loop
    def draw(self) -> None:
        self.key_rects = []
        self.click_rects = []
        self.screen.fill(BG)
        scene = {"home": self.draw_home, "menu": self.draw_menu, "stats": self.draw_stats,
                 "algos": self.draw_algos}.get(self.scene, self.draw_game)
        scene()
        if self.popup:  # modal: only the pop-up's keys and click targets are active
            self.key_rects = []
            self.click_rects = []
            if self.popup == "chart" and self.scene == "stats":
                self.draw_chart_popup()
            elif self.popup == "compare" and self.scene == "game":
                self.draw_compare_popup()
            else:
                self.popup = None

    def draw_game(self) -> None:
        state = self.shown_state()
        self.draw_header()
        self.draw_left_card(state)
        self.draw_board(state)
        self.draw_solver_card()
        self.draw_move_zone()
        self.draw_status_zone()
        self.draw_control_zone()

    def resize(self, w: int, h: int) -> None:
        w = max(S(MIN_SIZE[0]), w)
        h = max(S(MIN_SIZE[1]), h)
        if (w, h) != self.screen.get_size():
            self.screen = pygame.display.set_mode((w, h), pygame.RESIZABLE)
        self.layout()

    def frame(self) -> bool:
        """Process events and draw one frame; returns False when the app should quit."""
        running = True
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                running = self.handle_key(event.key, event.unicode or "")
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                running = self.handle_click(event.pos)
            elif event.type == pygame.VIDEORESIZE:
                self.resize(event.w, event.h)
            if not running:
                return False
        if self.scene == "game":
            self.poll_solver()
            self.tick_compare()
            self.tick_live(self.clock.get_time())
            self.tick_playback()
        self.draw()
        pygame.display.flip()
        self.clock.tick(FPS)
        return True

    def run(self) -> None:
        w, h = self.screen.get_size()
        print(f"UI scale {get_scale():.2f}, window {w}x{h} px (use --scale to change)")
        while self.frame():
            pass
        pygame.quit()
