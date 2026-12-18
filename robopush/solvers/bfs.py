"""Breadth-first search: the baseline. Optimal in number of moves (unit costs)."""

from __future__ import annotations

from collections import deque

from ..game import is_solved, successors
from ..level import Level
from .base import Heat, Limits, Progress, SearchGen, SearchResult, reconstruct, run

NAME = "BFS"


def search(
    level: Level,
    *,
    time_limit: float | None = None,
    max_states: int | None = None,
    heat: Heat | None = None,
    live: bool = False,
) -> SearchGen:
    limits = Limits(time_limit, max_states)
    start = level.initial
    if is_solved(level, start):
        return SearchResult(NAME, "solved", [], 0, 1, limits.elapsed(), heat)

    parent = {start: None}
    depth = {start: 0}
    frontier = deque([start])
    expanded = 0
    peak = 1

    while frontier:
        state = frontier.popleft()
        expanded += 1
        if heat is not None:
            heat.add(state)
        if live:
            yield Progress(state, depth[state], 0, expanded, len(parent), len(frontier))
        for d, nxt, _pushed in successors(level, state):
            if nxt in parent:
                continue
            parent[nxt] = (state, d)
            depth[nxt] = depth[state] + 1
            # Goal test at generation is still optimal for BFS with unit costs.
            if is_solved(level, nxt):
                path = reconstruct(parent, nxt)
                return SearchResult(NAME, "solved", path, expanded, len(parent), limits.elapsed(), heat, 0, peak)
            frontier.append(nxt)
        if len(frontier) > peak:
            peak = len(frontier)
        if limits.exceeded(len(parent)):
            return SearchResult(NAME, "limit", None, expanded, len(parent), limits.elapsed(), heat, 0, peak)

    return SearchResult(NAME, "unsolvable", None, expanded, len(parent), limits.elapsed(), heat, 0, peak)


def solve(level: Level, **kwargs) -> SearchResult:
    return run(search(level, **kwargs))
