"""Compare solvers: time, explored states, solution length.

Hand-made levels (one line per level and solver):
    python -m robopush.benchmark [--solvers bfs,astar_matching] [--time-limit 60]

Seeded random levels (summary per crate count and solver):
    python -m robopush.benchmark --random 30 --seed 0 --size 8 --boxes 2-5 --time-limit 10

With several optimal solvers on the same level, a warning is printed if their
solution lengths differ (they must all find the optimum).

Every run is written to a CSV file (default results/benchmark.csv or
results/benchmark_random.csv), ready for plots.
"""

from __future__ import annotations

import argparse
import csv
import statistics
from pathlib import Path

from .generator import generate
from .level import Level, load_levels
from .solvers import LABELS, SOLVERS, solve

ROOT = Path(__file__).resolve().parent.parent
W = max(len(label) for label in LABELS.values()) + 2  # solver column width


def parse_range(text: str) -> list[int]:
    if "-" in text:
        lo, hi = (int(x) for x in text.split("-"))
        return list(range(lo, hi + 1))
    return [int(text)]


def parse_size(text: str) -> int:
    """'10' or '10x10' -> 10 (rooms are square)."""
    return int(text.lower().split("x")[0])


def check_optimal(rows: list[dict], where: str) -> None:
    """All solvers here are optimal: their lengths on one level must agree."""
    lengths = {r["length"] for r in rows if r["status"] == "solved"}
    if len(lengths) > 1:
        print(f"  !! {where}: solution lengths differ {sorted(lengths)}")


def run_one(name: str, level: Level, time_limit: float) -> dict | None:
    try:
        res = solve(name, level, time_limit=time_limit)
    except NotImplementedError:
        return None
    return {
        "level": level.name,
        "width": level.width,
        "height": level.height,
        "boxes": len(level.initial.boxes),
        "solver": name,
        "status": res.status,
        "length": res.length,
        "expanded": res.expanded,
        "generated": res.generated,
        "pruned": res.pruned,
        "time_s": round(res.elapsed, 6),
    }


def bench_files(args, names: list[str]) -> list[dict]:
    rows = []
    header = (
        f"{'level':<22}{'size':>7}{'boxes':>6}  {'solver':<{W}}{'status':<12}{'length':>7}{'expanded':>11}"
        f"{'pruned':>10}{'time (s)':>10}"
    )
    print(header)
    print("-" * len(header))
    for level in load_levels(args.levels):
        size = f"{level.width}x{level.height}"
        for name in names:
            row = run_one(name, level, args.time_limit)
            prefix = f"{level.name[:21]:<22}{size:>7}{len(level.initial.boxes):>6}  {LABELS[name]:<{W}}"
            if row is None:
                print(prefix + "not impl.")
                continue
            print(
                prefix + f"{row['status']:<12}{row['length'] if row['length'] is not None else '-':>7}"
                f"{row['expanded']:>11,}{row['pruned']:>10,}{row['time_s']:>10.3f}"
            )
            rows.append(row)
        check_optimal(rows[-len(names):], level.name)
    return rows


def bench_random(args, names: list[str]) -> list[dict]:
    n = parse_size(args.size)
    rows = []
    print(f"{args.random} random levels per crate count, {n}x{n}, seeds {args.seed}..{args.seed + args.random - 1}")
    header = (
        f"{'boxes':>5}  {'solver':<{W}}{'solved':>9}{'len med':>9}{'exp med':>11}{'exp max':>11}{'pruned med':>11}"
        f"{'time avg':>10}{'time max':>10}"
    )
    print(header)
    print("-" * len(header))
    for k in parse_range(args.boxes):
        levels = [generate(args.seed + i, n, k) for i in range(args.random)]
        for name in names:
            group = [r for r in (run_one(name, lvl, args.time_limit) for lvl in levels) if r is not None]
            if not group:
                print(f"{k:>5}  {LABELS[name]:<{W}}not impl.")
                continue
            for r, i in zip(group, range(args.random)):
                r["seed"] = args.seed + i
            rows.extend(group)
            ok = [r for r in group if r["status"] == "solved"]
            times = [r["time_s"] for r in group]
            exps = [r["expanded"] for r in ok]
            print(
                f"{k:>5}  {LABELS[name]:<{W}}{len(ok):>4}/{len(group):<4}"
                f"{statistics.median([r['length'] for r in ok]) if ok else '-':>9}"
                f"{statistics.median(exps) if ok else 0:>11,.0f}{max(exps) if ok else 0:>11,}"
                f"{statistics.median(r['pruned'] for r in ok) if ok else 0:>11,.0f}"
                f"{statistics.mean(times):>10.3f}{max(times):>10.3f}"
            )
        by_seed: dict[int, list[dict]] = {}
        for r in rows:
            if r["boxes"] == k:
                by_seed.setdefault(r["seed"], []).append(r)
        for seed, group in by_seed.items():
            check_optimal(group, f"seed {seed}")
    print("\nexp = expanded states over solved levels; time in seconds over all levels")
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="ROBO-PUSH solver benchmark")
    parser.add_argument("--levels", type=Path, default=ROOT / "levels")
    parser.add_argument("--solvers", default=",".join(SOLVERS))
    parser.add_argument("--time-limit", type=float, default=60.0, help="seconds per run")
    parser.add_argument("--out", type=Path, help="CSV output path")
    gen = parser.add_argument_group("seeded random levels")
    gen.add_argument("--random", type=int, metavar="N", help="benchmark N random levels per crate count")
    gen.add_argument("--seed", type=int, default=0, help="first seed (default 0)")
    gen.add_argument("--size", default="8", help="room size N for N x N, outer walls included (default 8)")
    gen.add_argument("--boxes", default="2-4", help="crate count or range, e.g. 3 or 2-5 (default 2-4)")
    args = parser.parse_args()

    names = [s.strip() for s in args.solvers.split(",") if s.strip()]
    unknown = [n for n in names if n not in SOLVERS]
    if unknown:
        parser.error(f"unknown solver(s): {', '.join(unknown)}; choose from {', '.join(SOLVERS)}")

    if args.random:
        rows = bench_random(args, names)
        out = args.out or ROOT / "results" / "benchmark_random.csv"
    else:
        rows = bench_files(args, names)
        out = args.out or ROOT / "results" / "benchmark.csv"

    if rows:
        out.parent.mkdir(parents=True, exist_ok=True)
        fields = list(dict.fromkeys(k for r in rows for k in r))
        with out.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        print(f"saved {len(rows)} rows to {out}")


if __name__ == "__main__":
    main()
