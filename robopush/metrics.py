"""Measurements of one solver run, shared by benchmark.py and experiment.py.

Per run:
  status, length          does it find a valid solution, and how long is it
  expanded                states taken out of the frontier (work)
  stored                  distinct states kept in memory (BFS and A* remember
                          every state they discover): space complexity
  peak_frontier           largest frontier (A*: stale heap entries included)
  pruned                  successors discarded as deadlocks
  time_s, us_per_exp      wall time, and time per expansion
  h0                      heuristic value of the start state (h0 / length = how
                          much of the true cost the heuristic "sees")
  b_star                  effective branching factor (Russell & Norvig): the b
                          of a uniform tree of depth d holding the same number
                          of nodes, N + 1 = 1 + b + b^2 + ... + b^d. Close to 1 =
                          the heuristic leads almost straight to the goal.
  mem_bytes               optional: peak bytes allocated (tracemalloc, slow)
"""

from __future__ import annotations

import tracemalloc

from .level import Level
from .solvers import SOLVERS, solve
from .solvers.heuristics import HEURISTICS

FIELDS = [
    "level", "size", "width", "height", "boxes", "seed", "solver", "status", "length",
    "expanded", "stored", "peak_frontier", "pruned", "time_s", "us_per_exp", "h0", "b_star",
]


def effective_branching(nodes: int, depth: int, tol: float = 1e-6) -> float | None:
    """Solve N + 1 = sum_{i=0..d} b^i for b (N = nodes generated, root excluded)."""
    if depth <= 0 or nodes <= 0:
        return None
    target = nodes + 1

    def total(b: float) -> float:
        if abs(b - 1.0) < 1e-12:
            return depth + 1.0
        return (b ** (depth + 1) - 1) / (b - 1)

    if total(1.0) >= target:  # fewer nodes than the path itself (BFS goal test at generation)
        return 1.0
    lo, hi = 1.0, 2.0
    while total(hi) < target:
        lo, hi = hi, hi * 2
    while hi - lo > tol:
        mid = (lo + hi) / 2
        if total(mid) < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def run_metrics(name: str, level: Level, time_limit: float | None = None, memory: bool = False) -> dict:
    """Run one solver on one level and return a CSV-ready row."""
    spec = SOLVERS[name]
    if memory:
        tracemalloc.start()
    res = solve(name, level, time_limit=time_limit)
    mem = None
    if memory:
        mem = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
    h0 = HEURISTICS[spec.heuristic](level, level.initial) if spec.heuristic else 0
    b_star = effective_branching(res.stored - 1, res.length) if res.solved and res.length else None
    row = {
        "level": level.name,
        "size": level.width if level.width == level.height else "",
        "width": level.width,
        "height": level.height,
        "boxes": len(level.initial.boxes),
        "seed": "",
        "solver": name,
        "status": res.status,
        "length": res.length if res.length is not None else "",
        "expanded": res.expanded,
        "stored": res.stored,
        "peak_frontier": res.peak_frontier,
        "pruned": res.pruned,
        "time_s": round(res.elapsed, 6),
        "us_per_exp": round(res.elapsed * 1e6 / res.expanded, 2) if res.expanded else "",
        "h0": h0,
        "b_star": round(b_star, 4) if b_star is not None else "",
    }
    if memory:
        row["mem_bytes"] = mem
    return row
