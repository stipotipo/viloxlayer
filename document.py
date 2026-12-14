"""Model dokumen X-banner berlayer, CMYK.

Layer dirender ke RGBA float untuk compositing blend mode, lalu composite
dikonversi ke CMYK. Warna layer disimpan sebagai RGB (0-255) + alpha;
export CMYK dilakukan di export.py. Ini pendekatan fase 1: edit dalam RGB,
konversi akhir ke CMYK (preview menunjukkan hasil CMYK apa adanya).
"""
from __future__ import annotations

import itertools
import numpy as np
from dataclasses import dataclass, field
from PIL import Image

_ids = itertools.count(1)

BLEND_MODES = ("normal", "multiply", "screen", "overlay", "soft_light")


@dataclass
class Layer:
    name: str
    kind: str  # pixel | text | shape | gradient | group
    x: int = 0
    y: int = 0
    opacity: float = 1.0
    blend: str = "normal"
    visible: bool = True
    params: dict = field(default_factory=dict)
    children: list = field(default_factory=list)  # untuk group
    id: int = field(default_factory=lambda: next(_ids))
    _cache: object = field(default=None, repr=False)

    def invalidate(self):
        self._cache = None

    def render_rgba(self, doc) -> Image.Image | None:
        """Render layer ini saja (RGBA, ukuran layer) atau None untuk group."""
        if self.kind == "group":
            return None
        if self._cache is None:
            if self.kind == "pixel":
                self._cache = self.params["image"].convert("RGBA")
            elif self.kind == "gradient":
                from shapes import render_gradient
                self._cache = render_gradient(self.params, doc.width, doc.height)
                self.x = self.y = 0
            elif self.kind == "shape":
                from shapes import render_shape
                self._cache = render_shape(self.params)
            elif self.kind == "text":
                from text import render_text
                self._cache = render_text(self.params)
            else:
                raise ValueError(f"kind tidak dikenal: {self.kind}")
            mask = self.params.get("mask")
            if mask is not None:
                img = self._cache.copy()
                a = np.asarray(img)[:, :, 3].astype(np.float32)
                m = np.asarray(mask.resize(img.size)).astype(np.float32) / 255.0
                arr = np.asarray(img).copy()
                arr[:, :, 3] = (a * m).astype(np.uint8)
                self._cache = Image.fromarray(arr, "RGBA")
        return self._cache


@dataclass
class Document:
    width: int = 1616
    height: int = 4450
    dpi: int = 72
    mode: str = "CMYK"
    layers: list = field(default_factory=list)  # bawah -> atas

    @classmethod
    def xbanner(cls):
        return cls(1616, 4450, 72, "CMYK")

    def add(self, layer: Layer) -> Layer:
        self.layers.append(layer)
        return layer

    def find(self, name_or_id):
        def walk(layers):
            for l in layers:
                if l.name == name_or_id or l.id == name_or_id:
                    return l
                r = walk(l.children)
                if r:
                    return r
            return None
        return walk(self.layers)

    def flat_layers(self):
        """Layer non-group yang visible, urutan bawah->atas, grup diurai."""
        out = []
        def walk(layers):
            for l in layers:
                if not l.visible:
                    continue
                if l.kind == "group":
                    walk(l.children)
                else:
                    out.append(l)
        walk(self.layers)
        return out

    def all_layers(self):
        """Semua layer non-group termasuk invisible (untuk export)."""
        out = []
        def walk(layers):
            for l in layers:
                if l.kind == "group":
                    walk(l.children)
                else:
                    out.append(l)
        walk(self.layers)
        return out

    def render_composite_rgb(self) -> Image.Image:
        base = np.ones((self.height, self.width, 3), np.float32)  # putih
        for layer in self.flat_layers():
            img = layer.render_rgba(self)
            if img is None:
                continue
            arr = np.asarray(img).astype(np.float32) / 255.0
            h, w = arr.shape[:2]
            x0, y0 = layer.x, layer.y
            x1, y1 = min(self.width, x0 + w), min(self.height, y0 + h)
            if x1 <= max(0, x0) or y1 <= max(0, y0):
                continue
            sx0, sy0 = max(0, -x0), max(0, -y0)
            sub = arr[sy0:sy0 + (y1 - max(0, y0)), sx0:sx0 + (x1 - max(0, x0))]
            region = base[max(0, y0):y1, max(0, x0):x1]
            src = sub[:, :, :3]
            alpha = (sub[:, :, 3:4] * layer.opacity)
            blended = _blend(region, src, layer.blend)
            base[max(0, y0):y1, max(0, x0):x1] = region * (1 - alpha) + blended * alpha
        return Image.fromarray((np.clip(base, 0, 1) * 255).astype(np.uint8), "RGB")

    def render_composite_cmyk(self) -> Image.Image:
        return self.render_composite_rgb().convert("CMYK")


def _blend(base, src, mode):
    if mode == "normal":
        return src
    if mode == "multiply":
        return base * src
    if mode == "screen":
        return 1 - (1 - base) * (1 - src)
    if mode == "overlay":
        return np.where(base < 0.5, 2 * base * src, 1 - 2 * (1 - base) * (1 - src))
    if mode == "soft_light":
        return (1 - 2 * src) * base ** 2 + 2 * src * base
    raise ValueError(f"blend mode tidak dikenal: {mode}")


def import_image_cover(path, doc: Document, name=None) -> Layer:
    """Import foto utuh jadi layer pixel menutupi canvas TANPA stretch:
    skala proporsional lalu crop tengah (cover)."""
    img = Image.open(path).convert("RGBA")
    scale = max(doc.width / img.width, doc.height / img.height)
    nw, nh = round(img.width * scale), round(img.height * scale)
    img = img.resize((nw, nh), Image.LANCZOS)
    left, top = (nw - doc.width) // 2, (nh - doc.height) // 2
    img = img.crop((left, top, left + doc.width, top + doc.height))
    return Layer(name or "Foto", "pixel", 0, 0, params={"image": img})
