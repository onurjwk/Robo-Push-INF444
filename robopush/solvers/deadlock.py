"""Deadlock detection: states from which no solution can ever be reached.

Static analysis: dead_squares(level) returns the floor cells from which a box
can never reach any goal, whatever the other boxes do. It is computed by a
backward search from every goal on a relaxed problem: a box can be pushed from
c to c+d if c+d is floor and the robot can stand on c-d (robot reachability and
other boxes are ignored, so the relaxation only removes truly dead cells).
This finds corners without a goal, wall segments without a goal, and more.

Dynamic analysis: a 2x2 square made only of boxes and walls is FROZEN. Every
box in it is blocked on both axes by another blocked object (the box on its
right cannot move right, and cannot be pushed left because the robot would
have to stand in the square, and so on). If one of those boxes is not on a
goal, the level can no longer be solved.

Both tests are SOUND: they only reject states that really are dead ends. So
pruning them from A* keeps the search complete and optimal; it only saves
time and memory.
"""

from __future__ import annotations

from collections import deque

from ..game import Direction
from ..level import Level, Pos, State

DEAD_CELL = "dead cell"
FROZEN_BLOCK = "2×2 block"


def live_squares(level: Level) -> frozenset[Pos]:
    """Floor cells from which a lone box can still be pushed onto some goal."""
    floor = level.floor
    seen = set(level.goals)
    queue = deque(level.goals)
    while queue:
        cell = queue.popleft()
        for d in Direction:
            # Box arrives on `cell` after a push in direction d from `prev`,
            # with the robot standing behind it on `robot`.
            prev = (cell[0] - d.dr, cell[1] - d.dc)
            robot = (prev[0] - d.dr, prev[1] - d.dc)
            if prev in floor and robot in floor and prev not in seen:
                seen.add(prev)
                queue.append(prev)
    return frozenset(seen)


def dead_squares(level: Level) -> frozenset[Pos]:
    return level.floor - live_squares(level)


def frozen_block(level: Level, boxes: frozenset[Pos], box: Pos) -> bool:
    """True if `box` is part of a 2x2 square of boxes/walls holding a box off goal."""
    r, c = box
    floor, goals = level.floor, level.goals
    for dr in (-1, 0):
        for dc in (-1, 0):
            square = ((r + dr, c + dc), (r + dr, c + dc + 1), (r + dr + 1, c + dc), (r + dr + 1, c + dc + 1))
            # outside the floor counts as wall (walls, and the void around them)
            if all(p in boxes or p not in floor for p in square):
                if any(p in boxes and p not in goals for p in square):
                    return True
    return False


def push_deadlock(level: Level, dead: frozenset[Pos], boxes: frozenset[Pos], moved: Pos) -> str | None:
    """Reason why pushing a box onto `moved` (new box set `boxes`) is a dead end, or None.

    Only the moved box needs to be checked: the state before the push was not
    deadlocked, and a push changes nothing anywhere else.
    """
    if moved in dead:
        return DEAD_CELL
    if frozen_block(level, boxes, moved):
        return FROZEN_BLOCK
    return None


def deadlock_reason(level: Level, state: State, dead: frozenset[Pos] | None = None) -> str | None:
    """Full check of a state (any box on a dead cell, any frozen 2x2 square)."""
    dead = dead_squares(level) if dead is None else dead
    if state.boxes & dead:
        return DEAD_CELL
    if any(frozen_block(level, state.boxes, b) for b in state.boxes):
        return FROZEN_BLOCK
    return None


def is_deadlocked(level: Level, state: State, dead: frozenset[Pos] | None = None) -> bool:
    return deadlock_reason(level, state, dead) is not None
