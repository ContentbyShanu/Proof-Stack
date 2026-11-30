"""Basic charts: donut, gauge, sparkline, trend lines, columns."""

from __future__ import annotations

import math

from app.charts.canvas import Canvas, bezier
from app.theme import ThemePalette

Series = list[tuple[str, list[float], str]]  # (name, values, color)


def _nice_max(value: float) -> float:
    if value <= 4:
        return 4
    exponent = 10 ** math.floor(math.log10(value))
    for step in (1, 2, 4, 5, 8, 10):
        if value <= step * exponent:
            return step * exponent
    return 10 * exponent


def _smooth(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Monotone-looking smooth curve that never overshoots between points."""
    if len(points) < 3:
        return points
    result = [points[0]]
    for a, b in zip(points, points[1:]):
        dx = (b[0] - a[0]) * 0.45
        result.extend(
            bezier(a, (a[0] + dx, a[1]), (b[0] - dx, b[1]), b, steps=20)[1:]
        )
    return result


def donut(
    segments: list[tuple[str, float, str]],
    palette: ThemePalette,
    center_text: str,
    center_label: str = "",
    size: int = 180,
) -> str:
    c = Canvas(size, size)
    cx = cy = size / 2
    outer, inner = size / 2 - 3, size / 2 - 3 - size * 0.13
    total = sum(v for _, v, _ in segments)
    if total <= 0:
        c.sector(cx, cy, outer, inner, 0, 360, palette.border)
    else:
        visible = [(n, v, col) for n, v, col in segments if v > 0]
        gap = 2.2 if len(visible) > 1 else 0.0
        angle = 0.0
        for _, value, color in visible:
            sweep = 360.0 * value / total
            c.sector(cx, cy, outer, inner, angle + gap / 2,
                     angle + max(sweep - gap / 2, gap / 2 + 0.8), color)
            angle += sweep
    value_size = size * (0.19 if len(center_text) <= 4 else 0.14)
    c.text(cx, cy - (size * 0.055 if center_label else 0), center_text,
           palette.text_primary, value_size, bold=True, anchor="mm")
    if center_label:
        c.text(cx, cy + size * 0.12, center_label, palette.text_secondary,
               max(9, size * 0.065), anchor="mm")
    return c.to_base64()


def gauge_ring(
    value: float | None,
    color: str,
    palette: ThemePalette,
    label: str = "",
    size: int = 150,
) -> str:
    """270-degree score gauge. value is 0..100, or None for 'no data'."""
    c = Canvas(size, size)
    cx = cy = size / 2
    outer = size / 2 - 5
    inner = outer - size * 0.085
    start, span = -135.0, 270.0
    c.sector(cx, cy, outer, inner, start, start + span, palette.border)
    if value is not None:
        end = start + span * max(0.0, min(100.0, value)) / 100.0
        c.sector(cx, cy, outer, inner, start, end, color)
        mid_r = (outer + inner) / 2
        cap_r = (outer - inner) / 2
        for deg in (start, end):
            a = math.radians(deg - 90)
            c.circle(cx + mid_r * math.cos(a), cy + mid_r * math.sin(a), cap_r, color)
    shown = "—" if value is None else f"{value:.0f}" if value == round(value) else f"{value:.1f}"
    c.text(cx, cy - size * 0.03, shown, palette.text_primary, size * 0.2,
           bold=True, anchor="mm")
    if label:
        c.text(cx, cy + size * 0.17, label, color if value is not None else palette.text_secondary,
               size * 0.075, bold=True, anchor="mm")
    return c.to_base64()


def sparkline(
    values: list[float],
    color: str,
    width: int = 110,
    height: int = 38,
) -> str:
    c = Canvas(width, height)
    if not values:
        values = [0.0, 0.0]
    if len(values) == 1:
        values = [values[0], values[0]]
    low, high = min(values), max(values)
    span = high - low
    pad = 4

    def y_of(v: float) -> float:
        if span == 0:
            return height / 2
        return height - pad - (v - low) / span * (height - 2 * pad)

    points = [
        (pad + i * (width - 2 * pad) / (len(values) - 1), y_of(v))
        for i, v in enumerate(values)
    ]
    curve = _smooth(points)
    c.polygon(curve + [(points[-1][0], height), (points[0][0], height)], color, 0.14)
    c.line(curve, color, 2)
    c.circle(points[-1][0], points[-1][1], 2.8, color)
    return c.to_base64()


def _frame(c: Canvas, palette: ThemePalette, labels: list[str], top_value: float,
           left: float, top: float, right: float, bottom: float, centers: list[float],
           suffix: str = "") -> None:
    """Recessive gridlines, y ticks and thinned x labels."""
    for i in range(5):
        value = top_value * i / 4
        y = bottom - (bottom - top) * i / 4
        c.line([(left, y), (right, y)], palette.grid, 1)
        text = f"{value:.0f}" if value == round(value) else f"{value:.1f}"
        c.text(left - 8, y, text + suffix, palette.text_secondary, 10, anchor="rm")
    if not labels:
        return
    step = max(1, math.ceil(len(labels) / max(1, int((right - left) / 78))))
    last = len(labels) - 1
    for i, label in enumerate(labels):
        if i % step == 0 or (i == last and last % step > step / 2):
            x = max(left + 18, min(right - 18, centers[i]))
            c.text(x, bottom + 15, label, palette.text_secondary, 10, anchor="mm")


def stacked_area(
    labels: list[str],
    series: Series,
    palette: ThemePalette,
    width: int = 720,
    height: int = 250,
) -> str:
    """Stacked area chart. The first series sits at the bottom."""
    c = Canvas(width, height)
    left, top, right, bottom = 40, 12, width - 14, height - 30
    count = len(labels)
    totals = [sum(s[1][i] for s in series) for i in range(count)]
    top_value = _nice_max(max(totals, default=0))
    if count == 1:
        xs = [(left + right) / 2]
    else:
        xs = [left + i * (right - left) / (count - 1) for i in range(count)]
    _frame(c, palette, labels, top_value, left, top, right, bottom, xs)
    if count == 0:
        return c.to_base64()

    def y_of(v: float) -> float:
        return bottom - (bottom - top) * v / top_value

    if count == 1:
        base = 0.0
        for _, values, color in series:
            if values[0] > 0:
                c.rect(xs[0] - 22, y_of(base + values[0]) + 1, xs[0] + 22,
                       y_of(base) - 1, color, radius=3)
            base += values[0]
        c.text(xs[0], y_of(base) - 10, f"{base:.0f}", palette.text_primary, 12,
               bold=True, anchor="mm")
        return c.to_base64()

    base_values = [0.0] * count
    for _, values, color in series:
        upper_values = [b + v for b, v in zip(base_values, values)]
        if any(values):
            upper = _smooth([(x, y_of(v)) for x, v in zip(xs, upper_values)])
            lower = _smooth([(x, y_of(v)) for x, v in zip(xs, base_values)])
            c.polygon(upper + lower[::-1], color, 0.34)
            c.line(upper, color, 2)
        base_values = upper_values
    c.circle(xs[-1], y_of(base_values[-1]), 4, palette.text_primary,
             outline=palette.bg_card, outline_width=1.5)
    c.text(xs[-1] - 2, y_of(base_values[-1]) - 11, f"{base_values[-1]:.0f}",
           palette.text_primary, 11, bold=True, anchor="rm")
    return c.to_base64()


def line_trend(
    labels: list[str],
    series: Series,
    palette: ThemePalette,
    width: int = 720,
    height: int = 230,
    top_value: float | None = None,
    suffix: str = "",
) -> str:
    c = Canvas(width, height)
    left, top, right, bottom = 42, 12, width - 16, height - 30
    count = len(labels)
    peak = max((max(s[1], default=0) for s in series), default=0)
    ceiling = top_value or _nice_max(peak)
    if count == 1:
        xs = [(left + right) / 2]
    else:
        xs = [left + i * (right - left) / max(1, count - 1) for i in range(count)]
    _frame(c, palette, labels, ceiling, left, top, right, bottom, xs, suffix)
    for _, values, color in series:
        points = [(x, bottom - (bottom - top) * v / ceiling) for x, v in zip(xs, values)]
        if len(points) > 1:
            curve = _smooth(points)
            if len(series) == 1:
                c.polygon(curve + [(points[-1][0], bottom), (points[0][0], bottom)],
                          color, 0.16)
            c.line(curve, color, 2.2)
        for x, y in points:
            c.circle(x, y, 3.6, color, outline=palette.bg_card, outline_width=1.4)
        if count == 1:
            c.text(points[0][0], points[0][1] - 14, f"{values[0]:g}{suffix}",
                   palette.text_primary, 13, bold=True, anchor="mm")
    return c.to_base64()


def stacked_columns(
    labels: list[str],
    series: Series,
    palette: ThemePalette,
    width: int = 640,
    height: int = 240,
) -> str:
    c = Canvas(width, height)
    left, top, right, bottom = 40, 18, width - 12, height - 30
    count = len(labels)
    totals = [sum(s[1][i] for s in series) for i in range(count)]
    top_value = _nice_max(max(totals, default=0))
    slot = (right - left) / max(1, count)
    centers = [left + slot * (i + 0.5) for i in range(count)]
    short = [c.fit(label, 10, max(30, slot - 6)) for label in labels]
    _frame(c, palette, [], top_value, left, top, right, bottom, centers)
    bar = min(38.0, slot * 0.58)
    label_step = max(1, math.ceil(count / max(1, int((right - left) / 62))))
    for i, x in enumerate(centers):
        y = bottom
        for _, values, color in series:
            h = (bottom - top) * values[i] / top_value
            if h > 0:
                c.rect(x - bar / 2, y - h, x + bar / 2, y - min(2.0, h * 0.3),
                       color, radius=3)
                y -= h
        if totals[i] and count <= 16:
            c.text(x, y - 9, f"{totals[i]:.0f}", palette.text_primary, 10,
                   bold=True, anchor="mm")
        if i % label_step == 0:
            c.text(x, bottom + 15, short[i], palette.text_secondary, 10, anchor="mm")
    return c.to_base64()


def run_history(
    runs: list[dict],
    palette: ThemePalette,
    width: int = 640,
    height: int = 240,
) -> str:
    """Stacked passed/failed/skipped columns for stored test runs."""
    labels = [f"#{i + 1}" for i in range(len(runs))]
    series: Series = [
        ("Passed", [float(r["passed"]) for r in runs], palette.success),
        ("Failed", [float(r["failed"] + r["errors"]) for r in runs], palette.critical),
        ("Skipped", [float(r["skipped"]) for r in runs], palette.medium),
    ]
    return stacked_columns(labels, series, palette, width, height)


def theme_preview(palette: ThemePalette, width: int = 330, height: int = 190) -> str:
    """Miniature mock-up of the application in a given palette."""
    c = Canvas(width, height)
    c.rect(0, 0, width, height, palette.bg_main, radius=10,
           outline=palette.border)
    c.rect(1, 1, 70, height - 1, palette.bg_secondary, radius=9)
    c.line([(70, 1), (70, height - 1)], palette.border, 1)
    c.rect(12, 14, 28, 30, "#1D4ED8", radius=4)
    c.text(20, 22, "PS", "#FFFFFF", 8, bold=True, anchor="mm")
    for i in range(6):
        y = 46 + i * 19
        if i == 0:
            c.rect(8, y - 7, 62, y + 7, palette.accent, radius=4, alpha=0.18)
        c.rect(14, y - 2.5, 20, y + 2.5, palette.accent if i == 0 else palette.text_secondary, radius=2)
        c.rect(26, y - 2, 56, y + 2, palette.text_secondary, radius=2, alpha=0.5)
    for i, col in enumerate((palette.accent, palette.success, palette.high)):
        x = 82 + i * 80
        c.rect(x, 14, x + 72, 58, palette.bg_card, radius=6, outline=palette.border)
        c.rect(x + 8, 22, x + 38, 26, palette.text_secondary, radius=2, alpha=0.6)
        c.rect(x + 8, 34, x + 28, 46, palette.text_primary, radius=2)
        c.rect(x + 46, 42, x + 64, 46, col, radius=2)
    c.rect(82, 68, 234, 176, palette.bg_card, radius=6, outline=palette.border)
    points = [(92 + i * 26, y) for i, y in enumerate((148, 126, 138, 104, 112, 88))]
    curve = _smooth(points)
    c.polygon(curve + [(222, 164), (92, 164)], palette.accent, 0.2)
    c.line(curve, palette.accent, 2)
    c.rect(242, 68, 314, 176, palette.bg_card, radius=6, outline=palette.border)
    angle = 0
    for value, col in ((45, palette.success), (25, palette.low), (18, palette.high), (12, palette.critical)):
        sweep = value * 3.6
        c.sector(278, 118, 26, 17, angle + 2, angle + sweep - 1, col)
        angle += sweep
    return c.to_base64()
