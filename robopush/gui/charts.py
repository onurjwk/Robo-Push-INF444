"""Charts drawn with pygame: statistics screen, its pop-up panel and the PNG export.

The same code draws a chart in the app (cream card) and in a PNG for the report
(white background, drawn at a larger scale). Rules followed (dataviz):
  - every solver keeps one color AND one marker shape (theme.SOLVER_COLORS / MARKERS)
  - 2 px lines; markers >= 8 px with a 2 px ring of the background color
  - bars <= 24 px wide, 4 px rounded data end, anchored on the baseline
  - hairline solid grid, one y axis, legend + direct labels at the line ends
  - text is drawn in text colors, never in a series color
  - censored medians (some runs hit the time limit) are hollow markers and "≥"
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

import pygame

from ..analysis import METRICS, ROOT, Dataset, Point, format_mb, format_value, metric_solvers
from ..solvers import LABELS
from .theme import (
    AXIS,
    CARD,
    CARD_EDGE,
    DIM,
    FIELD_BG,
    GRID,
    MUTED,
    SOLVER_COLORS,
    SOLVER_MARKERS,
    SOLVER_SHORT,
    TEXT,
    Fonts,
    S,
    get_scale,
    set_scale,
)

FIGURES_DIR = ROOT / "results" / "figures"
EXPORT_DESIGN = (760, 470)  # design px of an exported figure
EXPORT_SCALE = 2.5  # -> 1900 x 1175 px, ~300 dpi at 16 cm wide


@dataclass(frozen=True)
class ChartStyle:
    bg: tuple
    text: tuple
    muted: tuple
    dim: tuple
    grid: tuple
    axis: tuple
    tip_bg: tuple
    tip_edge: tuple


APP_STYLE = ChartStyle(CARD, TEXT, MUTED, DIM, GRID, AXIS, FIELD_BG, CARD_EDGE)
PRINT_STYLE = ChartStyle(
    (255, 255, 255), (32, 32, 32), (84, 84, 84), (124, 124, 124), (228, 228, 228), (150, 150, 150),
    (255, 255, 255), (150, 150, 150),
)

TEXTS = {
    "en": {
        "x": "Number of crates",
        "room": "{n}×{n} room",
        "crates": "{k} crate",
        "crates_pl": "{k} crates",
        "censored": "Hollow marker = lower bound (≥): some runs hit the {t:g} s time limit",
        "censored_short": "Hollow marker = lower bound (≥)",
        "nodata": "No data for this room size",
        "nodataset": "No experiment data yet: run  python -m robopush.experiment",
        "partial": "{n} of {runs} runs",
        "first": "Crates",
        "mem_note": "MB = states × bytes per state, measured with tracemalloc",
    },
    "fr": {
        "x": "Nombre de caisses",
        "room": "salle {n}×{n}",
        "crates": "{k} caisse",
        "crates_pl": "{k} caisses",
        "censored": "Marqueur creux = borne inférieure (≥) : des exécutions ont atteint la limite de {t:g} s",
        "censored_short": "Marqueur creux = borne inférieure (≥)",
        "nodata": "Pas de données pour cette taille de salle",
        "nodataset": "Pas encore de données : lancer  python -m robopush.experiment",
        "partial": "{n} sur {runs} exécutions",
        "first": "Caisses",
        "mem_note": "Mo = états × octets par état, mesurés avec tracemalloc",
    },
}
TITLES_FR = {
    "expanded": ("États explorés", "états développés (médiane)"),
    "time": ("Temps d'exécution", "millisecondes (médiane)"),
    "memory": ("Mémoire", "états gardés en mémoire (médiane)"),
    "solved": ("Résolus dans le temps imparti", "% des niveaux résolus avant la limite"),
    "pruning": ("Effet de l'élagage", "% d'états en moins qu'A* · Matching"),
    "bstar": ("Qualité de l'heuristique", "facteur de branchement effectif b* (médiane)"),
}


def title_unit(metric: str, lang: str = "en") -> tuple[str, str]:
    if lang == "fr":
        return TITLES_FR[metric]
    m = METRICS[metric]
    return m.title, m.unit


def crates_text(k: int, lang: str = "en") -> str:
    t = TEXTS[lang]
    return (t["crates"] if k == 1 else t["crates_pl"]).format(k=k)


def tick_text(v: float) -> str:
    if v >= 1e6:
        return f"{v / 1e6:g}M"
    if v >= 1e3:
        return f"{v / 1e3:g}K"
    return f"{v:g}"


# ------------------------------------------------------------------- scales
@dataclass
class Scale:
    lo: float
    hi: float
    log: bool
    ticks: list[float]

    def frac(self, v: float) -> float:
        if self.log:
            return (math.log10(v) - self.lo) / (self.hi - self.lo)
        return (v - self.lo) / (self.hi - self.lo)


def nice_step(raw: float) -> float:
    e = math.floor(math.log10(raw))
    f = raw / 10**e
    return (1 if f <= 1 else 2 if f <= 2 else 5 if f <= 5 else 10) * 10**e


def make_scale(metric: str, values: list[float]) -> Scale:
    m = METRICS[metric]
    if m.log:
        vals = [v for v in values if v > 0] or [1.0]
        lo, hi = math.floor(math.log10(min(vals))), math.ceil(math.log10(max(vals)))
        if hi == lo:
            hi += 1
        ticks = []
        for e in range(lo, hi + 1):
            ticks.append(10.0**e)
            if hi - lo <= 2 and e < hi:
                ticks += [2 * 10.0**e, 5 * 10.0**e]
        return Scale(lo, hi, True, sorted(ticks))
    if metric in ("solved", "pruning"):
        lo = min(0.0, math.floor(min(values, default=0.0) / 20) * 20)
        return Scale(lo, 100.0, False, [lo + 20 * i for i in range(int((100 - lo) / 20) + 1)])
    lo = 1.0  # b*: 1 = the heuristic leads straight to the goal
    top = max(values, default=2.0)
    step = nice_step(max(0.05, (top - lo) / 4))
    hi = lo + step * math.ceil((top - lo) / step + 1e-9)
    if hi <= lo:
        hi = lo + step
    n = round((hi - lo) / step)
    return Scale(lo, hi, False, [round(lo + i * step, 6) for i in range(n + 1)])


# ------------------------------------------------------------------ markers
def marker_points(shape: str, c: tuple[float, float], r: float) -> list[tuple[float, float]]:
    x, y = c
    if shape == "square":
        a = r * 0.9
        return [(x - a, y - a), (x + a, y - a), (x + a, y + a), (x - a, y + a)]
    if shape == "triangle":
        return [(x, y - r * 1.2), (x + r * 1.15, y + r * 0.85), (x - r * 1.15, y + r * 0.85)]
    if shape == "diamond":
        a = r * 1.3
        return [(x, y - a), (x + a, y), (x, y + a), (x - a, y)]
    if shape == "star":  # a fat five-pointed star
        pts = []
        for i in range(10):
            rad = r * (1.35 if i % 2 == 0 else 0.68)
            ang = math.pi * (i / 5 - 0.5)
            pts.append((x + rad * math.cos(ang), y + rad * math.sin(ang)))
        return pts
    raise ValueError(shape)


def fill_shape(surf: pygame.Surface, shape: str, c: tuple[float, float], r: float, color) -> None:
    if r <= 0:
        return
    if shape == "circle":
        pygame.draw.aacircle(surf, color, (round(c[0]), round(c[1])), max(1, round(r)))
        return
    pts = marker_points(shape, c, r)
    pygame.draw.polygon(surf, color, pts)
    pygame.draw.aalines(surf, color, True, pts)


def draw_marker(surf, solver: str, c, r: float, bg, hollow: bool = False, ring: bool = True) -> None:
    """Marker of a solver: a ring of the background color, then the shape (hollow = lower bound)."""
    shape = SOLVER_MARKERS[solver]
    color = SOLVER_COLORS[solver]
    if ring:
        fill_shape(surf, shape, c, r + S(2), bg)
    fill_shape(surf, shape, c, r, color)
    if hollow:
        fill_shape(surf, shape, c, r - max(2, S(2.2)), bg)


def legend_rows(font, solvers: list[str], max_w: int) -> list[list[tuple[str, int]]]:
    """Lay the legend items out in rows of at most max_w pixels."""
    rows: list[list[tuple[str, int]]] = [[]]
    x = 0
    for s in solvers:
        w = S(20) + font.size(LABELS[s])[0]
        if rows[-1] and x + w > max_w:
            rows.append([])
            x = 0
        rows[-1].append((s, w))
        x += w + S(18)
    return rows if rows[0] else []


def draw_legend(surf, font, solvers: list[str], x: int, y: int, max_w: int, style: ChartStyle) -> int:
    """Draw the legend from (x, y); returns the y below it."""
    line = font.get_linesize() + S(4)
    for row in legend_rows(font, solvers, max_w):
        cx = x
        for s, w in row:
            draw_marker(surf, s, (cx + S(6), y + line // 2), S(5), style.bg, ring=False)
            text = font.render(LABELS[s], True, style.text)
            surf.blit(text, text.get_rect(midleft=(cx + S(16), y + line // 2)))
            cx += w + S(18)
        y += line
    return y


# -------------------------------------------------------------------- chart
@dataclass
class ChartGeom:
    plot: pygame.Rect
    xs: list[int]
    boxes: list[int]
    marks: dict[str, list[tuple[int, int, Point] | None]] = field(default_factory=dict)
    bar: bool = False

    def moved(self, dx: int, dy: int) -> ChartGeom:
        def shift(m):
            return (m[0] + dx, m[1] + dy, m[2]) if m else None

        marks = {s: [shift(m) for m in pts] for s, pts in self.marks.items()}
        return ChartGeom(self.plot.move(dx, dy), [x + dx for x in self.xs], self.boxes, marks, self.bar)

    def column_at(self, pos: tuple[int, int]) -> int | None:
        """Index of the crate count under the mouse (whole plot height is the hit target)."""
        if not self.xs or not self.plot.inflate(S(24), S(16)).collidepoint(pos):
            return None
        return min(range(len(self.xs)), key=lambda i: abs(self.xs[i] - pos[0]))


def blit(surf, font, text: str, color, anchor: str, pos) -> pygame.Rect:
    img = font.render(text, True, color)
    rect = img.get_rect(**{anchor: pos})
    surf.blit(img, rect)
    return rect


def draw_message(surf, fonts: Fonts, text: str, style: ChartStyle) -> ChartGeom:
    surf.fill(style.bg)
    r = surf.get_rect()
    blit(surf, fonts.body_b, text, style.muted, "center", r.center)
    return ChartGeom(pygame.Rect(0, 0, 0, 0), [], [])


def draw_chart(
    surf: pygame.Surface,
    fonts: Fonts,
    ds: Dataset | None,
    metric: str,
    size: int,
    style: ChartStyle = APP_STYLE,
    lang: str = "en",
    title: str | None = None,
) -> ChartGeom:
    """Draw a whole chart on `surf` (its full area); returns the geometry for hover."""
    t = TEXTS[lang]
    if ds is None:
        return draw_message(surf, fonts, t["nodataset"], style)
    ks = ds.boxes(size)
    if not ks:
        return draw_message(surf, fonts, t["nodata"], style)
    surf.fill(style.bg)
    W, H = surf.get_size()
    pad = S(14)
    solvers = metric_solvers(metric, ds.solvers)
    series = {s: ds.series(metric, size, s) for s in solvers}
    values = [p.value for pts in series.values() for p in pts if p.value is not None]
    scale = make_scale(metric, values)
    bar = metric == "pruning"

    y = pad
    if title:
        y = blit(surf, fonts.head, title, style.text, "topleft", (pad, y)).bottom + S(6)
    if len(solvers) > 1:
        y = draw_legend(surf, fonts.small, solvers, pad, y, W - 2 * pad, style) + S(2)
    unit = title_unit(metric, lang)[1]
    y = blit(surf, fonts.small, unit, style.muted, "topleft", (pad, y)).bottom + S(10)

    censored = any(p.censored for pts in series.values() for p in pts)
    note_h = fonts.small.get_linesize() + S(6) if censored else 0
    tick_w = max(fonts.small.size(tick_text(v) if scale.log else f"{v:g}")[0] for v in scale.ticks)
    end_w = 0 if bar else max(fonts.small.size(SOLVER_SHORT[s])[0] for s in solvers) + S(16)
    end_w = min(end_w, W // 5)
    plot = pygame.Rect(pad + tick_w + S(10), y, 0, 0)
    plot.width = W - pad - end_w - plot.left
    plot.height = H - pad - note_h - 2 * fonts.small.get_linesize() - S(14) - y
    if plot.width < S(60) or plot.height < S(40):
        return draw_message(surf, fonts, "…", style)

    def ymap(v: float) -> int:
        return round(plot.bottom - max(0.0, min(1.0, scale.frac(v))) * plot.height)

    # grid and y ticks
    line = max(1, S(1))
    for v in scale.ticks:
        yy = ymap(v)
        pygame.draw.line(surf, style.grid, (plot.left, yy), (plot.right, yy), line)
        label = tick_text(v) if scale.log else (f"{v:g}" if metric != "bstar" else f"{v:.2f}".rstrip("0").rstrip("."))
        blit(surf, fonts.small, label, style.muted, "midright", (plot.left - S(8), yy))
    base_v = 10**scale.lo if scale.log else max(scale.lo, 0.0) if scale.lo < 0 <= scale.hi else scale.lo
    base_y = ymap(base_v)
    pygame.draw.line(surf, style.axis, (plot.left, plot.bottom), (plot.right, plot.bottom), line)

    # x positions and labels
    n = len(ks)
    if bar:
        slot = plot.width / n
        xs = [round(plot.left + slot * (i + 0.5)) for i in range(n)]
    else:
        inset = S(22)
        span = plot.width - 2 * inset
        xs = [round(plot.left + inset + (span * i / (n - 1) if n > 1 else span / 2)) for i in range(n)]
    for x, k in zip(xs, ks):
        blit(surf, fonts.small, str(k), style.muted, "midtop", (x, plot.bottom + S(6)))
    xl = blit(surf, fonts.small, t["x"], style.muted, "midtop", (plot.centerx, plot.bottom + S(8) + fonts.small.get_linesize()))
    if censored:
        note = t["censored"].format(t=ds.time_limit)
        if fonts.small.size(note)[0] > W - 2 * pad:  # narrow figure: the short form
            note = t["censored_short"]
        blit(surf, fonts.small, note, style.dim, "topleft", (pad, xl.bottom + S(6)))

    geom = ChartGeom(plot, xs, ks, {}, bar)
    if bar:
        s = solvers[0]
        color = SOLVER_COLORS[s]
        width = min(S(24), round(plot.width / n * 0.45))
        zero = ymap(0.0) if scale.lo <= 0 else base_y
        best = max((i for i, p in enumerate(series[s]) if p.value is not None),
                   key=lambda i: series[s][i].value, default=None)
        marks = []
        for i, (x, p) in enumerate(zip(xs, series[s])):
            if p.value is None:
                marks.append(None)
                continue
            top = ymap(p.value)
            r = pygame.Rect(x - width // 2, min(top, zero), width, max(S(2), abs(zero - top)))
            radius = S(4)
            if p.value >= 0:
                pygame.draw.rect(surf, color, r, border_top_left_radius=radius, border_top_right_radius=radius)
            else:
                pygame.draw.rect(surf, color, r, border_bottom_left_radius=radius, border_bottom_right_radius=radius)
            marks.append((x, top, p))
            if i == best:  # one selective label: the largest effect
                blit(surf, fonts.small, format_value(metric, p), style.text, "midbottom", (x, r.top - S(4)))
        pygame.draw.line(surf, style.axis, (plot.left, zero), (plot.right, zero), line)
        geom.marks[s] = marks
        return geom

    # lines, then markers on top, then direct labels at the line ends
    for s in solvers:
        pts = [(x, ymap(p.value), p) if p.value is not None and (p.value > 0 or not scale.log) else None
               for x, p in zip(xs, series[s])]
        geom.marks[s] = pts
        color = SOLVER_COLORS[s]
        prev = None
        for m in pts:
            if m and prev:
                pygame.draw.aaline(surf, color, prev[:2], m[:2], max(1, S(2)))
            prev = m
    for s in solvers:
        for m in geom.marks[s]:
            if m:
                draw_marker(surf, s, m[:2], S(5), style.bg, hollow=m[2].censored)
    # Place direct end labels without overlap (1D isotonic relaxation per x column).
    ends = []
    for s in solvers:
        last = next((m for m in reversed(geom.marks[s]) if m), None)
        if last:
            ends.append((last[1], last[0], s))
    by_x: dict[int, list[tuple[int, str]]] = {}
    for yy, x, s in ends:
        by_x.setdefault(x, []).append((yy, s))
    lh = fonts.small.get_linesize()
    slot = lh + S(1)
    min_cy = plot.top + lh / 2 - S(4)
    max_cy = plot.bottom - lh / 2 - S(2)
    for x, items in sorted(by_x.items()):
        items.sort(key=lambda t: (t[0], solvers.index(t[1])))
        # Pool Adjacent Violators: minimum-displacement non-overlapping centers.
        blocks: list[list[float]] = []  # [sum_z, count]
        for i, (yy, _s) in enumerate(items):
            blocks.append([float(yy - i * slot), 1.0])
            while len(blocks) >= 2 and blocks[-1][0] / blocks[-1][1] < blocks[-2][0] / blocks[-2][1]:
                s2, c2 = blocks.pop()
                blocks[-1][0] += s2
                blocks[-1][1] += c2
        cys: list[float] = []
        idx = 0
        for sum_z, cnt in blocks:
            mean_z = sum_z / cnt
            for _ in range(int(cnt)):
                cys.append(mean_z + idx * slot)
                idx += 1
        # Keep the relaxed stack inside the plot's vertical bounds.
        if cys:
            cys[0] = max(cys[0], min_cy)
            for i in range(1, len(cys)):
                cys[i] = max(cys[i], cys[i - 1] + slot)
            cys[-1] = min(cys[-1], max_cy)
            for i in range(len(cys) - 2, -1, -1):
                cys[i] = min(cys[i], cys[i + 1] - slot)
        needs_leader = any(abs(cy - yy) > S(4) for (yy, _s), cy in zip(items, cys))
        gap = S(16) if needs_leader else S(11)
        for (yy, s), cy in zip(items, cys):
            img = fonts.small.render(SOLVER_SHORT[s], True, style.text)
            rect = img.get_rect(midleft=(x + gap, round(cy)))
            if rect.top >= plot.top - S(8) and rect.bottom <= plot.bottom + S(2) and rect.right <= W:
                if needs_leader:
                    lw = max(1, round(S(1) * 0.75))
                    pygame.draw.aaline(surf, SOLVER_COLORS[s], (x + S(7), yy), (rect.left - S(3), rect.centery), lw)
                surf.blit(img, rect)
    return geom


def draw_hover(screen, geom: ChartGeom, idx: int, fonts: Fonts, ds: Dataset, metric: str, size: int,
               style: ChartStyle = APP_STYLE, clip: pygame.Rect | None = None) -> None:
    """Crosshair at the hovered crate count and a tooltip with every solver's value."""
    x = geom.xs[idx]
    k = geom.boxes[idx]
    line = max(1, S(1))
    if not geom.bar:
        pygame.draw.line(screen, style.axis, (x, geom.plot.top), (x, geom.plot.bottom), line)
    rows = []
    for s, pts in geom.marks.items():
        m = pts[idx]
        p = m[2] if m else ds.point(metric, size, k, s)
        text = format_value(metric, p)
        if metric == "memory" and p.value is not None:
            mb = ds.megabytes(s, p.value)
            if mb is not None:
                text += f" · {format_mb(mb)}"
        if p.value is not None and p.n < p.runs:
            text += f"  ({p.n}/{p.runs})"
        rows.append((s, text))
        if m and not geom.bar:
            draw_marker(screen, s, m[:2], S(6.5), style.bg, hollow=p.censored)
    head = f"{crates_text(k)} · {size}×{size}"
    label_w = max(fonts.small.size(LABELS[s])[0] for s, _ in rows)
    value_w = max(fonts.body_b.size(v)[0] for _, v in rows)
    w = max(fonts.caps.size(head)[0], S(22) + label_w + S(18) + value_w) + S(24)
    row_h = S(22)
    h = S(34) + row_h * len(rows) + S(6)
    box = pygame.Rect(x + S(14), geom.plot.top + S(4), w, h)
    bounds = clip or screen.get_rect()
    # open towards the emptier side: right of the crosshair on the left half, left of it on the right half
    if x > geom.plot.centerx or box.right > bounds.right - S(4):
        box.right = x - S(14)
    box.clamp_ip(bounds)
    shadow = pygame.Surface(box.size, pygame.SRCALPHA)
    pygame.draw.rect(shadow, (0, 0, 0, 28), shadow.get_rect(), border_radius=S(8))
    screen.blit(shadow, box.move(0, S(3)))
    pygame.draw.rect(screen, style.tip_bg, box, border_radius=S(8))
    pygame.draw.rect(screen, style.tip_edge, box, max(1, S(1)), border_radius=S(8))
    blit(screen, fonts.caps, head.upper(), style.muted, "topleft", (box.left + S(12), box.top + S(10)))
    y = box.top + S(34)
    for s, text in rows:
        draw_marker(screen, s, (box.left + S(18), y + row_h // 2), S(4.5), style.tip_bg, ring=False)
        blit(screen, fonts.small, LABELS[s], style.muted, "midleft", (box.left + S(30), y + row_h // 2))
        blit(screen, fonts.body_b, text, style.text, "midright", (box.right - S(12), y + row_h // 2))
        y += row_h


# -------------------------------------------------------------------- table
def draw_table(surf: pygame.Surface, fonts: Fonts, ds: Dataset | None, metric: str, size: int,
               style: ChartStyle = APP_STYLE, lang: str = "en") -> None:
    """The chart's numbers as a table (accessibility, and to copy into the report)."""
    t = TEXTS[lang]
    if ds is None:
        draw_message(surf, fonts, t["nodataset"], style)
        return
    rows = ds.table(metric, size)
    if not rows:
        draw_message(surf, fonts, t["nodata"], style)
        return
    surf.fill(style.bg)
    W, H = surf.get_size()
    pad = S(14)
    solvers = metric_solvers(metric, ds.solvers)
    first_w = S(90)
    col_w = (W - 2 * pad - first_w) // max(1, len(solvers))
    y = pad
    blit(surf, fonts.small, title_unit(metric, lang)[1], style.muted, "topleft", (pad, y))
    y += fonts.small.get_linesize() + S(12)
    head_h = S(30)
    blit(surf, fonts.caps, t["first"].upper(), style.muted, "midleft", (pad + S(8), y + head_h // 2))
    for i, s in enumerate(solvers):
        right = pad + first_w + col_w * (i + 1) - S(10)
        label = LABELS[s]
        while fonts.caps.size(label.upper())[0] > col_w - S(30) and len(label) > 4:
            label = label[:-2] + "…"
        lr = blit(surf, fonts.caps, label.upper(), style.muted, "midright", (right, y + head_h // 2))
        draw_marker(surf, s, (lr.left - S(10), y + head_h // 2), S(4.5), style.bg, ring=False)
    y += head_h
    pygame.draw.line(surf, style.axis, (pad, y), (W - pad, y), max(1, S(1)))
    row_h = S(32)
    for j, row in enumerate(rows):
        if j % 2:
            pygame.draw.rect(surf, style.grid, (pad, y, W - 2 * pad, row_h))
        blit(surf, fonts.body_b, row[0], style.text, "midleft", (pad + S(8), y + row_h // 2))
        for i, cell in enumerate(row[1:]):
            right = pad + first_w + col_w * (i + 1) - S(10)
            font = fonts.body if len(cell) > 14 else fonts.body_b
            blit(surf, font, cell, style.text, "midright", (right, y + row_h // 2))
        y += row_h
    pygame.draw.line(surf, style.axis, (pad, y), (W - pad, y), max(1, S(1)))
    y += S(10)
    notes = []
    if any("≥" in c for row in rows for c in row):
        notes.append(t["censored"].format(t=ds.time_limit).split("= ", 1)[-1].replace("lower bound (≥)", "≥ = lower bound"))
    if metric == "memory":
        notes.append(t["mem_note"])
    if any("(n=" in c for row in rows for c in row):
        notes.append("n = runs used (solved by both solvers / solved)" if lang == "en"
                     else "n = exécutions utilisées (résolues)")
    for note in notes:
        if y + fonts.small.get_linesize() > H - S(4):
            break
        blit(surf, fonts.small, note, style.dim, "topleft", (pad, y))
        y += fonts.small.get_linesize() + S(2)


# ------------------------------------------------------------------- export
def figure_path(metric: str, size: int, lang: str = "en", folder: Path = FIGURES_DIR) -> Path:
    suffix = "" if lang == "en" else f"_{lang}"
    return folder / f"{metric}_{size}x{size}{suffix}.png"


def export_png(ds: Dataset, metric: str, size: int, path: Path | None = None, lang: str = "en",
               scale: float = EXPORT_SCALE, design: tuple[int, int] = EXPORT_DESIGN, title: bool = True) -> Path:
    """Render a chart on white, at high resolution, for the report. Needs pygame.font only.

    design: canvas in design px. Text keeps its design size, so a smaller canvas
    gives relatively larger text (use it for figures printed at half width).
    title=False leaves the title out (a LaTeX caption carries it).
    """
    if not pygame.font.get_init():
        pygame.font.init()
    path = path or figure_path(metric, size, lang)
    path.parent.mkdir(parents=True, exist_ok=True)
    old = get_scale()
    set_scale(scale)
    try:
        fonts = Fonts()
        surf = pygame.Surface((S(design[0]), S(design[1])))
        name, _unit = title_unit(metric, lang)
        room = TEXTS[lang]["room"].format(n=size)
        draw_chart(surf, fonts, ds, metric, size, PRINT_STYLE, lang, title=f"{name} · {room}" if title else None)
        pygame.image.save(surf, str(path))
    finally:
        set_scale(old)
    return path
