"""Relationship charts: network graph, layered flow, blast radius, sunburst,
treemap, heatmaps, Sankey and pipeline."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
import math
import random

from app.charts.canvas import Canvas, bezier, mix
from app.theme import ThemePalette


def short_name(module: str) -> str:
    """Last part of a dotted module name."""
    return module.split(".")[-1] if module else module


def _arrow(c: Canvas, tip, tail, color: str, alpha: float, size: float = 6.0) -> None:
    angle = math.atan2(tip[1] - tail[1], tip[0] - tail[0])
    left = (tip[0] - size * math.cos(angle - 0.45), tip[1] - size * math.sin(angle - 0.45))
    right = (tip[0] - size * math.cos(angle + 0.45), tip[1] - size * math.sin(angle + 0.45))
    c.polygon([tip, left, right], color, alpha)


def _place_labels(c: Canvas, items, palette: ThemePalette) -> None:
    """Draw node labels, skipping the ones that would collide.

    items: (priority, x, y, radius, text, bold)
    """
    taken: list[tuple[float, float, float, float]] = [
        (x - r, y - r, x + r, y + r) for _, x, y, r, _, _ in items
    ]
    for _, x, y, r, text, bold in sorted(items, key=lambda it: -it[0]):
        size = 11.5 if bold else 10.5
        text = c.fit(text, size, 150, bold)
        w = c.text_width(text, size, bold)
        options = [
            (x - w / 2, y + r + 3),
            (x - w / 2, y - r - 17),
            (x + r + 5, y - 7),
            (x - r - 5 - w, y - 7),
        ]
        for left, top in options:
            left = max(4, min(c.width - w - 4, left))
            top = max(3, min(c.height - 17, top))
            box = (left - 2, top, left + w + 2, top + 14)
            if all(
                box[2] <= other[0] or box[0] >= other[2]
                or box[3] <= other[1] or box[1] >= other[3]
                for other in taken
            ):
                taken.append(box)
                c.rect(box[0], box[1], box[2], box[3], palette.bg_card, radius=3, alpha=0.78)
                c.text(left, top + 7, text,
                       palette.text_primary if bold else palette.text_secondary,
                       size, bold=bold)
                break


def force_layout(
    nodes: list[str], edges: list[tuple[str, str]], iterations: int = 260, seed: int = 7
) -> dict[str, tuple[float, float]]:
    """Fruchterman-Reingold layout (pure Python). Returns positions in 0..1."""
    if not nodes:
        return {}
    if len(nodes) == 1:
        return {nodes[0]: (0.5, 0.5)}
    rng = random.Random(seed)
    count = len(nodes)
    index = {n: i for i, n in enumerate(nodes)}
    # Start on a circle so results are stable and rarely tangled.
    pos = [
        [0.5 + 0.4 * math.cos(math.tau * i / count) + rng.uniform(-0.03, 0.03),
         0.5 + 0.4 * math.sin(math.tau * i / count) + rng.uniform(-0.03, 0.03)]
        for i in range(count)
    ]
    links = [(index[a], index[b]) for a, b in edges if a in index and b in index and a != b]
    k = 0.9 / math.sqrt(count)
    if count > 90:
        iterations = max(80, int(iterations * 90 / count))
    temperature = 0.12
    cooling = temperature / (iterations + 1)
    for _ in range(iterations):
        disp = [[0.0, 0.0] for _ in range(count)]
        for i in range(count):
            xi, yi = pos[i]
            for j in range(i + 1, count):
                dx, dy = xi - pos[j][0], yi - pos[j][1]
                d2 = dx * dx + dy * dy or 1e-6
                force = k * k / d2
                disp[i][0] += dx * force
                disp[i][1] += dy * force
                disp[j][0] -= dx * force
                disp[j][1] -= dy * force
        for a, b in links:
            dx, dy = pos[a][0] - pos[b][0], pos[a][1] - pos[b][1]
            dist = math.hypot(dx, dy) or 1e-6
            force = dist / k
            disp[a][0] -= dx * force * 0.7
            disp[a][1] -= dy * force * 0.7
            disp[b][0] += dx * force * 0.7
            disp[b][1] += dy * force * 0.7
        for i in range(count):
            # Gentle gravity keeps disconnected nodes on screen.
            disp[i][0] += (0.5 - pos[i][0]) * k * 1.6
            disp[i][1] += (0.5 - pos[i][1]) * k * 1.6
            length = math.hypot(*disp[i]) or 1e-9
            step = min(length, temperature)
            pos[i][0] += disp[i][0] / length * step
            pos[i][1] += disp[i][1] / length * step
        temperature -= cooling
    xs = [p[0] for p in pos]
    ys = [p[1] for p in pos]
    span_x = (max(xs) - min(xs)) or 1.0
    span_y = (max(ys) - min(ys)) or 1.0
    return {
        n: ((pos[i][0] - min(xs)) / span_x, (pos[i][1] - min(ys)) / span_y)
        for n, i in index.items()
    }


def network_graph(
    positions: dict[str, tuple[float, float]],
    edges: list[tuple[str, str]],
    colors: dict[str, str],
    palette: ThemePalette,
    selected: str | None = None,
    cycle_edges: set[tuple[str, str]] | None = None,
    labels: dict[str, str] | None = None,
    width: int = 760,
    height: int = 500,
) -> str:
    """Node-and-line dependency graph. Edge A -> B means A imports B."""
    c = Canvas(width, height)
    cycle_edges = cycle_edges or set()
    pad_x, pad_y = 56, 40
    xy = {
        n: (pad_x + x * (width - 2 * pad_x), pad_y + y * (height - 2 * pad_y))
        for n, (x, y) in positions.items()
    }
    degree: dict[str, int] = defaultdict(int)
    incoming: dict[str, int] = defaultdict(int)
    for a, b in edges:
        degree[a] += 1
        degree[b] += 1
        incoming[b] += 1
    crowd = max(0.55, min(1.0, 28 / max(1, len(xy)) + 0.4))
    radius = {n: (5.5 + min(15.0, 3.4 * math.sqrt(incoming[n]))) * crowd for n in xy}

    neighbors = set()
    if selected in xy:
        neighbors = {b for a, b in edges if a == selected} | {a for a, b in edges if b == selected}

    def edge_style(a, b):
        if selected in xy:
            if b == selected:  # importers of the selected module
                return palette.high, 0.95, 2.0
            if a == selected:  # what it imports
                return palette.low, 0.95, 2.0
            return palette.text_secondary, 0.12, 1.0
        if (a, b) in cycle_edges:
            return palette.critical, 0.9, 1.8
        return palette.text_secondary, 0.38, 1.1

    ordered = sorted(edges, key=lambda e: selected in e)
    for a, b in ordered:
        if a not in xy or b not in xy:
            continue
        (x0, y0), (x1, y1) = xy[a], xy[b]
        dx, dy = x1 - x0, y1 - y0
        dist = math.hypot(dx, dy) or 1.0
        bend = 0.09
        control = ((x0 + x1) / 2 - dy * bend, (y0 + y1) / 2 + dx * bend)
        curve = bezier((x0, y0), control, control, (x1, y1), steps=24)
        # Trim the curve at the target node's edge so the arrow stays visible.
        cut = radius[b] + 2
        while len(curve) > 2 and math.hypot(curve[-1][0] - x1, curve[-1][1] - y1) < cut:
            curve.pop()
        color, alpha, stroke = edge_style(a, b)
        c.line(curve, mix(palette.bg_card, color, alpha), stroke)
        if dist > radius[a] + radius[b] + 8:
            _arrow(c, curve[-1], curve[-3 if len(curve) > 3 else 0], color, alpha)

    label_items = []
    for n, (x, y) in xy.items():
        color = colors.get(n, palette.accent)
        dim = selected in xy and n != selected and n not in neighbors
        r = radius[n]
        if n == selected:
            c.glow(x, y, r, color, 0.3)
        if dim:
            c.circle(x, y, r, mix(palette.bg_card, color, 0.25))
        else:
            c.circle(x, y, r, color, outline=palette.bg_card, outline_width=1.6)
        if n == selected:
            c.circle(x, y, r + 3.5, outline=palette.text_primary, outline_width=1.8)
        if not dim:
            priority = 1000 if n == selected else (500 if n in neighbors else degree[n])
            text = (labels or {}).get(n) or short_name(n)
            label_items.append((priority, x, y, r, text, n == selected))
    limit = 44
    _place_labels(c, sorted(label_items, key=lambda it: -it[0])[:limit], palette)
    return c.to_base64()


def layered_flow(
    columns: list[list[str]],
    edges: list[tuple[str, str]],
    colors: dict[str, str],
    palette: ThemePalette,
    selected: str | None = None,
    width: int = 760,
    height: int = 500,
    column_titles: list[str] | None = None,
) -> str:
    """Left-to-right dependency flow with smooth bundled curves."""
    c = Canvas(width, height)
    columns = [col for col in columns if col]
    if not columns:
        return c.to_base64()
    n_cols = len(columns)
    gap = 26 if n_cols > 4 else 46
    box_w = min(168.0, (width - 20 - gap * (n_cols - 1)) / n_cols)
    step_x = (width - 20 - box_w) / max(1, n_cols - 1)
    boxes: dict[str, tuple[float, float, float]] = {}
    top = 30
    for i, col in enumerate(columns):
        x = 10 + step_x * i if n_cols > 1 else (width - box_w) / 2
        avail = height - top - 8
        slot = min(40.0, avail / len(col))
        h = max(3.0, min(26.0, slot - 4))
        start = top + (avail - slot * len(col)) / 2
        for j, node in enumerate(col):
            boxes[node] = (x, start + slot * j + slot / 2, h)
        title = (column_titles[i] if column_titles and i < len(column_titles) else f"Layer {i + 1}")
        c.text(x + box_w / 2, 13, c.fit(title, 10, box_w, True), palette.text_secondary,
               10, bold=True, anchor="mm")

    for a, b in sorted(edges, key=lambda e: selected in e):
        if a not in boxes or b not in boxes:
            continue
        ax, ay, _ = boxes[a]
        bx, by, _ = boxes[b]
        if ax < bx:
            p0, p3 = (ax + box_w, ay), (bx, by)
            mid = (p0[0] + p3[0]) / 2
            curve = bezier(p0, (mid, ay), (mid, by), p3)
        else:  # same column or backwards (cycle): bow outwards
            p0, p3 = (ax + box_w, ay), (bx + box_w, by)
            out = max(p0[0], p3[0]) + 26
            curve = bezier(p0, (out, ay), (out, by), p3)
        if selected and (a == selected or b == selected):
            color = palette.low if a == selected else palette.high
            c.line(curve, color, 2.0)
        else:
            alpha = 0.08 if selected else 0.34
            c.line(curve, mix(palette.bg_card, colors.get(b, palette.accent), alpha + 0.1), 1.1)

    related = set()
    if selected:
        related = {selected} | {b for a, b in edges if a == selected} | {a for a, b in edges if b == selected}
    for node, (x, y, h) in boxes.items():
        color = colors.get(node, palette.accent)
        dim = bool(selected) and node not in related
        fill = mix(palette.bg_card, color, 0.07 if dim else 0.2)
        c.rect(x, y - h / 2, x + box_w, y + h / 2, fill, radius=min(5, h / 2),
               outline=palette.text_primary if node == selected else mix(palette.bg_card, color, 0.3 if dim else 0.75),
               outline_width=1.6 if node == selected else 1)
        c.rect(x, y - h / 2, x + 4, y + h / 2, mix(palette.bg_card, color, 0.35 if dim else 1.0), radius=2)
        if h >= 11:
            size = min(11.0, h * 0.62)
            c.text(x + 10, y, c.fit(short_name(node), size, box_w - 16),
                   palette.text_secondary if dim else palette.text_primary, size,
                   bold=node == selected)
    return c.to_base64()


def blast_radius(
    target: str,
    rings: dict[int, list[str]],
    edges: list[tuple[str, str]],
    palette: ThemePalette,
    width: int = 660,
    height: int = 460,
) -> str:
    """Concentric rings: the changed module in the middle, dependents by hop."""
    c = Canvas(width, height)
    cx, cy = width / 2, height / 2
    hops = sorted(rings)
    shown_hops = hops[:4]
    count = max(1, len(shown_hops))
    max_rx, max_ry = width / 2 - 70, height / 2 - 34
    ring_colors = [palette.critical, palette.high, palette.medium, palette.low]

    radii = {}
    for i, hop in enumerate(shown_hops):
        frac = (i + 1) / count if count > 1 else 0.72
        radii[hop] = (max_rx * frac, max_ry * frac)
    for i, hop in reversed(list(enumerate(shown_hops))):
        rx, ry = radii[hop]
        ring = [(cx + rx * math.cos(a / 90 * math.tau), cy + ry * math.sin(a / 90 * math.tau))
                for a in range(91)]
        c.polygon(ring, ring_colors[i % 4], 0.045)
        c.line(ring, mix(palette.bg_card, ring_colors[i % 4], 0.45), 1)

    positions = {target: (cx, cy)}
    node_color = {}
    for i, hop in enumerate(shown_hops):
        members = rings[hop][:36]
        rx, ry = radii[hop]
        offset = -math.pi / 2 + i * 0.55
        for j, node in enumerate(members):
            angle = offset + math.tau * j / len(members)
            positions[node] = (cx + rx * math.cos(angle), cy + ry * math.sin(angle))
            node_color[node] = ring_colors[i % 4]

    for a, b in edges:  # a imports b, so impact travels b -> a
        if a in positions and b in positions:
            start, end = positions[b], positions[a]
            dx, dy = end[0] - start[0], end[1] - start[1]
            dist = math.hypot(dx, dy) or 1.0
            tip = (end[0] - dx / dist * 11, end[1] - dy / dist * 11)
            color = node_color.get(a, palette.text_secondary)
            c.line([start, tip], mix(palette.bg_card, color, 0.5), 1.2)
            _arrow(c, tip, start, mix(palette.bg_card, color, 0.85), 1.0)

    items = []
    for node, (x, y) in positions.items():
        if node == target:
            continue
        c.circle(x, y, 8.5, node_color[node], outline=palette.bg_card, outline_width=1.6)
        items.append((1, x, y, 8.5, short_name(node), False))
    c.glow(cx, cy, 17, palette.accent, 0.32)
    c.circle(cx, cy, 17, palette.accent, outline=palette.text_primary, outline_width=2)
    items.append((100, cx, cy, 20, short_name(target), True))
    _place_labels(c, items, palette)
    hidden = sum(len(v) for v in rings.values()) - (len(positions) - 1)
    if hidden > 0:
        c.text(width - 10, height - 12, f"+{hidden} more modules in table",
               palette.text_secondary, 10, anchor="rm")
    return c.to_base64()


def sunburst(
    groups: list[tuple[str, list[tuple[str, float, str]]]],
    palette: ThemePalette,
    center_text: str,
    center_label: str,
    size: int = 300,
) -> str:
    """Inner ring: packages. Outer ring: modules.

    groups: [(package, [(module, weight, color)])]
    """
    c = Canvas(size, size)
    cx = cy = size / 2
    r3 = size / 2 - 4
    r2 = r3 * 0.76
    r1 = r3 * 0.52
    total = sum(w for _, members in groups for _, w, _ in members)
    if total <= 0:
        c.sector(cx, cy, r3, r1, 0, 360, palette.border)
    angle = 0.0
    for i, (_, members) in enumerate(groups):
        weight = sum(w for _, w, _ in members)
        if total <= 0 or weight <= 0:
            continue
        sweep = 360.0 * weight / total
        base = palette.series[i % len(palette.series)] if i < 8 else palette.text_secondary
        gap = min(1.4, sweep * 0.2)
        c.sector(cx, cy, r2 - 2, r1, angle + gap / 2, angle + sweep - gap / 2, base)
        sub = angle
        for _, w, color in members:
            part = 360.0 * w / total
            inner_gap = min(1.0, part * 0.2)
            c.sector(cx, cy, r3, r2, sub + inner_gap / 2, sub + part - inner_gap / 2, color)
            sub += part
        angle += sweep
    c.text(cx, cy - size * 0.03, center_text, palette.text_primary, size * 0.11,
           bold=True, anchor="mm")
    c.text(cx, cy + size * 0.075, center_label, palette.text_secondary, size * 0.037,
           anchor="mm")
    return c.to_base64()


def _split_treemap(items, x, y, w, h, out):
    """Recursive binary split; keeps rectangles reasonably square."""
    if not items:
        return
    if len(items) == 1:
        out.append((items[0], x, y, w, h))
        return
    total = sum(i[1] for i in items)
    running, cut = 0.0, 1
    for idx, item in enumerate(items[:-1], start=1):
        running += item[1]
        cut = idx
        if running >= total / 2:
            break
    first = sum(i[1] for i in items[:cut]) / total
    if w >= h:
        _split_treemap(items[:cut], x, y, w * first, h, out)
        _split_treemap(items[cut:], x + w * first, y, w * (1 - first), h, out)
    else:
        _split_treemap(items[:cut], x, y, w, h * first, out)
        _split_treemap(items[cut:], x, y + h * first, w, h * (1 - first), out)


def treemap(
    items: list[tuple[str, float, str, str]],
    palette: ThemePalette,
    width: int = 640,
    height: int = 300,
) -> str:
    """items: (label, size, color, sublabel). Area is proportional to size."""
    c = Canvas(width, height)
    clean = sorted((i for i in items if i[1] > 0), key=lambda i: -i[1])[:60]
    placed: list = []
    _split_treemap(clean, 0, 0, width, height, placed)
    for (label, _, color, sub), x, y, w, h in placed:
        c.rect(x + 1, y + 1, x + w - 1, y + h - 1, mix(palette.bg_card, color, 0.24),
               radius=5, outline=mix(palette.bg_card, color, 0.8))
        if w > 46 and h > 22:
            c.text(x + 9, y + 14, c.fit(label, 11, w - 16, True), palette.text_primary,
                   11, bold=True)
        if w > 52 and h > 40:
            c.text(x + 9, y + 30, c.fit(sub, 10, w - 16), palette.text_secondary, 10)
    return c.to_base64()


def heatmap(
    row_labels: list[str],
    col_labels: list[str],
    values: list[list[float]],
    col_colors: list[str],
    palette: ThemePalette,
    width: int = 640,
    label_width: int = 190,
    row_height: int = 28,
) -> str:
    """Matrix of cells. Each column has its own hue, shaded by magnitude."""
    height = 30 + row_height * max(1, len(row_labels)) + 4
    c = Canvas(width, height)
    cell_w = (width - label_width - 4) / max(1, len(col_labels))
    col_max = [
        max((row[j] for row in values), default=0) or 1 for j in range(len(col_labels))
    ]
    for j, label in enumerate(col_labels):
        c.text(label_width + cell_w * (j + 0.5), 14, c.fit(label, 10, cell_w - 4, True),
               palette.text_secondary, 10, bold=True, anchor="mm")
    for i, label in enumerate(row_labels):
        y = 30 + row_height * i
        text = label
        while c.text_width(text, 11) > label_width - 14 and len(text) > 4:
            text = "…" + text[2:]  # keep the file name end visible
        c.text(label_width - 8, y + row_height / 2, text, palette.text_primary, 11, anchor="rm")
        for j in range(len(col_labels)):
            value = values[i][j]
            x = label_width + cell_w * j
            if value > 0:
                strength = 0.28 + 0.72 * (value / col_max[j])
                fill = mix(palette.bg_card, col_colors[j], strength)
                dark_theme = palette.name == "dark"
                ink = ("#0A0E1A" if dark_theme else "#FFFFFF") if strength > 0.7 else palette.text_primary
            else:
                fill, ink = palette.grid, palette.text_secondary
            c.rect(x + 1.5, y + 1.5, x + cell_w - 1.5, y + row_height - 1.5, fill, radius=4)
            c.text(x + cell_w / 2, y + row_height / 2,
                   f"{value:.0f}" if value else "·", ink, 11, bold=value > 0, anchor="mm")
    return c.to_base64()


def calendar_heatmap(
    counts: dict[date, int],
    palette: ThemePalette,
    color: str,
    today: date,
    weeks: int = 26,
    width: int = 640,
) -> str:
    """GitHub-style activity calendar."""
    left, top = 30, 20
    cell = (width - left - 6) / weeks
    height = int(top + cell * 7 + 6)
    c = Canvas(width, height)
    monday = today - timedelta(days=today.weekday())
    start = monday - timedelta(weeks=weeks - 1)
    peak = max(counts.values(), default=0) or 1
    last_month = None
    last_label_x = -100.0
    for week in range(weeks):
        first = start + timedelta(weeks=week)
        x = left + cell * week
        if first.month != last_month:
            if x - last_label_x > 30:
                c.text(x, 9, first.strftime("%b"), palette.text_secondary, 10)
                last_label_x = x
            last_month = first.month
        for day in range(7):
            current = first + timedelta(days=day)
            if current > today:
                continue
            n = counts.get(current, 0)
            fill = palette.grid if n == 0 else mix(palette.bg_card, color, 0.35 + 0.65 * n / peak)
            y = top + cell * day
            c.rect(x + 1.2, y + 1.2, x + cell - 1.2, y + cell - 1.2, fill, radius=3)
    for day, label in ((0, "Mon"), (2, "Wed"), (4, "Fri")):
        c.text(2, top + cell * (day + 0.5), label, palette.text_secondary, 9.5)
    return c.to_base64()


def sankey(
    stages: list[list[tuple[str, str]]],
    links: list[tuple[int, str, str, float]],
    palette: ThemePalette,
    stage_titles: list[str],
    width: int = 1040,
    height: int = 360,
) -> str:
    """Flow diagram.

    stages: per column a list of (node_label, color) in display order.
    links: (source_stage, source_label, target_label, value).
    """
    c = Canvas(width, height)
    n = len(stages)
    node_w = 12
    label_room = 222
    xs = [8 + i * (width - 16 - node_w - label_room) / max(1, n - 1) for i in range(n)]
    top, bottom, gap = 30, height - 8, 9
    inflow: dict[tuple[int, str], float] = defaultdict(float)
    outflow: dict[tuple[int, str], float] = defaultdict(float)
    for stage, a, b, v in links:
        outflow[(stage, a)] += v
        inflow[(stage + 1, b)] += v

    def weight(i, label):
        return max(inflow[(i, label)], outflow[(i, label)])

    scale = min(
        (
            (bottom - top - gap * (len(col) - 1)) / (sum(weight(i, l) for l, _ in col) or 1)
            for i, col in enumerate(stages) if col
        ),
        default=1.0,
    )
    rects: dict[tuple[int, str], tuple[float, float, float, str]] = {}
    for i, col in enumerate(stages):
        heights = [max(3.0, weight(i, l) * scale) for l, _ in col]
        total_h = sum(heights) + gap * max(0, len(col) - 1)
        y = top + max(0.0, (bottom - top - total_h) / 2)
        for (label, color), h in zip(col, heights):
            rects[(i, label)] = (xs[i], y, h, color)
            y += h + gap
        title = stage_titles[i] if i < len(stage_titles) else ""
        c.text(xs[i], 12, title, palette.text_secondary, 10.5, bold=True)

    out_off: dict[tuple[int, str], float] = defaultdict(float)
    in_off: dict[tuple[int, str], float] = defaultdict(float)

    def order(link):
        stage, a, b, _ = link
        return (stage, rects[(stage, a)][1], rects[(stage + 1, b)][1])

    valid = [l for l in links if (l[0], l[1]) in rects and (l[0] + 1, l[2]) in rects]
    for stage, a, b, v in sorted(valid, key=order):
        ax, ay, ah, color = rects[(stage, a)]
        bx, by, bh, _ = rects[(stage + 1, b)]
        ha = ah * v / (outflow[(stage, a)] or 1)
        hb = bh * v / (inflow[(stage + 1, b)] or 1)
        y0 = ay + out_off[(stage, a)]
        y1 = by + in_off[(stage + 1, b)]
        out_off[(stage, a)] += ha
        in_off[(stage + 1, b)] += hb
        x0, x1 = ax + node_w, bx
        mid = (x0 + x1) / 2
        upper = bezier((x0, y0), (mid, y0), (mid, y1), (x1, y1))
        lower = bezier((x1, y1 + hb), (mid, y1 + hb), (mid, y0 + ha), (x0, y0 + ha))
        c.polygon(upper + lower, color, 0.3)

    for (i, label), (x, y, h, color) in rects.items():
        c.rect(x, y, x + node_w, y + h, color, radius=3)
        room = (xs[i + 1] - x - node_w - 20) if i + 1 < n else label_room - 8
        text = c.fit(f"{label}  {weight(i, label):.0f}", 11, room)
        tw = c.text_width(text, 11)
        ty = y + h / 2
        c.rect(x + node_w + 4, ty - 8, x + node_w + 12 + tw, ty + 8, palette.bg_card,
               radius=3, alpha=0.8)
        c.text(x + node_w + 8, ty, text, palette.text_primary, 11)
    return c.to_base64()


def pipeline(
    steps: list[tuple[str, str, str, str]],
    palette: ThemePalette,
    width: int = 1040,
    height: int = 132,
) -> str:
    """steps: (title, value, caption, color) drawn as connected stages."""
    c = Canvas(width, height)
    n = len(steps)
    gap = 46
    box_w = (width - gap * (n - 1) - 4) / max(1, n)
    for i, (title, value, caption, color) in enumerate(steps):
        x = 2 + i * (box_w + gap)
        c.rect(x, 6, x + box_w, height - 6, mix(palette.bg_card, color, 0.1), radius=10,
               outline=mix(palette.bg_card, color, 0.75), outline_width=1.4)
        c.circle(x + 24, 30, 11, color)
        c.text(x + 24, 30, str(i + 1), "#FFFFFF" if palette.name == "light" else "#0A0E1A",
               11, bold=True, anchor="mm")
        c.text(x + 44, 30, c.fit(title, 12, box_w - 52, True), palette.text_primary, 12, bold=True)
        c.text(x + 15, 70, c.fit(value, 26, box_w - 26, True), palette.text_primary, 26, bold=True)
        c.text(x + 15, 104, c.fit(caption, 10.5, box_w - 24), palette.text_secondary, 10.5)
        if i < n - 1:
            ax, ay = x + box_w + 8, height / 2
            bx = x + box_w + gap - 8
            c.line([(ax, ay), (bx - 5, ay)], color, 2.4)
            _arrow(c, (bx, ay), (ax, ay), color, 1.0, 10)
    return c.to_base64()
