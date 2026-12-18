"""Entry point.

    python -m robopush                      # home screen (Problems, Statistics, Algorithms)
    python -m robopush --stats              # straight to the statistics
    python -m robopush --level 5            # straight into sample level 5
    python -m robopush --code 48213-8-3     # straight into a seed level (seed-N-crates)
    python -m robopush --random --size 10 --boxes 4
"""

from __future__ import annotations

import argparse
from pathlib import Path

from .generator import MAX_SIZE, MIN_SIZE, check_parameters, parse_code
from .level import load_levels
from .solvers import SOLVERS

DEFAULT_LEVELS = Path(__file__).resolve().parent.parent / "levels"


def parse_size(text: str) -> int:
    """'10' or '10x10' -> 10 (rooms are square)."""
    parts = text.lower().split("x")
    try:
        sizes = {int(p) for p in parts}
    except ValueError:
        raise argparse.ArgumentTypeError("size must be a number, e.g. 10") from None
    if len(sizes) != 1:
        raise argparse.ArgumentTypeError("rooms are square: give one number, e.g. 10")
    return sizes.pop()


def main() -> None:
    parser = argparse.ArgumentParser(prog="robopush", description="ROBO-PUSH interactive viewer")
    parser.add_argument("--levels", type=Path, default=DEFAULT_LEVELS, help="folder of .txt sample levels")
    parser.add_argument("--level", type=int, help="open this sample level (1-based) instead of the menu")
    parser.add_argument("--solver", choices=list(SOLVERS), default="astar_pruning")
    parser.add_argument("--scale", type=float, help="UI scale (default: the display scaling, e.g. 1.25)")
    parser.add_argument("--stats", action="store_true", help="open the statistics screen instead of the home screen")
    gen = parser.add_argument_group("seed levels (menu, G / N / P keys in the game)")
    gen.add_argument("--code", help="open the level with this code, e.g. 48213-8-3 (seed-size-crates)")
    gen.add_argument("--random", action="store_true", help="open a seed level instead of the menu")
    gen.add_argument("--seed", type=int, help="seed (default: random)")
    gen.add_argument("--size", type=parse_size, default=8, help=f"room size N for N x N, {MIN_SIZE}-{MAX_SIZE} (default 8)")
    gen.add_argument("--boxes", type=int, default=3, help="number of crates (default 3)")
    args = parser.parse_args()

    from .gui import App, GenSettings  # imported here so the CLI help works without pygame

    if args.code:
        try:
            seed, size, boxes = parse_code(args.code)
        except ValueError as exc:
            parser.error(str(exc))
    else:
        seed = args.seed if args.seed is not None else GenSettings.random_seed()
        size, boxes = args.size, args.boxes
        try:
            check_parameters(size, boxes)
        except ValueError as exc:
            parser.error(str(exc))
    settings = GenSettings(seed=seed, size=size, boxes=boxes)
    App(
        load_levels(args.levels),
        solver=args.solver,
        gen=settings,
        open_level=args.level - 1 if args.level else None,
        open_seed=bool(args.code or args.random or args.seed is not None),
        start="stats" if args.stats else "home",
        scale=args.scale,
    ).run()


if __name__ == "__main__":
    main()
