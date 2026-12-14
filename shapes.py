"""Shape vektor parametrik + gradasi, render Pillow supersampling 2x."""
from __future__ import annotations

import math
import numpy as np
from PIL import Image, ImageDraw

SS = 2  # supersampling anti-alias


def _gradient_array(w, h, colors, angle=90, kind="linear"):
    """colors: list (pos0-1, (r,g,b)). Kembalikan array HxWx3 uint8."""
    stops = sorted(colors)
    pos = np.array([s[0] for s in stops], np.float32)
    cols = np.array([s[1] for s in stops], np.float32)
    if kind == "radial":
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        t = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2) / math.sqrt(2)
    else:
        rad = math.radians(angle)
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        proj = xx * math.cos(rad) + yy * math.sin(rad)
        t = (proj - proj.min()) / max(1.0, proj.max() - proj.min())
    t = np.clip(t, 0, 1)
    out = np.empty((h, w, 3), np.float32)
    for ch in range(3):
        out[:, :, ch] = np.interp(t, pos, cols[:, ch])
    return out.astype(np.uint8)


def render_gradient(params, width, height) -> Image.Image:
    arr = _gradient_array(width, height, params["colors"],
                          params.get("angle", 90), params.get("kind", "linear"))
    alpha = np.full((height, width, 1), 255, np.uint8)
    return Image.fromarray(np.dstack([arr, alpha]), "RGBA")


def _points(params, w, h):
    shape = params["shape"]
    if shape == "polygon":
        n = params.get("sides", 5)
        return [(w / 2 + w / 2 * math.cos(-math.pi / 2 + 2 * math.pi * i / n),
                 h / 2 + h / 2 * math.sin(-math.pi / 2 + 2 * math.pi * i / n)) for i in range(n)]
    if shape == "star":
        n = params.get("points", 5)
        inner = params.get("inner_ratio", 0.45)
        pts = []
        for i in range(2 * n):
            r = 0.5 if i % 2 == 0 else 0.5 * inner
            a = -math.pi / 2 + math.pi * i / n
            pts.append((w / 2 + w * r * math.cos(a), h / 2 + h * r * math.sin(a)))
        return pts
    if shape == "arrow":
        # panah kanan: badan + kepala
        return [(0, h * 0.3), (w * 0.6, h * 0.3), (w * 0.6, 0), (w, h / 2),
                (w * 0.6, h), (w * 0.6, h * 0.7), (0, h * 0.7)]
    if shape == "ribbon":
        # pita melengkung: dua kurva sinus
        amp = params.get("wave", h * 0.18)
        top = [(w * i / 40, amp * (1 + math.sin(2 * math.pi * i / 40))) for i in range(41)]
        bottom = [(x, y + h - 2 * amp) for x, y in reversed(top)]
        return top + bottom
    raise ValueError(shape)


def render_shape(params) -> Image.Image:
    """params: shape, width, height, fill (rgb) atau gradient colors,
    stroke (rgb), stroke_width, radius (rounded rect)."""
    w, h = int(params["width"]), int(params["height"])
    mask = Image.new("L", (w * SS, h * SS), 0)
    d = ImageDraw.Draw(mask)
    shape = params["shape"]
    box = [0, 0, w * SS - 1, h * SS - 1]
    if shape == "rect":
        d.rectangle(box, fill=255)
    elif shape == "rounded_rect":
        d.rounded_rectangle(box, radius=params.get("radius", 40) * SS, fill=255)
    elif shape == "ellipse":
        d.ellipse(box, fill=255)
    else:
        d.polygon([(x * SS, y * SS) for x, y in _points(params, w, h)], fill=255)
    mask = mask.resize((w, h), Image.LANCZOS)

    if params.get("gradient"):
        fill = _gradient_array(w, h, params["gradient"],
                               params.get("angle", 90), params.get("gradient_kind", "linear"))
    else:
        fill = np.tile(np.array(params.get("fill", (255, 0, 0)), np.uint8), (h, w, 1))
    out = np.dstack([fill, np.asarray(mask)[:, :, None]]).astype(np.uint8)
    img = Image.fromarray(out, "RGBA")

    sw = int(params.get("stroke_width", 0))
    if sw > 0:
        # stroke: tepi mask dikurangi erosi sederhana via resize trik
        from PIL import ImageFilter
        eroded = mask.filter(ImageFilter.MinFilter(max(3, sw * 2 + 1)))
        edge = np.clip(np.asarray(mask).astype(int) - np.asarray(eroded).astype(int), 0, 255).astype(np.uint8)
        stroke_img = Image.new("RGBA", (w, h), tuple(params.get("stroke", (0, 0, 0))) + (255,))
        img.paste(stroke_img, (0, 0), Image.fromarray(edge))
    return img
