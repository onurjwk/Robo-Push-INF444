import pytest

from robopush import Direction, is_solved, parse_level, replay, step, to_lurd
from robopush.solvers import bfs

LINE = """
#######
#@ $ .#
#######
"""


def test_parse_basic():
    lvl = parse_level(LINE)
    assert lvl.width == 7 and lvl.height == 3
    assert lvl.initial.player == (1, 1)
    assert lvl.initial.boxes == {(1, 3)}
    assert lvl.goals == {(1, 5)}
    assert (1, 2) in lvl.floor and (0, 0) not in lvl.floor


def test_parse_box_and_robot_on_goal():
    lvl = parse_level("#####\n#+*.#\n# $ #\n#####")
    assert lvl.initial.player in lvl.goals
    assert (1, 2) in lvl.goals and (1, 2) in lvl.initial.boxes


@pytest.mark.parametrize(
    "text",
    [
        "#####\n# $.#\n#####",  # no robot
        "#####\n#@$ #\n#####",  # more boxes than goals
        "#####\n#@$.\n#####",  # not enclosed
        "#####\n#@$x#\n#####",  # unknown symbol
    ],
)
def test_parse_errors(text):
    with pytest.raises(ValueError):
        parse_level(text)


def test_move_push_and_blocked():
    lvl = parse_level(LINE)
    s = lvl.initial
    assert step(lvl, s, Direction.LEFT) is None  # wall
    s, pushed = step(lvl, s, Direction.RIGHT)
    assert s.player == (1, 2) and not pushed
    s, pushed = step(lvl, s, Direction.RIGHT)
    assert pushed and s.boxes == {(1, 4)}
    s, pushed = step(lvl, s, Direction.RIGHT)
    assert pushed and is_solved(lvl, s)
    assert step(lvl, s, Direction.RIGHT) is None  # box against wall


def test_cannot_push_two_boxes():
    lvl = parse_level("#######\n#@$$..#\n#######")
    assert step(lvl, lvl.initial, Direction.RIGHT) is None


def test_bfs_optimal_on_line():
    lvl = parse_level(LINE)
    res = bfs.solve(lvl)
    assert res.solved and res.length == 3
    assert to_lurd(lvl, res.path) == "rRR"
    assert is_solved(lvl, replay(lvl, res.path)[-1])


def test_bfs_unsolvable():
    # The box is against the top wall: it can only slide along row 1, never reach row 2.
    lvl = parse_level("######\n#@ $ #\n#.   #\n######")
    res = bfs.solve(lvl)
    assert res.status == "unsolvable"
