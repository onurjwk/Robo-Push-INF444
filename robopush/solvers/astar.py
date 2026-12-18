"""A* search: the main engine of the project.

f(s) = g(s) + h(s), with g = number of moves so far and h an admissible,
consistent heuristic (see heuristics.py), so the first goal taken out of the
frontier is optimal.

Implementation notes:
  - frontier = binary heap of (f, h, tie, g, state); among equal f, states with
    the smaller h (closer to the goal) are expanded first, then FIFO order
  - g_best keeps the best known cost of each state; heap entries with a worse g
    are stale and skipped (lazy deletion)
  - Manhattan and Matching only depend on the boxes, so they are cached per
    box configuration; Walk also depends on the robot, so only its Matching
    part is cached and the rest is computed per state
  - with Walk, a successor whose h is DEAD (a box can never reach a goal) is
    dropped like a pruned one: no plan goes through it

Deadlock pruning (prune=True): a successor that pushes a box onto a dead
square, or freezes it in a 2x2 square of boxes/walls off goal, is discarded
before it ever enters the frontier (see deadlock.py). Such states can never
reach the goal, so pruning keeps A* optimal: it removes whole dead subtrees.
"""

from __future__ import annotations

import heapq
from itertools import count

from ..game import is_solved, successors
from ..level import Level, Pos
from .base import Heat, Limits, Progress, SearchGen, SearchResult, reconstruct, run
from .deadlock import dead_squares, push_deadlock
from .heuristics import DEAD, HEURISTICS, h_matching, h_walk

NAME = "A*"


def search(
    level: Level,
    *,
    heuristic: str = "matching",
    prune: bool = False,
    time_limit: float | None = None,
    max_states: int | None = None,
    heat: Heat | None = None,
    live: bool = False,
) -> SearchGen:
    limits = Limits(time_limit, max_states)
    h_fn = HEURISTICS[heuristic]
    h_cache: dict = {}

    def h(state) -> int:
        value = h_cache.get(state.boxes)
        if value is None:
            value = h_cache[state.boxes] = h_fn(level, state)
        return value

    if heuristic == "walk":
        def h(state) -> int:  # noqa: F811 - the Matching part is cached, the walking part is not
            m = h_cache.get(state.boxes)
            if m is None:
                m = h_cache[state.boxes] = h_matching(level, state)
            return h_walk(level, state, m)

    dead = dead_squares(level) if prune else frozenset()
    start = level.initial
    tie = count()
    h0 = h(start)
    frontier = [(h0, h0, next(tie), 0, start)]
    g_best = {start: 0}
    parent = {start: None}
    expanded = 0
    pruned = 0
    peak = 1

    def result(status: str, path=None) -> SearchResult:
        return SearchResult(NAME, status, path, expanded, len(g_best), limits.elapsed(), heat, pruned, peak)

    while frontier:
        _f, hs, _t, g, state = heapq.heappop(frontier)
        if g > g_best[state]:
            continue  # stale entry, a cheaper path was found later
        if is_solved(level, state):
            return result("solved", reconstruct(parent, state))

        expanded += 1
        if heat is not None:
            heat.add(state)

        ng = g + 1
        cut: list[Pos] = []
        for d, nxt, pushed in successors(level, state):
            if prune and pushed:
                box = d.apply(nxt.player)  # where the pushed box landed
                if push_deadlock(level, dead, nxt.boxes, box):
                    pruned += 1
                    cut.append(box)
                    continue
            if ng < g_best.get(nxt, ng + 1):
                hn = h(nxt)
                if hn >= DEAD:  # the heuristic proves a dead end
                    pruned += 1
                    if pushed:
                        cut.append(d.apply(nxt.player))
                    continue
                g_best[nxt] = ng
                parent[nxt] = (state, d)
                heapq.heappush(frontier, (ng + hn, hn, next(tie), ng, nxt))
        if len(frontier) > peak:
            peak = len(frontier)  # stale entries included: they do take memory

        if live:
            yield Progress(state, g, hs, expanded, len(g_best), len(frontier), pruned, tuple(cut))

        if limits.exceeded(len(g_best)):
            return result("limit")

    return result("unsolvable")


def solve(level: Level, **kwargs) -> SearchResult:
    return run(search(level, **kwargs))
