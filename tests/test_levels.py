"""Every level shipped in levels/ must parse and be solvable by the BFS baseline."""

from pathlib import Path

import pytest

from robopush import is_solved, load_level, replay
from robopush.solvers import bfs

LEVELS = sorted((Path(__file__).resolve().parent.parent / "levels").glob("*.txt"))


@pytest.mark.parametrize("path", LEVELS, ids=[p.stem for p in LEVELS])
def test_level_solvable(path):
    lvl = load_level(path)
    res = bfs.solve(lvl, time_limit=30)
    assert res.solved, f"{path.name}: {res.status}"
    assert is_solved(lvl, replay(lvl, res.path)[-1])
