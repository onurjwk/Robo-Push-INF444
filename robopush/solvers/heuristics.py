"""Heuristics for A*. All of them are admissible and consistent.

h_manhattan  sum over boxes of the Manhattan distance to the NEAREST goal.
             Each box needs at least that many pushes, and every push is one
             move, so h <= true cost. Several boxes may "share" a goal, so the
             estimate can be loose.

h_matching   min-cost assignment of boxes to DISTINCT goals (Hungarian
             algorithm) with Manhattan costs. Since every box must end on its
             own goal, the optimal assignment is still a lower bound, and it is
             always >= h_manhattan (more informed: fewer expansions).

h_walk       Manhattan and Matching only count PUSHES (Matching finds the
             number of pushes of an optimal plan almost exactly), but more
             than half of the moves of an optimal plan are WALKS: the robot
             goes from box to box and around a box to push it another way.
             h_walk adds the walking, keeping h admissible:
               a) Matching + robot_walk: before its first push the robot must
                  walk to a cell next to SOME box (any box: the first push
                  may move a box that already sits on a goal). Those moves
                  are walks, so they are not among the pushes Matching counts.
               b) single box: for each box, the exact cost (walks + pushes,
                  walls included) to bring that box ALONE onto a goal from
                  the current robot cell, precomputed once per level. The
                  other boxes only get in the way, so the real plan costs at
                  least as much. A box that cannot reach any goal gives DEAD.
             h_walk = max(a, max over boxes of b): a max of admissible,
             consistent heuristics is admissible and consistent.

Consistency: one move shifts at most one box by one cell, which changes
either sum by at most 1 = the move's cost, so h(s) <= 1 + h(s').
For robot_walk: a walk changes it by at most 1, and just before a push the
robot stands next to a box, so it is 0 and cannot drop.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from itertools import permutations

from ..level import Level, Pos, State

Heuristic = Callable[[Level, State], int]


def manhattan(a: Pos, b: Pos) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def h_zero(level: Level, state: State) -> int:
    return 0


def h_manhattan(level: Level, state: State) -> int:
    goals = level.goals
    return sum(min(manhattan(b, g) for g in goals) for b in state.boxes)


def h_matching(level: Level, state: State) -> int:
    boxes = sorted(state.boxes)
    goals = sorted(level.goals)
    cost = [[manhattan(b, g) for g in goals] for b in boxes]
    return min_cost_assignment(cost)


def min_cost_assignment(cost: list[list[int]]) -> int:
    """Hungarian algorithm, O(n^2 m) for an n x m matrix with n <= m.

    Returns the minimum total cost of assigning every row to a distinct column.
    """
    n = len(cost)
    if n == 0:
        return 0
    m = len(cost[0])
    if n > m:
        raise ValueError("more rows than columns")
    inf = float("inf")
    u = [0] * (n + 1)  # row potentials
    v = [0] * (m + 1)  # column potentials
    p = [0] * (m + 1)  # p[j] = row matched to column j (1-based, 0 = free)
    way = [0] * (m + 1)
    for i in range(1, n + 1):
        p[0] = i
        j0 = 0
        minv = [inf] * (m + 1)
        used = [False] * (m + 1)
        while True:
            used[j0] = True
            i0 = p[j0]
            delta = inf
            j1 = 0
            row = cost[i0 - 1]
            for j in range(1, m + 1):
                if not used[j]:
                    cur = row[j - 1] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j] = cur
                        way[j] = j0
                    if minv[j] < delta:
                        delta = minv[j]
                        j1 = j
            for j in range(m + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while j0:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
    return sum(cost[p[j] - 1][j - 1] for j in range(1, m + 1) if p[j])


def brute_force_assignment(cost: list[list[int]]) -> int:
    """Reference implementation for tests (factorial time)."""
    n, m = len(cost), len(cost[0]) if cost else 0
    return min(sum(cost[i][cols[i]] for i in range(n)) for cols in permutations(range(m), n))


DEAD = 10**9  # h of a state from which some box can never reach a goal
STEPS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def robot_walk(level: Level, state: State) -> int:
    """Fewest walks before the next push: robot to a cell next to any box (boxes block the way)."""
    boxes = state.boxes
    if boxes <= level.goals:
        return 0
    r, c = state.player
    if any((r + dr, c + dc) in boxes for dr, dc in STEPS):
        return 0
    floor = level.floor
    seen = {state.player}
    frontier = [state.player]
    dist = 0
    while frontier:
        dist += 1
        nxt = []
        for r, c in frontier:
            for dr, dc in STEPS:
                cell = (r + dr, c + dc)
                if cell in seen or cell not in floor or cell in boxes:
                    continue
                if any((cell[0] + er, cell[1] + ec) in boxes for er, ec in STEPS):
                    return dist
                seen.add(cell)
                nxt.append(cell)
        frontier = nxt
    return 0  # cannot happen: the robot's area always touches a box


def single_box_costs(level: Level) -> dict[tuple[Pos, Pos], int]:
    """cost[(box, robot)] = fewest moves to bring this box ALONE onto any goal.

    Backward breadth-first search from every (goal, robot) pair over the
    one-box problem (the other boxes removed). A missing pair cannot reach a goal.
    """
    floor = level.floor
    cost: dict[tuple[Pos, Pos], int] = {}
    queue: deque[tuple[Pos, Pos]] = deque()
    for g in level.goals:
        for r in floor:
            if r != g:
                cost[(g, r)] = 0
                queue.append((g, r))
    while queue:
        box, robot = queue.popleft()
        d = cost[(box, robot)] + 1
        for dr, dc in STEPS:
            prev = (robot[0] - dr, robot[1] - dc)  # the robot came from prev, moving (dr, dc)
            if prev not in floor:
                continue
            if prev != box and (box, prev) not in cost:  # a walk
                cost[(box, prev)] = d
                queue.append((box, prev))
            if (robot[0] + dr, robot[1] + dc) == box and (robot, prev) not in cost:  # a push: box was on robot
                cost[(robot, prev)] = d
                queue.append((robot, prev))
    return cost


_single_box: tuple[Level, dict] | None = None  # one level at a time is enough


def _costs(level: Level) -> dict[tuple[Pos, Pos], int]:
    global _single_box
    cached = _single_box
    if cached is None or cached[0] is not level:
        cached = _single_box = (level, single_box_costs(level))
    return cached[1]


def walk_parts(level: Level, state: State, matching: int | None = None) -> tuple[int, int, int]:
    """(Matching, robot_walk, worst single-box cost); h_walk is max(first + second, third)."""
    costs = _costs(level)
    m = h_matching(level, state) if matching is None else matching
    single = max((costs.get((b, state.player), DEAD) for b in state.boxes if b not in level.goals), default=0)
    return m, robot_walk(level, state), single


def h_walk(level: Level, state: State, matching: int | None = None) -> int:
    m, walk, single = walk_parts(level, state, matching)
    return max(m + walk, single)


HEURISTICS: dict[str, Heuristic] = {
    "zero": h_zero,
    "manhattan": h_manhattan,
    "matching": h_matching,
    "walk": h_walk,
}
BOX_ONLY = {"zero", "manhattan", "matching"}  # these depend on the boxes only, not on the robot
