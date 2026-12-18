"""Level model and parser (standard XSB Sokoban notation).

Symbols:
    #  wall           @  robot           $  box
    .  goal (target)  +  robot on goal   *  box on goal
    (space) floor     -  or _  also floor

Lines starting with ';' are comments; the first one is used as the level title.
Coordinates are (row, col), with (0, 0) at the top-left.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from pathlib import Path

Pos = tuple[int, int]


@dataclass(frozen=True, slots=True)
class State:
    """Dynamic part of the problem: the only things that change during search."""

    player: Pos
    boxes: frozenset[Pos]


@dataclass(frozen=True)
class Level:
    """Static part of the problem: never changes during search."""

    name: str
    width: int
    height: int
    walls: frozenset[Pos]
    goals: frozenset[Pos]
    floor: frozenset[Pos]  # cells reachable from the robot (interior of the warehouse)
    initial: State


def parse_level(text: str, name: str = "level") -> Level:
    title = name
    rows: list[str] = []
    for raw in text.splitlines():
        line = raw.rstrip("\n\r")
        if line.lstrip().startswith(";"):
            if title == name:
                title = line.lstrip()[1:].strip() or name
            continue
        if line.strip() == "" and not rows:
            continue
        rows.append(line.rstrip())
    while rows and rows[-1].strip() == "":
        rows.pop()
    if not rows:
        raise ValueError(f"{name}: empty level")

    walls: set[Pos] = set()
    goals: set[Pos] = set()
    boxes: set[Pos] = set()
    player: Pos | None = None

    for r, line in enumerate(rows):
        for c, ch in enumerate(line):
            p = (r, c)
            if ch == "#":
                walls.add(p)
            elif ch in "@+":
                if player is not None:
                    raise ValueError(f"{name}: more than one robot")
                player = p
                if ch == "+":
                    goals.add(p)
            elif ch in "$*":
                boxes.add(p)
                if ch == "*":
                    goals.add(p)
            elif ch == ".":
                goals.add(p)
            elif ch in " -_":
                pass
            else:
                raise ValueError(f"{name}: unknown symbol {ch!r} at {p}")

    if player is None:
        raise ValueError(f"{name}: no robot (@ or +)")
    if not boxes:
        raise ValueError(f"{name}: no boxes")
    if len(boxes) > len(goals):
        raise ValueError(f"{name}: {len(boxes)} boxes but only {len(goals)} goals")

    height = len(rows)
    width = max(len(line) for line in rows)
    floor = _flood_fill(player, walls, width, height, name)

    for b in boxes | goals:
        if b not in floor:
            raise ValueError(f"{name}: box/goal at {b} is outside the reachable area")

    return Level(
        name=title,
        width=width,
        height=height,
        walls=frozenset(walls),
        goals=frozenset(goals),
        floor=floor,
        initial=State(player, frozenset(boxes)),
    )


def _flood_fill(start: Pos, walls: set[Pos], width: int, height: int, name: str) -> frozenset[Pos]:
    seen = {start}
    queue = deque([start])
    while queue:
        r, c = queue.popleft()
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            n = (r + dr, c + dc)
            if n in walls or n in seen:
                continue
            if not (0 <= n[0] < height and 0 <= n[1] < width):
                raise ValueError(f"{name}: level is not enclosed by walls")
            seen.add(n)
            queue.append(n)
    return frozenset(seen)


def to_xsb(level: Level, state: State | None = None) -> str:
    """Render a level (optionally in another state) back to XSB text."""
    state = state or level.initial
    rows = []
    for r in range(level.height):
        line = []
        for c in range(level.width):
            p = (r, c)
            goal = p in level.goals
            if p in level.walls:
                line.append("#")
            elif p == state.player:
                line.append("+" if goal else "@")
            elif p in state.boxes:
                line.append("*" if goal else "$")
            else:
                line.append("." if goal else " ")
        rows.append("".join(line).rstrip())
    return f"; {level.name}\n" + "\n".join(rows) + "\n"


def load_level(path: str | Path) -> Level:
    path = Path(path)
    return parse_level(path.read_text(encoding="utf-8"), name=path.stem)


def load_levels(directory: str | Path) -> list[Level]:
    files = sorted(Path(directory).glob("*.txt"))
    if not files:
        raise FileNotFoundError(f"no .txt levels in {directory}")
    return [load_level(f) for f in files]
