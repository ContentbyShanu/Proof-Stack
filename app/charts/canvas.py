"""Small anti-aliased drawing surface on top of Pillow.

All coordinates are given in logical pixels. The image is drawn at 3x and
downscaled to 1.5x, which keeps edges smooth. The PNG is saved with a
256-colour palette so it travels quickly to the browser.
"""

from __future__ import annotations

import base64
from functools import lru_cache
from io import BytesIO
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

DRAW_SCALE = 3
OUTPUT_SCALE = DRAW_SCALE / 2  # 1.5x: halve the drawing
FONT_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"


@lru_cache(maxsize=128)
def _font(size: int, bold: bool) -> ImageFont.ImageFont:
    name = "Inter-SemiBold.otf" if bold else "Inter-Regular.otf"
    candidates = [
        str(FONT_DIR / name),
        "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf",
        "arialbd.ttf" if bold else "arial.ttf",
    ]
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # very old Pillow
        return ImageFont.load_default()


def rgba(color: str, alpha: float = 1.0) -> tuple[int, int, int, int]:
    """Convert '#RRGGBB' plus opacity (0..1) to an RGBA tuple."""
    value = color.lstrip("#")
    return (
        int(value[0:2], 16),
        int(value[2:4], 16),
        int(value[4:6], 16),
        int(max(0.0, min(1.0, alpha)) * 255),
    )


def mix(color_a: str, color_b: str, t: float) -> str:
    """Blend two hex colors; t=0 returns color_a, t=1 returns color_b."""
    a, b = rgba(color_a), rgba(color_b)
    t = max(0.0, min(1.0, t))
    return "#" + "".join(f"{round(a[i] + (b[i] - a[i]) * t):02X}" for i in range(3))


def bezier(p0, p1, p2, p3, steps: int = 40) -> list[tuple[float, float]]:
    """Sample a cubic Bezier curve."""
    points = []
    for i in range(steps + 1):
        t = i / steps
        u = 1 - t
        points.append(
            tuple(
                u**3 * p0[k]
                + 3 * u * u * t * p1[k]
                + 3 * u * t * t * p2[k]
                + t**3 * p3[k]
                for k in (0, 1)
            )
        )
    return points


class Canvas:
    """A transparent RGBA drawing surface."""

    def __init__(self, width: int, height: int, background: str | None = None):
        self.width = max(1, int(width))
        self.height = max(1, int(height))
        size = (self.width * DRAW_SCALE, self.height * DRAW_SCALE)
        fill = rgba(background) if background else (0, 0, 0, 0)
        self.image = Image.new("RGBA", size, fill)
        self.draw = ImageDraw.Draw(self.image, "RGBA")

    # ------------------------------------------------------------------
    def _xy(self, points):
        return [(x * DRAW_SCALE, y * DRAW_SCALE) for x, y in points]

    def _box(self, x0, y0, x1, y1):
        return [
            min(x0, x1) * DRAW_SCALE,
            min(y0, y1) * DRAW_SCALE,
            max(x0, x1) * DRAW_SCALE,
            max(y0, y1) * DRAW_SCALE,
        ]

    def _layered(self, box, paint) -> None:
        """Alpha-blend a translucent shape (plain drawing would replace pixels)."""
        left, top = max(0, int(box[0])), max(0, int(box[1]))
        right = min(self.image.width, int(box[2]) + 2)
        bottom = min(self.image.height, int(box[3]) + 2)
        if right <= left or bottom <= top:
            return
        layer = Image.new("RGBA", (right - left, bottom - top), (0, 0, 0, 0))
        paint(ImageDraw.Draw(layer),
              [box[0] - left, box[1] - top, box[2] - left, box[3] - top])
        self.image.alpha_composite(layer, (left, top))
        self.draw = ImageDraw.Draw(self.image, "RGBA")

    def line(self, points, color: str, width: float = 1.0, alpha: float = 1.0):
        if len(points) < 2:
            return
        self.draw.line(
            self._xy(points),
            fill=rgba(color, alpha),
            width=max(1, round(width * DRAW_SCALE)),
            joint="curve",
        )

    def polygon(self, points, color: str, alpha: float = 1.0):
        """Filled polygon blended on top of existing pixels."""
        if len(points) < 3:
            return
        scaled = self._xy(points)
        if alpha >= 0.999:
            self.draw.polygon(scaled, fill=rgba(color))
            return
        # Composite only the polygon's bounding box to keep this fast.
        xs = [pt[0] for pt in scaled]
        ys = [pt[1] for pt in scaled]
        left, top = max(0, int(min(xs))), max(0, int(min(ys)))
        right = min(self.image.width, int(max(xs)) + 2)
        bottom = min(self.image.height, int(max(ys)) + 2)
        if right <= left or bottom <= top:
            return
        layer = Image.new("RGBA", (right - left, bottom - top), (0, 0, 0, 0))
        ImageDraw.Draw(layer).polygon(
            [(x - left, y - top) for x, y in scaled], fill=rgba(color, alpha)
        )
        self.image.alpha_composite(layer, (left, top))
        self.draw = ImageDraw.Draw(self.image, "RGBA")

    def rect(
        self,
        x0,
        y0,
        x1,
        y1,
        color: str | None = None,
        radius: float = 0,
        alpha: float = 1.0,
        outline: str | None = None,
        outline_width: float = 1.0,
    ):
        box = self._box(x0, y0, x1, y1)
        w, h = box[2] - box[0], box[3] - box[1]
        if w < 1 or h < 1:
            return
        r = min(radius * DRAW_SCALE, w / 2, h / 2)
        if color and alpha < 0.999:
            self._layered(box, lambda d, b: d.rounded_rectangle(
                b, radius=r, fill=rgba(color, alpha)))
            color = None
            if not outline:
                return
        self.draw.rounded_rectangle(
            box,
            radius=r,
            fill=rgba(color, alpha) if color else None,
            outline=rgba(outline) if outline else None,
            width=max(1, round(outline_width * DRAW_SCALE)),
        )

    def circle(
        self,
        cx,
        cy,
        r,
        color: str | None = None,
        alpha: float = 1.0,
        outline: str | None = None,
        outline_width: float = 1.0,
    ):
        if color and alpha < 0.999:
            self._layered(self._box(cx - r, cy - r, cx + r, cy + r),
                          lambda d, b: d.ellipse(b, fill=rgba(color, alpha)))
            color = None
            if not outline:
                return
        self.draw.ellipse(
            self._box(cx - r, cy - r, cx + r, cy + r),
            fill=rgba(color, alpha) if color else None,
            outline=rgba(outline) if outline else None,
            width=max(1, round(outline_width * DRAW_SCALE)),
        )

    def glow(self, cx, cy, r, color: str, strength: float = 0.22):
        """Soft halo made of a few translucent rings."""
        for step, factor in enumerate((2.1, 1.65, 1.3)):
            radius = r * factor
            self.polygon(
                [
                    (cx + radius * math.cos(a / 32 * math.tau),
                     cy + radius * math.sin(a / 32 * math.tau))
                    for a in range(32)
                ],
                color,
                strength * (0.35 + 0.25 * step),
            )

    def sector(
        self,
        cx,
        cy,
        r_outer,
        r_inner,
        start_deg,
        end_deg,
        color: str,
        alpha: float = 1.0,
    ):
        """Ring segment. 0 degrees is 12 o'clock, angles grow clockwise."""
        if end_deg - start_deg <= 0.05:
            return
        steps = max(2, int((end_deg - start_deg) / 2) + 1)
        angles = [
            math.radians(start_deg + (end_deg - start_deg) * i / steps - 90)
            for i in range(steps + 1)
        ]
        outer = [(cx + r_outer * math.cos(a), cy + r_outer * math.sin(a)) for a in angles]
        inner = [
            (cx + r_inner * math.cos(a), cy + r_inner * math.sin(a))
            for a in reversed(angles)
        ]
        self.polygon(outer + inner, color, alpha)

    def text_width(self, text: str, size: float, bold: bool = False) -> float:
        font = _font(round(size * DRAW_SCALE), bold)
        return self.draw.textlength(str(text), font=font) / DRAW_SCALE

    def fit(self, text: str, size: float, max_width: float, bold: bool = False) -> str:
        """Truncate text with an ellipsis so it fits max_width."""
        text = str(text)
        if self.text_width(text, size, bold) <= max_width:
            return text
        while len(text) > 1 and self.text_width(text + "…", size, bold) > max_width:
            text = text[:-1]
        return text + "…"

    def text(
        self,
        x,
        y,
        text: str,
        color: str,
        size: float = 11,
        bold: bool = False,
        anchor: str = "lm",
        alpha: float = 1.0,
    ):
        """Draw text. anchor: l/m/r horizontal + t/m/b vertical."""
        font = _font(round(size * DRAW_SCALE), bold)
        value = str(text)
        width = self.draw.textlength(value, font=font)
        px, py = x * DRAW_SCALE, y * DRAW_SCALE
        if anchor[0] == "m":
            px -= width / 2
        elif anchor[0] == "r":
            px -= width
        # Use fixed cap-height metrics so baselines line up between strings.
        top, bottom = font.getbbox("Hg")[1], font.getbbox("Hg")[3]
        if anchor[1] == "m":
            py -= (top + bottom) / 2
        elif anchor[1] == "t":
            py -= top
        else:
            py -= bottom
        self.draw.text((px, py), value, font=font, fill=rgba(color, alpha))

    def to_base64(self) -> str:
        small = self.image.reduce(2)
        indexed = small.quantize(256, method=Image.Quantize.FASTOCTREE)
        buffer = BytesIO()
        indexed.save(buffer, format="PNG")
        return base64.b64encode(buffer.getvalue()).decode("ascii")
