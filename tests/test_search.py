import random
from pathlib import Path

import pytest

from robopush import is_solved, load_level, parse_level, replay
from robopush.game import successors
from robopush.generator import generate
from robopush.solvers import SOLVERS, Heat, run, solve
from robopush.solvers.base import HeatCursor
from robopush.solvers import astar, bfs
from robopush.solvers.deadlock import dead_squares
from robopush.solvers.heuristics import (
    brute_force_assignment,
    h_manhattan,
    h_matching,
    h_walk,
    min_cost_assignment,
    robot_walk,
)

LEVELS = sorted((Path(__file__).resolve().parent.parent / "levels").glob("*.txt"))


@pytest.mark.parametrize("seed", range(30))
def test_hungarian_matches_brute_force(seed):
    rng = random.Random(seed)
    n = rng.randint(1, 5)
    m = rng.randint(n, 6)
    cost = [[rng.randint(0, 9) for _ in range(m)] for _ in range(n)]
    assert min_cost_assignment(cost) == brute_force_assignment(cost)


def test_matching_is_more_informed_than_nearest_goal():
    # Both boxes are closest to the same goal: nearest-goal sum counts it twice.
    lvl = parse_level("########\n#@ $$  #\n#   .  #\n#    . #\n########")
    s = lvl.initial
    assert h_matching(lvl, s) > h_manhattan(lvl, s)


@pytest.mark.parametrize("path", LEVELS, ids=[p.stem for p in LEVELS])
@pytest.mark.parametrize("name", [n for n in SOLVERS if n != "bfs"])
def test_astar_is_optimal(path, name):
    lvl = load_level(path)
    ref = bfs.solve(lvl)
    res = solve(name, lvl, time_limit=30)
    assert res.solved
    assert res.length == ref.length
    assert is_solved(lvl, replay(lvl, res.path)[-1])


@pytest.mark.parametrize("path", LEVELS, ids=[p.stem for p in LEVELS])
def test_heuristics_admissible_at_start(path):
    lvl = load_level(path)
    optimal = bfs.solve(lvl).length
    assert h_manhattan(lvl, lvl.initial) <= h_matching(lvl, lvl.initial) <= h_walk(lvl, lvl.initial) <= optimal


@pytest.mark.parametrize("seed", range(12))
def test_walk_admissible_and_consistent_on_optimal_paths(seed):
    # every state of an optimal plan: Matching <= Walk <= true remaining cost,
    # and Walk drops by at most 1 per move (consistency) towards every successor
    lvl = generate(seed, 6 + seed % 3 * 2, 1 + seed % 3)
    res = solve("astar_pruning", lvl, time_limit=30)
    assert res.solved
    states = replay(lvl, res.path)
    for i, s in enumerate(states):
        h = h_walk(lvl, s)
        assert h_matching(lvl, s) <= h <= res.length - i
        for _d, nxt, _pushed in successors(lvl, s):
            assert h <= 1 + h_walk(lvl, nxt)


@pytest.mark.parametrize("seed", range(10))
def test_walk_is_exact_with_one_crate(seed):
    # with a single crate, the single-crate table IS the problem
    lvl = generate(seed, 8, 1)
    assert h_walk(lvl, lvl.initial) == bfs.solve(lvl).length


def test_robot_walk_counts_the_walk_to_any_crate():
    # the robot touches a crate already on its target: the next push may move that
    # crate, so no walk is certain (counting only off-target crates overestimates)
    lvl = parse_level("########\n#@*  $.#\n#      #\n########")
    assert robot_walk(lvl, lvl.initial) == 0
    far = parse_level("########\n#@   $.#\n#      #\n########")
    assert robot_walk(far, far.initial) == 3  # walks to the cell left of the crate


def test_walk_expands_no_more_than_matching_with_pruning():
    lvl = load_level(LEVELS[-1])
    assert solve("astar_walk", lvl).expanded <= solve("astar_pruning", lvl).expanded


def test_astar_expands_fewer_states_than_bfs():
    lvl = load_level(LEVELS[-1])
    assert astar.solve(lvl, heuristic="matching").expanded < bfs.solve(lvl).expanded


def test_unsolvable_detected():
    lvl = parse_level("######\n#@ $ #\n#.   #\n######")
    assert astar.solve(lvl).status == "unsolvable"


def test_live_generator_matches_batch_result():
    lvl = load_level(LEVELS[2])
    gen = astar.search(lvl, heuristic="manhattan", live=True)
    steps = 0
    try:
        while True:
            progress = next(gen)
            assert progress.f == progress.g + progress.h
            steps += 1
    except StopIteration as stop:
        live = stop.value
    batch = astar.solve(lvl, heuristic="manhattan")
    assert steps == live.expanded == batch.expanded
    assert live.path == batch.path


def test_heat_counts_expanded_states():
    lvl = load_level(LEVELS[1])
    heat = Heat()
    res = run(bfs.search(lvl, heat=heat))
    assert heat.states == res.expanded
    assert sum(heat.player.values()) == res.expanded


def test_dead_squares_corners_and_walls():
    lvl = parse_level(
        "#######\n"
        "#     #\n"
        "# $@. #\n"
        "#     #\n"
        "#######"
    )
    dead = dead_squares(lvl)
    for corner in [(1, 1), (1, 5), (3, 1), (3, 5)]:
        assert corner in dead
    # whole top and bottom rows run along a wall with no goal
    assert all((1, c) in dead for c in range(1, 6))
    assert (2, 2) not in dead and (2, 4) not in dead
    assert not (dead & lvl.goals)


def test_heat_cursor_rebuilds_any_prefix():
    lvl = load_level(LEVELS[2])
    heat = Heat()
    run(astar.search(lvl, heat=heat))
    cur = HeatCursor(heat)
    for n in [10, 3, len(heat.order), 0, 57, 56, len(heat.order)]:
        cur.seek(n)
        assert sum(cur.player.values()) == n
        assert all(v > 0 for v in cur.boxes.values())
    assert cur.player == heat.player and cur.boxes == heat.boxes
