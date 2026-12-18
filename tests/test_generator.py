import pytest

from robopush import is_solved, replay
from robopush.generator import generate, level_code, max_boxes, parse_code
from robopush.level import parse_level, to_xsb
from robopush.solvers import solve
from robopush.solvers.deadlock import dead_squares


def test_same_seed_same_level():
    assert to_xsb(generate(123)) == to_xsb(generate(123))


def test_different_seeds_differ():
    levels = {to_xsb(generate(s)) for s in range(10)}
    assert len(levels) == 10


@pytest.mark.parametrize("size", [5, 6, 8, 10])
def test_square_size_is_respected(size):
    lvl = generate(5, size=size, boxes=min(2, max_boxes(size)))
    assert (lvl.width, lvl.height) == (size, size)
    assert f"{size}×{size}" in lvl.name


def test_parameters_are_respected():
    lvl = generate(5, size=10, boxes=4)
    assert len(lvl.initial.boxes) == 4 == len(lvl.goals)
    assert "seed 5" in lvl.name.lower()


@pytest.mark.parametrize("seed", range(20))
def test_generated_levels_are_solvable(seed):
    lvl = generate(seed, size=7, boxes=2)
    res = solve("astar_pruning", lvl, time_limit=10)
    assert res.solved
    assert is_solved(lvl, replay(lvl, res.path)[-1])


@pytest.mark.parametrize("size", range(5, 11))
def test_no_crate_starts_on_a_target(size):
    for k in sorted({1, 2, max_boxes(size)}):
        if k > max_boxes(size):
            continue
        for seed in range(25):
            lvl = generate(seed, size=size, boxes=k)
            assert not (lvl.initial.boxes & lvl.goals), (seed, size, k)
            # reverse play never pulls a crate onto a dead square
            assert not (lvl.initial.boxes & dead_squares(lvl))


def test_limits_for_now():
    # 10x10 and 5 crates at most (until the solvers are fast enough for more)
    assert max_boxes(5) == 2 and max_boxes(8) == 5 and max_boxes(10) == 5


def test_level_code_round_trip():
    assert level_code(48213, 8, 3) == "48213-8-3"
    assert parse_code(" 48213-8-3 ") == (48213, 8, 3)


@pytest.mark.parametrize("code", ["48213", "a-8-3", "1-4-1", "1-8-0", "1-8-6", "1-10-6", "1-11-2"])
def test_bad_codes_are_rejected(code):
    with pytest.raises(ValueError):
        parse_code(code)


def test_to_xsb_round_trip():
    text = "; Test\n#######\n#@ $ .#\n# *+  #\n#######\n"
    lvl = parse_level(text.replace("+", "."))
    assert parse_level(to_xsb(lvl)) == lvl


@pytest.mark.parametrize("kwargs", [{"size": 4}, {"size": 11}, {"boxes": 0}, {"size": 10, "boxes": 6}, {"size": 5, "boxes": 3}])
def test_invalid_parameters(kwargs):
    with pytest.raises(ValueError):
        generate(0, **kwargs)
