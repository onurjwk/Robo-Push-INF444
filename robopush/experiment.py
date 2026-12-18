"""The big experiment: every solver on a grid of seeded random levels.

    python -m robopush.experiment                 # full grid (~30-60 min)
    python -m robopush.experiment --sizes 6 --seeds 3 --out results/try.csv   # quick try

Grid: room size N x N for N in --sizes, crates k = 1 .. max_boxes(N), --seeds
seeds per cell, every solver, --time-limit seconds per run. A run that hits the
limit is kept (status "limit"): its numbers are lower bounds (censored data).

Rows are appended to the CSV one by one and flushed, and existing rows are
skipped, so the experiment can be stopped and resumed at any time.

A short memory calibration (tracemalloc, which slows the search down) measures
the bytes used per stored state for each solver; it is saved with the grid
parameters in <out>_meta.json (results/experiment_meta.json by default).
"""

from __future__ import annotations

import argparse
import csv
import json
import platform
import sys
from datetime import datetime
from pathlib import Path
from time import perf_counter

from .generator import generate, max_boxes
from .level import load_level
from .metrics import FIELDS, run_metrics
from .solvers import LABELS, SOLVERS

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "results" / "experiment.csv"


def meta_path(out: Path) -> Path:
    return out.with_name(out.stem + "_meta.json")


def grid(sizes: list[int]) -> list[tuple[int, int]]:
    return [(n, k) for n in sizes for k in range(1, max_boxes(n) + 1)]


def done_keys(out: Path) -> set[tuple[int, int, int, str]]:
    if not out.exists():
        return set()
    with out.open(newline="", encoding="utf-8") as f:
        return {(int(r["size"]), int(r["boxes"]), int(r["seed"]), r["solver"]) for r in csv.DictReader(f)}


def calibrate(names: list[str]) -> dict[str, float]:
    """Bytes per stored state, measured with tracemalloc on the Warehouse level and a 8x8 seed."""
    levels = [load_level(ROOT / "levels" / "05_warehouse.txt"), generate(0, 8, 4)]
    out = {}
    for name in names:
        ratios = []
        for lvl in levels:
            row = run_metrics(name, lvl, time_limit=30, memory=True)
            ratios.append(row["mem_bytes"] / max(1, row["stored"]))
        out[name] = round(sum(ratios) / len(ratios), 1)
    return out


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="ROBO-PUSH big experiment (resumable)")
    parser.add_argument("--sizes", default="6,8,10", help="room sizes N, comma separated (default 6,8,10)")
    parser.add_argument("--seeds", type=int, default=20, help="seeds per (N, crates) cell (default 20)")
    parser.add_argument("--time-limit", type=float, default=10.0, help="seconds per run (default 10)")
    parser.add_argument("--solvers", default=",".join(SOLVERS))
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--no-calibration", action="store_true", help="skip the tracemalloc memory calibration")
    args = parser.parse_args(argv)

    sizes = [int(x) for x in args.sizes.split(",")]
    names = [s.strip() for s in args.solvers.split(",") if s.strip()]
    unknown = [n for n in names if n not in SOLVERS]
    if unknown:
        parser.error(f"unknown solver(s): {', '.join(unknown)}")
    cells = grid(sizes)
    total = len(cells) * args.seeds * len(names)
    done = done_keys(args.out)
    print(f"{len(cells)} cells x {args.seeds} seeds x {len(names)} solvers = {total} runs "
          f"({len(done)} already in {args.out.name}), time limit {args.time_limit:g} s", flush=True)

    meta_file = meta_path(args.out)
    meta = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.exists() else {}
    missing = [n for n in names if n not in meta.get("bytes_per_state", {})]
    if not args.no_calibration and missing:  # a solver added later is calibrated on its own
        print("memory calibration (tracemalloc)...", flush=True)
        meta["bytes_per_state"] = {**meta.get("bytes_per_state", {}), **calibrate(missing)}
        print("  bytes per stored state:", meta["bytes_per_state"], flush=True)
    meta.update(
        sizes=sizes,
        seeds=args.seeds,
        time_limit=args.time_limit,
        solvers=names,
        python=sys.version.split()[0],
        machine=platform.processor() or platform.machine(),
        system=f"{platform.system()} {platform.release()}",
        started=meta.get("started") or datetime.now().isoformat(timespec="seconds"),
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    meta_file.write_text(json.dumps(meta, indent=2), encoding="utf-8")

    new_file = not args.out.exists()
    t0 = perf_counter()
    count = len(done)
    with args.out.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        if new_file:
            writer.writeheader()
        for n, k in cells:
            cell_t = perf_counter()
            limits = {name: 0 for name in names}
            ran = 0
            for seed in range(args.seeds):
                level = None
                for name in names:
                    if (n, k, seed, name) in done:
                        continue
                    level = level or generate(seed, n, k)
                    row = run_metrics(name, level, time_limit=args.time_limit)
                    row.update(size=n, seed=seed)
                    writer.writerow(row)
                    f.flush()
                    limits[name] += row["status"] != "solved"
                    ran += 1
                    count += 1
            if ran:
                hit = ", ".join(f"{LABELS[s]} {c}" for s, c in limits.items() if c) or "none"
                print(f"{n:>2}x{n:<2} {k} crates: {ran} runs in {perf_counter() - cell_t:6.1f} s  "
                      f"[{count}/{total}]  time limit hit: {hit}", flush=True)

    meta["finished"] = datetime.now().isoformat(timespec="seconds")
    meta["runs"] = count
    meta_file.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"done in {perf_counter() - t0:.0f} s -> {args.out}", flush=True)


if __name__ == "__main__":
    main()
