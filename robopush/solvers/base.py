"""Common types shared by all solvers.

Every search is written as a generator:

    gen = bfs.search(level, live=True)   # yields one Progress per expansion
    result = run(gen)                    # or drive it step by step (live view)

With live=False the generator never yields, so run() costs nothing extra.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Generator
from dataclasses import dataclass, field
from time import perf_counter

from ..game import Direction
from ..level import Pos, State


class Heat:
    """How often each cell was occupied in the expanded states (exploration heatmap).

    `order` keeps the expanded states in expansion order (references only: the
    search already holds these states), so the heatmap can be rebuilt as it was
    at any moment of the search (see HeatCursor).
    """

    def __init__(self) -> None:
        self.player: Counter = Counter()
        self.boxes: Counter = Counter()
        self.states = 0
        self.order: list[State] = []

    def add(self, state: State) -> None:
        self.states += 1
        self.order.append(state)
        self.player[state.player] += 1
        for b in state.boxes:
            self.boxes[b] += 1


class HeatCursor:
    """Heatmap of the first n expanded states, moved incrementally with seek(n)."""

    def __init__(self, heat: Heat) -> None:
        self.heat = heat
        self.n = 0
        self.player: Counter = Counter()
        self.boxes: Counter = Counter()

    def seek(self, n: int) -> None:
        order = self.heat.order
        n = max(0, min(n, len(order)))
        if n < self.n // 2:  # far backwards: cheaper to start again
            self.n = 0
            self.player.clear()
            self.boxes.clear()
        while self.n < n:
            s = order[self.n]
            self.player[s.player] += 1
            for b in s.boxes:
                self.boxes[b] += 1
            self.n += 1
        while self.n > n:
            self.n -= 1
            s = order[self.n]
            self._drop(self.player, s.player)
            for b in s.boxes:
                self._drop(self.boxes, b)

    @staticmethod
    def _drop(counter: Counter, key) -> None:
        counter[key] -= 1
        if counter[key] <= 0:
            del counter[key]


@dataclass
class SearchResult:
    solver: str
    status: str  # "solved" | "unsolvable" | "limit"
    path: list[Direction] | None = None
    expanded: int = 0  # states taken out of the frontier
    generated: int = 0  # distinct states discovered
    elapsed: float = 0.0  # seconds
    heat: Heat | None = None
    pruned: int = 0  # successors discarded as deadlocks (pruning solvers only)
    peak_frontier: int = 0  # largest frontier size during the search (memory)

    @property
    def stored(self) -> int:
        """States kept in memory: BFS and A* remember every state they discover."""
        return self.generated

    @property
    def solved(self) -> bool:
        return self.status == "solved"

    @property
    def length(self) -> int | None:
        return len(self.path) if self.path is not None else None


@dataclass
class Progress:
    """Snapshot sent by a live search, once per expansion."""

    state: State  # state being expanded
    g: int
    h: int
    expanded: int
    generated: int
    frontier: int
    pruned: int = 0  # successors pruned so far (total)
    pruned_cells: tuple[Pos, ...] = ()  # where the pushes pruned in THIS expansion would have put a box

    @property
    def f(self) -> int:
        return self.g + self.h


SearchGen = Generator[Progress, None, SearchResult]


def run(gen: SearchGen) -> SearchResult:
    """Drive a search generator to completion and return its result."""
    try:
        while True:
            next(gen)
    except StopIteration as stop:
        return stop.value


@dataclass
class Limits:
    """Stops a search that runs too long (useful for BFS on big levels)."""

    time_limit: float | None = None  # seconds
    max_states: int | None = None
    _start: float = field(default_factory=perf_counter)

    def elapsed(self) -> float:
        return perf_counter() - self._start

    def exceeded(self, generated: int) -> bool:
        if self.max_states is not None and generated >= self.max_states:
            return True
        return self.time_limit is not None and self.elapsed() >= self.time_limit


def reconstruct(parent: dict[State, tuple[State, Direction] | None], goal: State) -> list[Direction]:
    path: list[Direction] = []
    node = parent[goal]
    while node is not None:
        prev, d = node
        path.append(d)
        node = parent[prev]
    path.reverse()
    return path
