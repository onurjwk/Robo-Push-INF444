"""Export every chart of the experiment as PNG (for the report), without the app.

    python -m robopush.plots                 # French figures: results/figures/<chart>_<N>x<N>_fr.png
    python -m robopush.plots --lang en       # English figures: results/figures/<chart>_<N>x<N>.png
    python -m robopush.plots --lang both
    python -m robopush.plots --report        # the report's figures -> report/figures/ (French,
                                             # no title, sized for half a page width)

Also writes results/figures/tables.md: the numbers behind every chart, as
Markdown tables (same values as the table view of the app, T key).
Same drawing code as the statistics screen (gui/charts.py), on white.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from .analysis import CHARTS, EXPERIMENT_CSV, METRICS, Dataset, metric_solvers
from .solvers import LABELS

ROOT = Path(__file__).resolve().parent.parent
REPORT_DIR = ROOT / "report" / "figures"
# (chart, room size) printed in the report, chosen by the team
REPORT_FIGURES = [("expanded", 10), ("solved", 10), ("pruning", 8)]
REPORT_DESIGN = (440, 300)  # design px for a figure printed ~8.4 cm wide: 13 px text -> ~7 pt
REPORT_SCALE = 4.0


def write_tables(ds: Dataset, path: Path) -> None:
    lines = ["# ROBO-PUSH · experiment tables", "",
             f"{len(ds.rows):,} runs · {ds.seeds} seeds per cell · time limit {ds.time_limit:g} s. "
             "Medians; `≥` = lower bound (some runs hit the time limit).", ""]
    for metric in CHARTS:
        m = METRICS[metric]
        for size in ds.sizes:
            lines += [f"## {m.title} · {size}×{size}", "", f"_{m.unit}_", ""]
            head = ["Crates"] + [LABELS[s] for s in metric_solvers(metric, ds.solvers)]
            lines.append("| " + " | ".join(head) + " |")
            lines.append("|" + "---|" * len(head))
            for row in ds.table(metric, size):
                lines.append("| " + " | ".join(row) + " |")
            lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Export the experiment charts as PNG files")
    parser.add_argument("--csv", type=Path, default=EXPERIMENT_CSV, help="experiment results (default results/experiment.csv)")
    parser.add_argument("--out", type=Path, default=None, help="output folder (default results/figures)")
    parser.add_argument("--lang", choices=["fr", "en", "both"], default="fr", help="labels of the figures (default fr)")
    parser.add_argument("--report", action="store_true", help="only the report's figures, into report/figures/")
    args = parser.parse_args(argv)

    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    import pygame

    from .gui.charts import FIGURES_DIR, export_png, figure_path

    ds = Dataset.load(args.csv)
    if ds is None:
        parser.error(f"no data in {args.csv}: run  python -m robopush.experiment  first")
    if args.report:
        out = args.out or REPORT_DIR
        pygame.font.init()
        for metric, size in REPORT_FIGURES:
            export_png(ds, metric, size, out / f"{metric}_{size}x{size}.png", "fr", REPORT_SCALE, REPORT_DESIGN,
                       title=False)
        print(f"{len(REPORT_FIGURES)} report figures written to {out}")
        return
    out = args.out or FIGURES_DIR
    langs = ["fr", "en"] if args.lang == "both" else [args.lang]
    pygame.font.init()
    count = 0
    for lang in langs:
        for metric in CHARTS:
            for size in ds.sizes:
                export_png(ds, metric, size, figure_path(metric, size, lang, out), lang)
                count += 1
    out.mkdir(parents=True, exist_ok=True)
    write_tables(ds, out / "tables.md")
    print(f"{count} figures and tables.md written to {out}")


if __name__ == "__main__":
    main()
