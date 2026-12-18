"""Headless smoke test of the interface: home -> menu -> level -> solve -> replay -> menu."""

import os
import time
from pathlib import Path

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
pygame = pytest.importorskip("pygame")

from robopush.gui import App, GenSettings  # noqa: E402
from robopush.gui.app import heat_timeline  # noqa: E402
from robopush.level import load_levels  # noqa: E402

LEVELS_DIR = Path(__file__).resolve().parent.parent / "levels"


def wait_for_solver(app: App, timeout: float = 20.0) -> None:
    end = time.monotonic() + timeout
    while app.solving and time.monotonic() < end:
        app.poll_solver()
        time.sleep(0.01)
    assert not app.solving


@pytest.fixture(params=[1.0, 1.5], ids=["scale1", "scale1.5"])
def app(request, tmp_path):
    a = App(load_levels(LEVELS_DIR), gen=GenSettings(seed=7, size=8, boxes=2), scale=request.param,
            generated_dir=tmp_path, experiment_csv=tmp_path / "no_experiment.csv", figures_dir=tmp_path / "figures")
    assert a.scene == "home"
    a.draw()
    press(a, pygame.K_1, "1")  # HOME -> PROBLEMS
    assert a.scene == "menu"
    yield a
    pygame.quit()


def press(app: App, key: int, char: str = "") -> None:
    assert app.handle_key(key, char)
    app.draw()


def test_menu_to_sample_level_and_back(app):
    assert app.scene == "menu"
    app.draw()
    press(app, pygame.K_DOWN)
    press(app, pygame.K_RETURN)
    assert app.scene == "game" and app.sample_idx == 1
    press(app, pygame.K_RETURN)  # solve with the default solver (A* + pruning)
    wait_for_solver(app)
    assert app.playback is not None and app.result.solved
    press(app, pygame.K_END)
    press(app, pygame.K_ESCAPE)  # leave the replay
    press(app, pygame.K_ESCAPE)  # back to the menu
    assert app.scene == "menu"
    press(app, pygame.K_SPACE)  # resume the level
    assert app.scene == "game"
    press(app, pygame.K_m)
    press(app, pygame.K_ESCAPE)  # PROBLEMS -> HOME
    assert app.scene == "home"


def test_seed_code_typed_in_menu(app):
    for ch in "123-9-2":
        press(app, pygame.K_0 if ch.isdigit() else pygame.K_MINUS, ch)
    assert (app.gen.seed, app.gen.size, app.gen.boxes) == (123, 9, 2)
    press(app, pygame.K_RETURN)
    assert app.scene == "game" and app.seed == 123 and app.level.width == 9
    press(app, pygame.K_n)
    assert app.seed == 124
    press(app, pygame.K_e)
    assert (app.generated_dir / "seed_124_9x9_2.txt").exists()
    press(app, pygame.K_m)
    assert app.scene == "menu" and any(saved for _lvl, saved in app.samples)


def test_live_pruning_search_runs_to_replay(app):
    press(app, pygame.K_RETURN)  # open sample 1
    app.load_sample(len(app.levels) - 1)  # warehouse
    app.solver_idx = app.solver_keys.index("astar_pruning")
    press(app, pygame.K_l)
    app.live_speed = 7  # fastest rate
    for _ in range(2000):
        if app.live is None:
            break
        app.tick_live(1000)
        app.draw()
    assert app.live is None and app.playback is not None
    assert app.result.pruned > 0


def click_target(app: App, target: tuple) -> None:
    app.draw()
    rect = next(r for r, t in app.click_rects if t == target)
    assert app.handle_click(rect.center)


def test_stepper_arrows_are_clickable(app):
    size, boxes = app.gen.size, app.gen.boxes
    click_target(app, ("step", 1, 1))  # size ▶
    click_target(app, ("step", 1, 1))
    assert app.gen.size == size + 2
    click_target(app, ("step", 2, 1))  # crates ▶
    assert app.gen.boxes == boxes + 1
    click_target(app, ("step", 2, -1))  # crates ◀
    click_target(app, ("step", 1, -1))  # size ◀
    assert (app.gen.size, app.gen.boxes) == (size + 1, boxes)


def test_arrows_adjust_from_the_sample_panel(app):
    assert app.menu_focus == "samples"
    press(app, pygame.K_DOWN)  # still moves in the sample list
    assert app.menu_sel == 1
    app.seed_field = 1  # size
    press(app, pygame.K_RIGHT)
    assert app.menu_focus == "seed" and app.gen.size == 9


def test_menu_adjusts_size_and_crates(app):
    press(app, pygame.K_TAB)
    assert app.menu_focus == "seed"
    press(app, pygame.K_DOWN)  # size field
    for _ in range(20):
        press(app, pygame.K_RIGHT)
    assert app.gen.size == 10  # upper limit for now
    press(app, pygame.K_DOWN)  # crates field
    for _ in range(30):
        press(app, pygame.K_RIGHT)
    assert app.gen.boxes == 5
    press(app, pygame.K_UP)
    for _ in range(20):
        press(app, pygame.K_LEFT)
    assert app.gen.size == 5 and app.gen.boxes == 2


def open_warehouse(app: App, solver: str) -> None:
    press(app, pygame.K_RETURN)
    app.load_sample(len(app.levels) - 1)
    app.solver_idx = app.solver_keys.index(solver)


def test_replay_heatmap_follows_the_step(app):
    open_warehouse(app, "astar_matching")
    press(app, pygame.K_h)  # heatmap on: computed in the background
    wait_for_solver(app)
    app.poll_solver()
    assert app.result is not None and app.playback is None  # still manual mode
    press(app, pygame.K_RETURN)
    wait_for_solver(app)
    pb = app.playback
    cuts = pb.heat_cut
    assert cuts[0] == 1 and cuts[-1] == app.result.expanded
    assert cuts == sorted(cuts)  # the search reaches the path states in order
    for i in (0, 5, len(pb.frames) - 1, 2):
        pb.index = i
        counts, top = app.heat_counts()
        assert sum(counts.values()) == cuts[i]
        assert top == max(app.result.heat.player.values())
        app.draw()


def test_tab_switches_heatmap_and_replay_solver(app):
    open_warehouse(app, "astar_matching")
    press(app, pygame.K_RETURN)
    app.heat_mode = 1  # robot heatmap
    wait_for_solver(app)
    app.playback.playing = False
    app.playback.index = 7
    matching = app.result
    press(app, pygame.K_TAB)  # -> A* + pruning, not run yet: solved in the background
    assert app.solver_key == "astar_pruning"
    wait_for_solver(app)
    app.poll_solver()
    pb = app.playback
    assert pb.result is app.result is not matching
    assert pb.index == 7 and pb.result.expanded < matching.expanded
    counts, _top = app.heat_counts()
    assert sum(counts.values()) == pb.heat_cut[7]
    for _ in range(len(app.solver_keys) - 1):  # back to matching: cached, instant
        press(app, pygame.K_TAB)
        wait_for_solver(app)
        app.poll_solver()
    assert app.solver_key == "astar_matching" and app.playback.result is matching and app.playback.index == 7


def test_heat_timeline_without_heat():
    assert heat_timeline(None, [1, 2, 3]) == [0, 0, 0]
