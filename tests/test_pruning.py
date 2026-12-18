from pathlib import Path

import pytest

from robopush import is_solved, load_level, parse_level, replay
from robopush.generator import generate
from robopush.level import State
from robopush.solvers import astar, bfs, solve
from robopush.solvers.deadlock import (
    DEAD_CELL,
    FROZEN_BLOCK,
    dead_squares,
    deadlock_reason,
    frozen_block,
    is_deadlocked,
)

LEVELS = sorted((Path(__file__).resolve().parent.parent / "levels").glob("*.txt"))


def test_two_boxes_against_a_wall_are_frozen():
    lvl = parse_level(
        "#######\n"
        "#     #\n"
        "# @$..#\n"
        "#     #\n"
        "#######"
    )
    # two boxes side by side along the top wall: the 2x2 square (wall, wall, box, box)
    s = State((2, 2), frozenset({(1, 2), (1, 3)}))
    assert frozen_block(lvl, s.boxes, (1, 2))
    assert deadlock_reason(lvl, s, frozenset()) == FROZEN_BLOCK


def test_square_of_four_boxes_is_frozen():
    lvl = parse_level(
        "########\n"
        "#      #\n"
        "# @$...#\n"
        "#      #\n"
        "#      #\n"
        "########"
    )
    s = State((2, 2), frozenset({(3, 3), (3, 4), (4, 3), (4, 4)}))
    assert deadlock_reason(lvl, s, frozenset()) == FROZEN_BLOCK


def test_frozen_square_on_goals_is_not_a_deadlock():
    lvl = parse_level(
        "######\n"
        "#    #\n"
        "# @  #\n"
        "#  **#\n"
        "######"
    )
    # both crates already on their targets against the wall: frozen but fine
    assert deadlock_reason(lvl, lvl.initial) is None


def test_box_on_dead_cell_is_a_deadlock():
    lvl = parse_level(
        "#######\n"
        "#     #\n"
        "# $@. #\n"
        "#     #\n"
        "#######"
    )
    corner = State((2, 3), frozenset({(1, 1)}))
    assert (1, 1) in dead_squares(lvl)
    assert deadlock_reason(lvl, corner) == DEAD_CELL
    assert not is_deadlocked(lvl, lvl.initial)


@pytest.mark.parametrize("path", LEVELS, ids=[p.stem for p in LEVELS])
def test_pruning_keeps_solutions_optimal(path):
    lvl = load_level(path)
    ref = bfs.solve(lvl)
    res = solve("astar_pruning", lvl, time_limit=30)
    assert res.solved and res.length == ref.length
    assert is_solved(lvl, replay(lvl, res.path)[-1])


@pytest.mark.parametrize("seed", range(15))
def test_pruning_optimal_on_random_levels(seed):
    lvl = generate(seed, size=8, boxes=3)
    plain = astar.solve(lvl, heuristic="matching")
    pruned = astar.solve(lvl, heuristic="matching", prune=True)
    assert pruned.solved and pruned.length == plain.length
    assert pruned.expanded <= plain.expanded


def test_pruning_reduces_search_on_warehouse():
    lvl = load_level(LEVELS[-1])
    plain = astar.solve(lvl, heuristic="matching")
    pruned = astar.solve(lvl, heuristic="matching", prune=True)
    assert pruned.pruned > 0
    assert pruned.expanded < plain.expanded
    assert pruned.generated < plain.generated


def test_live_progress_reports_pruned_cells():
    lvl = load_level(LEVELS[-1])
    gen = astar.search(lvl, heuristic="matching", prune=True, live=True)
    seen_cut = 0
    last = None
    try:
        while True:
            last = next(gen)
            seen_cut += len(last.pruned_cells)
            assert all(cell in lvl.floor for cell in last.pruned_cells)
    except StopIteration as stop:
        result = stop.value
    assert seen_cut == result.pruned == last.pruned


def test_unsolvable_detected_with_pruning():
    lvl = parse_level("######\n#@ $ #\n#.   #\n######")
    assert astar.solve(lvl, prune=True).status == "unsolvable"
