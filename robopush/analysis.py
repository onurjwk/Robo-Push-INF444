"""Aggregation of the experiment CSV (no pygame here: used by the GUI and plots.py).

Censored data: a run that hit the time limit is kept, but its numbers (states,
time, memory) are only LOWER BOUNDS of what the solver would have needed. A
median over such a cell is exact only if every censored value lies above it;
otherwise it is a lower bound too and is flagged `censored` (drawn hollow, "≥").
"""

from __future__ import annotations

import csv
import json
import statistics
from dataclasses import dataclass, field
from pathlib import Path

from .solvers import LABELS, SOLVERS

ROOT = Path(__file__).resolve().parent.parent
EXPERIMENT_CSV = ROOT / "results" / "experiment.csv"


@dataclass
class Point:
    boxes: int
    value: float | None  # None: no data
    censored: bool = False  # the value is a lower bound
    n: int = 0  # runs behind the value
    runs: int = 0  # runs in the cell (n < runs: some runs could not be used)


@dataclass(frozen=True)
class Metric:
    key: str
    title: str  # chart title
    unit: str  # axis unit
    log: bool  # log scale
    better: str  # "lower" | "higher"
    explain: str  # how to read it


METRICS: dict[str, Metric] = {
    "expanded": Metric("expanded", "Explored states", "states expanded (median)", True, "lower",
                       "How much work each solver does: states taken out of the frontier. Log scale: one grid line = 10x."),
    "time": Metric("time", "Run time", "milliseconds (median)", True, "lower",
                   "Wall time per level. Matching costs more per state than Manhattan, so fewer states is not always faster."),
    "memory": Metric("memory", "Memory", "states kept in memory (median)", True, "lower",
                     "Space complexity: BFS and A* keep every state they discover. Bytes per state measured with tracemalloc."),
    "solved": Metric("solved", "Solved in time", "% of levels solved within the limit", False, "higher",
                     "Share of the seeds solved before the time limit. Where it drops, the search space has exploded."),
    "pruning": Metric("pruning", "Pruning effect", "% fewer states than A* · Matching", False, "higher",
                      "Deadlock pruning vs the same A* without it, seed by seed (median). Same solutions, less search."),
    "bstar": Metric("bstar", "Heuristic quality", "effective branching factor b* (median)", False, "lower",
                    "b* of a uniform tree with as many nodes: closer to 1 means the heuristic leads more directly to the goal."),
}
CHARTS = list(METRICS)


def metric_solvers(metric: str, solvers: list[str]) -> list[str]:
    """Series of a chart: the pruning effect is a single series (pruning vs Matching)."""
    return [s for s in solvers if s == "astar_pruning"] if metric == "pruning" else solvers


@dataclass
class Dataset:
    rows: list[dict]
    meta: dict = field(default_factory=dict)
    _cells: dict = field(default_factory=dict, repr=False)
    _points: dict = field(default_factory=dict, repr=False)

    # ------------------------------------------------------------- loading
    @classmethod
    def load(cls, path: Path = EXPERIMENT_CSV) -> Dataset | None:
        if not path.exists():
            return None
        with path.open(newline="", encoding="utf-8") as f:
            rows = [_parse(r) for r in csv.DictReader(f)]
        if not rows:
            return None
        meta_file = path.with_name(path.stem + "_meta.json")
        meta = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.exists() else {}
        return cls(rows, meta)

    # ---------------------------------------------------------- dimensions
    @property
    def sizes(self) -> list[int]:
        return sorted({r["size"] for r in self.rows})

    def boxes(self, size: int) -> list[int]:
        return sorted({r["boxes"] for r in self.rows if r["size"] == size})

    @property
    def solvers(self) -> list[str]:
        present = {r["solver"] for r in self.rows}
        return [s for s in SOLVERS if s in present]

    @property
    def seeds(self) -> int:
        return len({r["seed"] for r in self.rows})

    @property
    def time_limit(self) -> float:
        return float(self.meta.get("time_limit", max(r["time_s"] for r in self.rows)))

    @property
    def limit_hits(self) -> int:
        return sum(r["status"] == "limit" for r in self.rows)

    def bytes_per_state(self, solver: str) -> float | None:
        return self.meta.get("bytes_per_state", {}).get(solver)

    def megabytes(self, solver: str, states: float) -> float | None:
        """Memory estimate from the tracemalloc calibration of the experiment."""
        bps = self.bytes_per_state(solver)
        return states * bps / 1e6 if bps else None

    def cell(self, size: int, boxes: int, solver: str) -> list[dict]:
        if not self._cells:
            for r in self.rows:
                self._cells.setdefault((r["size"], r["boxes"], r["solver"]), []).append(r)
        return self._cells.get((size, boxes, solver), [])

    # -------------------------------------------------------------- series
    def series(self, metric: str, size: int, solver: str) -> list[Point]:
        return [self.point(metric, size, k, solver) for k in self.boxes(size)]

    def point(self, metric: str, size: int, boxes: int, solver: str) -> Point:
        key = (metric, size, boxes, solver)
        if key not in self._points:
            self._points[key] = self._point(metric, size, boxes, solver)
        return self._points[key]

    def _point(self, metric: str, size: int, boxes: int, solver: str) -> Point:
        runs = self.cell(size, boxes, solver)
        if not runs:
            return Point(boxes, None)
        if metric == "solved":
            ok = sum(r["status"] == "solved" for r in runs)
            return Point(boxes, 100.0 * ok / len(runs), False, len(runs), len(runs))
        if metric == "bstar":  # solved runs only (b* needs the solution length)
            vals = [r["b_star"] for r in runs if r["b_star"] is not None]
            return Point(boxes, statistics.median(vals) if vals else None, False, len(vals), len(runs))
        if metric == "pruning":  # seeds solved by both solvers
            base = {r["seed"]: r for r in self.cell(size, boxes, "astar_matching")}
            gains = [
                100.0 * (1 - r["expanded"] / base[r["seed"]]["expanded"])
                for r in runs
                if r["status"] == "solved" and r["seed"] in base and base[r["seed"]]["status"] == "solved"
                and base[r["seed"]]["expanded"]
            ]
            return Point(boxes, statistics.median(gains) if gains else None, False, len(gains), len(runs))
        key = {"expanded": "expanded", "time": "time_s", "memory": "stored"}[metric]
        scale = 1000.0 if metric == "time" else 1.0
        return censored_median([(r[key] * scale, r["status"] != "solved") for r in runs], boxes)

    def median_of(self, size: int, boxes: int, solver: str, fn) -> float | None:
        """Median of fn(row) over a cell, rows where fn gives None left out."""
        vals = [v for v in (fn(r) for r in self.cell(size, boxes, solver)) if v is not None]
        return statistics.median(vals) if vals else None

    # ------------------------------------------------------------ checks
    def length_check(self) -> tuple[int, int]:
        """(levels solved by 2+ solvers, of which with differing lengths). All solvers are optimal."""
        by_level: dict[tuple, set] = {}
        for r in self.rows:
            if r["status"] == "solved":
                by_level.setdefault((r["size"], r["boxes"], r["seed"]), set()).add(r["length"])
        shared = [v for v in by_level.values()]
        return len(shared), sum(len(v) > 1 for v in shared)

    def findings(self, size: int) -> list[str]:
        """A few headline numbers for a room size, computed from the data.

        Comparisons only use exact medians: two lower bounds (time limit hit)
        cannot be compared, so the largest crate count where both are exact is used.
        """
        ks = self.boxes(size)
        if not ks:
            return []
        out = []
        for k in reversed(ks):
            p = self.point("pruning", size, k, "astar_pruning")
            if p.value is not None and p.n >= max(1, p.runs // 2):
                out.append(f"Pruning: {p.value:.0f} % fewer states than plain A* · Matching "
                           f"({size}×{size}, {k} crates, same solutions).")
                break
        for k in reversed(ks):
            man = self.point("expanded", size, k, "astar_manhattan")
            mat = self.point("expanded", size, k, "astar_matching")
            if man.value and mat.value and not (man.censored or mat.censored):
                out.append(f"Matching explores {100 * (1 - mat.value / man.value):.0f} % fewer states than "
                           f"Manhattan ({k} crates).")
                break
        for k in reversed(ks):
            pru = self.point("expanded", size, k, "astar_pruning")
            walk = self.point("expanded", size, k, "astar_walk")
            if pru.value and walk.value and not (pru.censored or walk.censored):
                out.append(f"Walk (pushes + walking in h): {100 * (1 - walk.value / pru.value):.0f} % fewer "
                           f"states than Matching + pruning ({k} crates).")
                break
        k = ks[-1]
        failed = []
        for s in self.solvers:
            runs = self.cell(size, k, s)
            hits = sum(r["status"] == "limit" for r in runs)
            if hits:
                failed.append(f"{LABELS[s]} {hits}/{len(runs)}")
        if failed:
            out.append(f"With {k} crates the {self.time_limit:g} s limit stops " + ", ".join(failed) + " levels.")
        else:
            out.append(f"Every solver solves every {size}×{size} level within {self.time_limit:g} s.")
        return out

    def table(self, metric: str, size: int) -> list[list[str]]:
        """Rows of text for the table view: crates, then one column per series."""
        out = []
        for k in self.boxes(size):
            row = [str(k)]
            for s in metric_solvers(metric, self.solvers):
                p = self.point(metric, size, k, s)
                text = format_value(metric, p)
                if metric == "memory" and p.value is not None:
                    mb = self.megabytes(s, p.value)
                    text += f" · {format_mb(mb)}" if mb is not None else ""
                if p.value is not None and p.n < p.runs:
                    text += f" (n={p.n})"
                row.append(text)
            out.append(row)
        return out


def censored_median(values: list[tuple[float, bool]], boxes: int) -> Point:
    """Median of (value, is_lower_bound) pairs; flagged if a lower bound could move it."""
    vals = sorted(v for v, _c in values)
    med = statistics.median(vals)
    censored = any(c and v <= med for v, c in values)
    return Point(boxes, med, censored, len(values), len(values))


def format_value(metric: str, p: Point) -> str:
    if p.value is None:
        return "—"
    v = p.value
    if metric in ("solved", "pruning"):
        text = f"{v:.0f} %"
    elif metric == "bstar":
        text = f"{v:.3f}"
    elif metric == "time":
        text = f"{v:,.1f} ms" if v < 100 else f"{v:,.0f} ms"
    else:
        text = compact(v)
    return ("≥ " if p.censored else "") + text


def format_mb(mb: float) -> str:
    if mb < 0.1:
        return f"{mb * 1000:.0f} KB"
    return f"{mb:.1f} MB" if mb < 100 else f"{mb:,.0f} MB"


def compact(v: float) -> str:
    if v >= 1_000_000:
        return f"{v / 1_000_000:.1f}M"
    if v >= 10_000:
        return f"{v / 1000:.0f}K"
    if v >= 1000:
        return f"{v / 1000:.1f}K"
    return f"{v:,.0f}"


def _parse(r: dict) -> dict:
    def num(key, cast=float):
        v = r.get(key, "")
        return cast(v) if v not in ("", None) else None

    return {
        "size": int(r["size"]),
        "boxes": int(r["boxes"]),
        "seed": int(r["seed"]),
        "solver": r["solver"],
        "label": LABELS.get(r["solver"], r["solver"]),
        "status": r["status"],
        "length": num("length", int),
        "expanded": int(r["expanded"]),
        "stored": int(r["stored"]),
        "peak_frontier": num("peak_frontier", int) or 0,
        "pruned": num("pruned", int) or 0,
        "time_s": float(r["time_s"]),
        "us_per_exp": num("us_per_exp"),
        "h0": num("h0", int),
        "b_star": num("b_star"),
    }
