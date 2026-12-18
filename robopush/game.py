"""Game rules: robot moves, box pushes, goal test.

Every action (move or push) costs 1, so the optimal solution is the one with
the fewest robot moves, as in the project objective.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from enum import Enum

from .level import Level, Pos, State


class Direction(Enum):
    UP = (-1, 0, "u")
    DOWN = (1, 0, "d")
    LEFT = (0, -1, "l")
    RIGHT = (0, 1, "r")

    def __init__(self, dr: int, dc: int, char: str) -> None:
        self.dr = dr
        self.dc = dc
        self.char = char

    def apply(self, p: Pos) -> Pos:
        return (p[0] + self.dr, p[1] + self.dc)


def step(level: Level, state: State, d: Direction) -> tuple[State, bool] | None:
    """Apply one action. Returns (new_state, pushed) or None if illegal."""
    target = d.apply(state.player)
    if target in level.walls:
        return None
    if target in state.boxes:
        beyond = d.apply(target)
        if beyond in level.walls or beyond in state.boxes:
            return None
        boxes = (state.boxes - {target}) | {beyond}
        return State(target, frozenset(boxes)), True
    return State(target, state.boxes), False


def successors(level: Level, state: State) -> Iterator[tuple[Direction, State, bool]]:
    for d in Direction:
        result = step(level, state, d)
        if result is not None:
            yield d, result[0], result[1]


def is_solved(level: Level, state: State) -> bool:
    return state.boxes <= level.goals


def replay(level: Level, path: Iterable[Direction], start: State | None = None) -> list[State]:
    """Return every state visited by following `path` (start state included)."""
    state = start or level.initial
    states = [state]
    for d in path:
        result = step(level, state, d)
        if result is None:
            raise ValueError(f"illegal move {d.name} at step {len(states) - 1}")
        state = result[0]
        states.append(state)
    return states


def to_lurd(level: Level, path: Iterable[Direction], start: State | None = None) -> str:
    """Standard Sokoban notation: lowercase = move, uppercase = push."""
    state = start or level.initial
    out = []
    for d in path:
        result = step(level, state, d)
        if result is None:
            raise ValueError(f"illegal move {d.name}")
        state, pushed = result
        out.append(d.char.upper() if pushed else d.char)
    return "".join(out)
