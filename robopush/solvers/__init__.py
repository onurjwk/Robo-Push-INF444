"""Solver registry.

Each entry describes a search generator with the signature
    search(level, *, time_limit=None, max_states=None, heat=None, live=False)
Use solve(name, level, ...) to run it to completion, or drive SOLVERS[name].search
step by step for the live view.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from . import astar, bfs
from .base import Heat, Progress, SearchGen, SearchResult, run
from .heuristics import HEURISTICS


@dataclass(frozen=True)
class SolverSpec:
    label: str
    search: Callable[..., SearchGen]
    heuristic: str | None = None  # name in HEURISTICS, None for blind search
    prunes: bool = False  # discards deadlocked successors


SOLVERS: dict[str, SolverSpec] = {
    "bfs": SolverSpec("BFS", bfs.search),
    "astar_manhattan": SolverSpec("A* · Manhattan", partial(astar.search, heuristic="manhattan"), "manhattan"),
    "astar_matching": SolverSpec("A* · Matching", partial(astar.search, heuristic="matching"), "matching"),
    "astar_pruning": SolverSpec(
        "A* · Matching + pruning", partial(astar.search, heuristic="matching", prune=True), "matching", prunes=True
    ),
    "astar_walk": SolverSpec(
        "A* · Walk + pruning", partial(astar.search, heuristic="walk", prune=True), "walk", prunes=True
    ),
}

LABELS: dict[str, str] = {name: spec.label for name, spec in SOLVERS.items()}


def solve(name: str, level, **kwargs) -> SearchResult:
    spec = SOLVERS[name]
    result = run(spec.search(level, **kwargs))
    result.solver = spec.label
    return result


__all__ = ["HEURISTICS", "LABELS", "SOLVERS", "Heat", "Progress", "SearchResult", "SolverSpec", "run", "solve"]
