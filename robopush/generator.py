"""Seeded random level generator.

    generate(seed=42, size=8, boxes=3) -> Level      # an 8x8 room with 3 crates

The same seed and parameters always give the same level, on every machine:
only a private random.Random(seed) is used, and every random choice is made
from a sorted list (never from a set, whose order is not guaranteed).

A level is fully identified by its CODE "seed-N-k", e.g. "48213-8-3"
(level_code / parse_code), which can be typed in the menu or given with --code.

Method: backward generation ("reverse play")
  1. room: an N x N square (outer walls included) plus random inner walls;
     a wall is kept only if the floor stays connected
  2. goals: `boxes` random floor cells; every box starts ON a goal (solved)
  3. the robot is dropped on a random free cell and plays the game BACKWARDS
     for a number of moves proportional to the room area: it walks, and when
     it steps away from a box that is right behind it, it may PULL that box
  4. the final position of this walk is the start position of the level

Every backward move is the exact inverse of a legal forward move, so playing
the walk in reverse order solves the level: solvability is guaranteed by
construction, no solver is needed. A box can only be pulled where it could be
pushed back, so it never ends on a dead square.

Several walks are tried per room. A walk that leaves a crate on a target is
rejected (no crate may START on a target); among the others the "hardest" one
is kept: the largest h_matching (sum of box-to-goal distances). If no walk of
a room qualifies, a new room and new goals are drawn from the same random
stream, so the result is still a pure function of (seed, size, boxes).
"""

from __future__ import annotations

import random
import re
from collections import deque

from .game import Direction
from .level import Level, Pos, State, parse_level, to_xsb
from .solvers.heuristics import h_matching

DIRECTIONS = list(Direction)  # fixed order: UP, DOWN, LEFT, RIGHT
MIN_SIZE = 5
MAX_SIZE = 10  # for now: larger rooms make the searches too slow for a live demo
MAX_BOXES = 5  # same reason: BFS already times out on some 5-crate levels
CODE_RE = re.compile(r"^\s*(\d+)-(\d+)-(\d+)\s*$")


def max_boxes(size: int) -> int:
    """Largest crate count accepted for an N x N room: min(N - 3, MAX_BOXES).

    N - 3 was measured: with more crates the reverse walk often cannot pull
    every crate off its target (crowded rooms); N - 3 never failed on
    thousands of seeds (tested up to N = 20).
    """
    return max(0, min(size - 3, MAX_BOXES))


def level_code(seed: int, size: int, boxes: int) -> str:
    return f"{seed}-{size}-{boxes}"


def parse_code(text: str) -> tuple[int, int, int]:
    """'48213-8-3' -> (seed, size, boxes). Raises ValueError if malformed or out of range."""
    m = CODE_RE.match(text)
    if not m:
        raise ValueError(f"level code must look like 48213-8-3 (seed-size-crates), got {text!r}")
    seed, size, boxes = (int(x) for x in m.groups())
    check_parameters(size, boxes)
    return seed, size, boxes


def check_parameters(size: int, boxes: int) -> None:
    if not MIN_SIZE <= size <= MAX_SIZE:
        raise ValueError(f"size must be between {MIN_SIZE} and {MAX_SIZE} (outer walls included)")
    if not 1 <= boxes <= max_boxes(size):
        raise ValueError(f"a {size}x{size} room takes 1 to {max_boxes(size)} crates")


def generate(
    seed: int,
    size: int = 8,
    boxes: int = 3,
    *,
    wall_density: float = 0.12,
    steps: int | None = None,
    pull_prob: float = 0.8,
    attempts: int = 20,
    rooms: int = 50,
) -> Level:
    """Build a solvable N x N level (`size` includes the outer walls)."""
    check_parameters(size, boxes)
    interior = (size - 2) ** 2
    steps = steps if steps is not None else max(300, 10 * interior)
    rng = random.Random(seed)
    title = f"Seed {seed} · {size}×{size} · {boxes} crate{'s' if boxes > 1 else ''}"

    for _ in range(rooms):
        walls, floor = _make_room(rng, size, size, wall_density, min_floor=2 * boxes + 2)
        floor_list = sorted(floor)
        goals = sorted(rng.sample(floor_list, boxes))
        level = Level(
            name=title,
            width=size,
            height=size,
            walls=frozenset(walls),
            goals=frozenset(goals),
            floor=frozenset(floor),
            initial=State(floor_list[0], frozenset(goals)),  # placeholder, replaced below
        )
        best: tuple[int, State] | None = None
        for _ in range(attempts):
            state = _reverse_walk(rng, level, steps, pull_prob)
            if state.boxes & level.goals:
                continue  # a crate would start on a target
            score = h_matching(level, state)
            if best is None or score > best[0]:
                best = (score, state)
        if best is not None:
            # Round-trip through the parser so a generated level is validated
            # exactly like a level loaded from a file.
            return parse_level(to_xsb(level, best[1]), name=title)
    raise RuntimeError(f"no valid level found for seed {seed} ({size}x{size}, {boxes} crates)")


def _make_room(rng: random.Random, width: int, height: int, density: float, min_floor: int):
    walls: set[Pos] = set()
    for r in range(height):
        for c in range(width):
            if r in (0, height - 1) or c in (0, width - 1):
                walls.add((r, c))
    inner = sorted((r, c) for r in range(1, height - 1) for c in range(1, width - 1))
    floor = set(inner)
    target = round(len(inner) * density)
    candidates = inner[:]
    rng.shuffle(candidates)
    for cell in candidates:
        if target <= 0 or len(floor) <= min_floor:
            break
        floor.discard(cell)
        if _connected(floor):
            walls.add(cell)
            target -= 1
        else:
            floor.add(cell)
    return walls, floor


def _connected(floor: set[Pos]) -> bool:
    if not floor:
        return False
    start = min(floor)
    seen = {start}
    queue = deque([start])
    while queue:
        r, c = queue.popleft()
        for n in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
            if n in floor and n not in seen:
                seen.add(n)
                queue.append(n)
    return len(seen) == len(floor)


def _reverse_walk(rng: random.Random, level: Level, steps: int, pull_prob: float) -> State:
    boxes = set(level.goals)
    free = sorted(level.floor - boxes)
    player = rng.choice(free)
    for _ in range(steps):
        moves = []
        for d in DIRECTIONS:
            to = d.apply(player)
            if to in level.floor and to not in boxes:
                moves.append(d)
        if not moves:
            break
        d = rng.choice(moves)
        behind = (player[0] - d.dr, player[1] - d.dc)
        to = d.apply(player)
        if behind in boxes and rng.random() < pull_prob:
            # backward pull == forward push from `to` in direction -d
            boxes.remove(behind)
            boxes.add(player)
        player = to
    return State(player, frozenset(boxes))
