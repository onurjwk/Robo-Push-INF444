"""Measurements, experiment, analysis, charts and the new screens (home, statistics, algorithms, compare)."""

import csv
import os
import time
from pathlib import Path

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from robopush import experiment  # noqa: E402
from robopush.analysis import CHARTS, Dataset, Point, censored_median, format_value  # noqa: E402
from robopush.level import load_levels, parse_level  # noqa: E402
from robopush.metrics import effective_branching, run_metrics  # noqa: E402
from robopush.solvers import SOLVERS, solve  # noqa: E402

LEVELS_DIR = Path(__file__).resolve().parent.parent / "levels"
SMALL = parse_level("#######\n#@ $ .#\n#  $ .#\n#######", "small")


# ----------------------------------------------------------------- metrics
def test_effective_branching_known_values():
    assert effective_branching(3, 1) == pytest.approx(3.0, abs=1e-4)  # 1 + b = 4
    assert effective_branching(6, 2) == pytest.approx(2.0, abs=1e-4)  # 1 + b + b^2 = 7
    assert effective_branching(14, 3) == pytest.approx(2.0, abs=1e-4)  # 1 + 2 + 4 + 8 = 15
    assert effective_branching(2, 5) == 1.0  # fewer nodes than the path itself
    assert effective_branching(0, 3) is None and effective_branching(5, 0) is None


@pytest.mark.parametrize("name", list(SOLVERS))
def test_peak_frontier_and_stored(name):
    res = solve(name, SMALL)
    assert res.solved
    assert res.stored == res.generated >= res.expanded
    assert res.peak_frontier >= 1
    if name == "bfs":  # a FIFO queue only holds distinct discovered states
        assert res.peak_frontier <= res.stored


def test_run_metrics_row():
    row = run_metrics("astar_matching", SMALL)
    assert row["status"] == "solved" and row["length"] > 0
    assert row["h0"] <= row["length"]  # admissible
    assert row["b_star"] >= 1.0
    mem = run_metrics("astar_matching", SMALL, memory=True)
    assert mem["mem_bytes"] > 0


# -------------------------------------------------------------- experiment
@pytest.fixture(scope="module")
def experiment_csv(tmp_path_factory):
    out = tmp_path_factory.mktemp("exp") / "experiment.csv"
    experiment.main(["--sizes", "5", "--seeds", "2", "--time-limit", "5", "--out", str(out), "--no-calibration"])
    return out


def test_experiment_writes_every_run_and_resumes(experiment_csv, capsys):
    with experiment_csv.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 2 * 2 * len(SOLVERS)  # crates 1-2 at 5x5, 2 seeds, every solver
    assert experiment.meta_path(experiment_csv).exists()
    experiment.main(["--sizes", "5", "--seeds", "2", "--time-limit", "5", "--out", str(experiment_csv),
                     "--no-calibration"])  # nothing left to do
    with experiment_csv.open(encoding="utf-8") as f:
        assert len(list(csv.DictReader(f))) == len(rows)


def test_experiment_resumes_a_cut_run(tmp_path):
    out = tmp_path / "cut.csv"
    args = ["--sizes", "5", "--seeds", "2", "--time-limit", "5", "--solvers", "bfs", "--out", str(out), "--no-calibration"]
    experiment.main(args)
    lines = out.read_text(encoding="utf-8").splitlines()
    out.write_text("\n".join(lines[:-2]) + "\n", encoding="utf-8")  # lose the last two runs
    experiment.main(args)
    again = out.read_text(encoding="utf-8").splitlines()
    assert len(again) == len(lines)
    keys = [tuple(r[k] for k in ("size", "boxes", "seed", "solver")) for r in csv.DictReader(again)]
    assert len(keys) == len(set(keys))


# ---------------------------------------------------------------- analysis
def test_censored_median():
    p = censored_median([(10.0, False), (20.0, False), (5.0, True)], 3)
    assert p.value == 10.0 and p.censored  # the lower bound 5 might really be above 10
    p = censored_median([(10.0, False), (20.0, False), (30.0, True)], 3)
    assert p.value == 20.0 and not p.censored  # a lower bound above the median cannot move it
    assert format_value("expanded", Point(3, 12_345.0, True)) == "≥ 12K"


def test_dataset_points_and_table(experiment_csv):
    ds = Dataset.load(experiment_csv)
    assert ds is not None and ds.sizes == [5] and ds.boxes(5) == [1, 2]
    assert ds.solvers == list(SOLVERS)
    for metric in CHARTS:
        table = ds.table(metric, 5)
        assert len(table) == 2
        assert len(table[0]) == 2 if metric == "pruning" else 1 + len(SOLVERS)
    assert ds.point("solved", 5, 1, "bfs").value == 100.0
    shared, differ = ds.length_check()
    assert shared > 0 and differ == 0  # every solver is optimal
    assert ds.findings(5)


def test_missing_dataset(tmp_path):
    assert Dataset.load(tmp_path / "nothing.csv") is None


# ------------------------------------------------------------------- charts
def test_export_png(experiment_csv, tmp_path):
    pygame = pytest.importorskip("pygame")
    from robopush.gui.charts import export_png, figure_path

    ds = Dataset.load(experiment_csv)
    for metric in CHARTS:
        path = export_png(ds, metric, 5, figure_path(metric, 5, "fr", tmp_path), lang="fr", scale=1.0)
        assert path.exists() and path.name == f"{metric}_5x5_fr.png"
        assert pygame.image.load(str(path)).get_size() == (760, 470)


def test_plots_cli(experiment_csv, tmp_path):
    pytest.importorskip("pygame")
    from robopush import plots

    plots.main(["--csv", str(experiment_csv), "--out", str(tmp_path), "--lang", "en"])
    assert len(list(tmp_path.glob("*.png"))) == len(CHARTS)
    assert "Explored states" in (tmp_path / "tables.md").read_text(encoding="utf-8")


# ---------------------------------------------------------------------- GUI
@pytest.fixture(params=[1.0, 1.5], ids=["scale1", "scale1.5"])
def app(request, tmp_path, experiment_csv):
    pygame = pytest.importorskip("pygame")
    from robopush.gui import App

    a = App(load_levels(LEVELS_DIR), scale=request.param, generated_dir=tmp_path, experiment_csv=experiment_csv,
            figures_dir=tmp_path / "figures")
    yield a
    pygame.quit()


def press(app, key, char=""):
    assert app.handle_key(key, char)
    app.draw()


def test_home_statistics_popup_table_export(app):
    import pygame

    assert app.scene == "home"
    app.draw()
    press(app, pygame.K_RIGHT)
    press(app, pygame.K_RETURN)  # STATISTICS
    assert app.scene == "stats" and app.dataset is not None and app.stat_size == 5
    for i in range(len(CHARTS)):
        press(app, pygame.K_1 + i, str(i + 1))
        assert app.chart_key == CHARTS[i]
    press(app, pygame.K_1, "1")
    press(app, pygame.K_RETURN)  # pop-up panel
    assert app.popup == "chart" and not app.popup_table
    assert all(t[0] in ("outside", "inside", "room", "view") for _r, t in app.click_rects)  # modal
    press(app, pygame.K_t)
    assert app.popup_table
    press(app, pygame.K_e)
    assert (app.figures_dir / "expanded_5x5.png").exists()
    assert (app.figures_dir / "expanded_5x5_fr.png").exists()
    press(app, pygame.K_DOWN)
    assert app.chart_key == "time" and app.popup == "chart"
    press(app, pygame.K_ESCAPE)
    assert app.popup is None
    press(app, pygame.K_ESCAPE)
    assert app.scene == "home"


def test_chart_hover_geometry(app):
    import pygame

    app.open_stats()
    app.draw()
    surf, geom = app.chart_surface((600, 400), False)
    assert geom is not None and geom.boxes == [1, 2] and len(geom.xs) == 2
    moved = geom.moved(10, 20)
    assert moved.column_at((moved.xs[1], moved.plot.centery)) == 1
    assert moved.column_at((0, 0)) is None
    from robopush.gui.charts import draw_hover

    draw_hover(app.screen, moved, 1, app.F, app.dataset, app.chart_key, app.stat_size)
    assert pygame.display.get_init()


def test_breadcrumb_click_goes_home(app):
    import pygame

    press(app, pygame.K_3, "3")  # ALGORITHMS
    assert app.scene == "algos"
    app.draw()
    rect = next(r for r, t in app.click_rects if t == ("crumb", "home"))
    assert app.handle_click(rect.center)
    assert app.scene == "home"


def test_algorithms_try_it_opens_problems_with_the_solver(app):
    import pygame

    press(app, pygame.K_3, "3")
    for i in range(6):
        press(app, pygame.K_1 + i, str(i + 1))  # every topic draws
    press(app, pygame.K_3, "3")  # A* · Matching
    press(app, pygame.K_RETURN)
    assert app.scene == "menu" and app.solver_key == "astar_matching" and app.menu_tip


def test_compare_popup_runs_every_solver(app):
    import pygame

    press(app, pygame.K_1, "1")
    press(app, pygame.K_RETURN)  # first sample level
    assert app.scene == "game"
    press(app, pygame.K_c)
    assert app.popup == "compare"
    end = time.monotonic() + 30
    while (len(app.runs) < len(SOLVERS) or app.solving) and time.monotonic() < end:
        app.poll_solver()
        app.tick_compare()
        app.draw()
        time.sleep(0.005)
    assert set(app.runs) == set(SOLVERS)
    assert len({r.length for r in app.runs.values()}) == 1  # all optimal
    assert app.playback is None  # comparison runs do not start a replay
    app.compare_sel = app.solver_keys.index("bfs")
    press(app, pygame.K_RETURN)  # replay BFS's solution
    assert app.popup is None and app.playback is not None and app.solver_key == "bfs"
