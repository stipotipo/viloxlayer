"""Pembuat vektor (bitmap-to-vector tracer) untuk proyek X-banner.

Meniru CARA dan FITUR VectorFree (zavants/VectorFree, Apache-2.0/MIT):
segmentation ke palet warna flat -> region per warna -> contour ->
penyederhanaan kurva -> path vektor per warna (layer terpisah),
remove background, export SVG/EPS, layout stacked/cutout.
Kode ditulis sendiri di Python (Pillow + NumPy + scikit-image
marching squares + SciPy), bukan salinan kode Rust VectorFree.

Yang BELUM setara VectorFree (jujur):
- sub-pixel accuracy: contour di sini mengikuti batas pixel hasil
  kuantisasi (marching squares di level 0.5 memberi posisi antar-pixel
  sederhana, tapi tidak memakai nilai anti-alias asli untuk menebak
  tepi sebenarnya seperti VectorFree).
- clean lines: garis lurus panjang belum dipaksa jadi garis lurus
  sejati; Douglas-Peucker hanya membuang titik yang nyaris segaris.
- editor segmentation manual (pencil/fill/zap) dan wizard: belum ada.
"""
from __future__ import annotations

import math
import os
from dataclasses import dataclass, field

import numpy as np
from PIL import Image
from scipy import ndimage
from skimage import measure


# ---------------------------------------------------------------- hasil
@dataclass
class ColorShape:
    index: int                 # indeks palet
    color: tuple               # (r, g, b)
    area: int                  # jumlah pixel
    contours: list = field(default_factory=list)  # contour persis (cutout)
    contours_filled: list = field(default_factory=list)  # lubang ditutup (stacked)
    mask: object = None        # np.bool_ HxW region warna ini

    @property
    def hex(self):
        return "#%02x%02x%02x" % self.color


@dataclass
class TraceResult:
    width: int
    height: int
    palette: list              # [(r,g,b), ...] urut area terbesar -> terkecil
    shapes: list               # [ColorShape] urut area terbesar -> terkecil
    labels: object = None      # np.int32 HxW indeks palet per pixel (-1 = transparan/bg dibuang)
    removed_bg: bool = False

    @property
    def path_count(self):
        return sum(len(s.contours) for s in self.shapes)

    @property
    def node_count(self):
        return sum(len(c) for s in self.shapes for c in s.contours)


# ---------------------------------------------------------- segmentation
def quantize_palette(img: Image.Image, colors: int, denoise=True):
    """Kuantisasi median-cut ke N warna dominan (2..40).

    Mengembalikan (labels HxW int32, palette [(r,g,b),...]).
    Pixel transparan (alpha<128) diberi label -1. Denoise: median
    filter ringan sebelum kuantisasi membuang tekstur kertas/noise
    (meniru noise filter VectorFree) tanpa menggeser tepi besar.
    """
    from PIL import ImageFilter
    colors = max(2, min(40, int(colors)))
    rgba = img.convert("RGBA")
    arr = np.asarray(rgba)
    alpha = arr[:, :, 3]
    rgb = Image.fromarray(arr[:, :, :3], "RGB")
    if denoise:
        rgb = rgb.filter(ImageFilter.MedianFilter(3))
    # median-cut tanpa dithering: region flat bersih seperti separasi sablon
    q = rgb.quantize(colors=colors, method=Image.MEDIANCUT, dither=Image.NONE)
    labels = np.asarray(q).astype(np.int32)
    pal = q.getpalette()[: colors * 3]
    palette = [tuple(pal[i * 3:(i + 1) * 3]) for i in range(colors)]
    # buang warna palet yang tidak terpakai, rapatkan indeks
    used = [i for i in range(colors) if (labels == i).any()]
    lut = np.full(colors, -1, np.int32)
    for new, old in enumerate(used):
        lut[old] = new
    labels = lut[labels]
    palette = [palette[i] for i in used]
    labels[alpha < 128] = -1
    labels, palette = merge_similar_colors(labels, palette)
    return labels, palette


def merge_similar_colors(labels, palette, threshold=30.0):
    """Gabung warna palet yang nyaris sama (jarak RGB < threshold).

    Median-cut sering membelah satu warna flat (mis. navy, putih kertas)
    jadi beberapa warna kembar; penggabungan ini yang membuat palet
    bersih seperti palet sablon. Warna hasil = rata-rata berbobot area.
    """
    palette = [np.array(c, float) for c in palette]
    areas = np.array([int((labels == i).sum()) for i in range(len(palette))],
                     float)
    parent = list(range(len(palette)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]; a = parent[a]
        return a

    for i in range(len(palette)):
        for j in range(i + 1, len(palette)):
            if np.linalg.norm(palette[i] - palette[j]) < threshold:
                parent[find(j)] = find(i)
    groups = {}
    for i in range(len(palette)):
        groups.setdefault(find(i), []).append(i)
    lut = np.full(len(palette), -1, np.int32)
    new_palette = []
    for new_idx, members in enumerate(groups.values()):
        total = sum(areas[m] for m in members) or 1
        color = sum(palette[m] * areas[m] for m in members) / total
        new_palette.append(tuple(int(round(c)) for c in color))
        for m in members:
            lut[m] = new_idx
    out = labels.copy()
    valid = labels >= 0
    out[valid] = lut[labels[valid]]
    return out, new_palette


def despeckle(labels: np.ndarray, min_area: int):
    """Buang region kecil (< min_area pixel): gabung ke warna tetangga
    yang paling banyak berbatasan. Meniru noise filter VectorFree."""
    if min_area <= 1:
        return labels
    # komponen terhubung per warna sekaligus: label pada (warna, komponen)
    # lewat pelabelan tiap warna, lalu region kecil diisi warna region
    # besar terdekat (distance transform) — cepat dan bersih.
    small = np.zeros(labels.shape, bool)
    structure = np.ones((3, 3), int)
    for idx in [i for i in np.unique(labels) if i >= 0]:
        comp, n = ndimage.label(labels == idx, structure=structure)
        if n == 0:
            continue
        sizes = np.bincount(comp.ravel(), minlength=n + 1)
        small |= (sizes[comp] < min_area) & (comp > 0)
    if not small.any() or small.all():
        return labels
    _, inds = ndimage.distance_transform_edt(small, return_indices=True)
    out = labels.copy()
    out[small] = labels[tuple(inds[:, small])]
    return out


def remove_border_background(labels: np.ndarray):
    """Warna dominan di border -> region yang TERHUBUNG ke border jadi
    transparan (-1). Warna sama di tengah gambar tidak ikut terhapus.
    Meniru 'remove background' VectorFree (klik shape -> buang)."""
    # warna background ditentukan dari 4 sudut (bukan seluruh border:
    # objek besar yang menyentuh satu sisi, mis. tanah navy di bawah,
    # tidak boleh ikut terhapus)
    h, w = labels.shape
    k = max(2, min(h, w) // 100)
    corners = np.concatenate([labels[:k, :k].ravel(), labels[:k, -k:].ravel(),
                              labels[-k:, :k].ravel(), labels[-k:, -k:].ravel()])
    corners = corners[corners >= 0]
    if len(corners) == 0:
        return labels, False
    vals, counts = np.unique(corners, return_counts=True)
    bg = vals[np.argmax(counts)]
    comp, _ = ndimage.label(labels == bg, structure=np.ones((3, 3), int))
    edge_ids = set(np.unique(np.concatenate(
        [comp[0, :], comp[-1, :], comp[:, 0], comp[:, -1]]))) - {0}
    out = labels.copy()
    for cid in edge_ids:
        out[comp == cid] = -1
    return out, True


# ------------------------------------------------------------- contour
def _perp_dist(p, a, b):
    ax, ay = a; bx, by = b; px, py = p
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return math.hypot(px - ax, py - ay)
    return abs(dy * px - dx * py + bx * ay - by * ax) / math.hypot(dx, dy)


def _corner_indices(pts, angle_deg=55.0):
    """Indeks titik sudut tajam (belokan > angle_deg) yang wajib dipertahankan."""
    n = len(pts)
    keep = set()
    for i in range(n):
        x0, y0 = pts[i - 1]; x1, y1 = pts[i]; x2, y2 = pts[(i + 1) % n]
        v1 = (x1 - x0, y1 - y0); v2 = (x2 - x1, y2 - y1)
        n1 = math.hypot(*v1); n2 = math.hypot(*v2)
        if n1 < 2 or n2 < 2:
            continue
        cosang = max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / (n1 * n2)))
        if math.degrees(math.acos(cosang)) > angle_deg:
            keep.add(i)
    return keep


def simplify_contour(pts, tolerance=1.5):
    """Douglas-Peucker untuk contour tertutup, sudut tajam dipertahankan.

    Contour dipecah di titik sudut tajam, tiap ruas disederhanakan
    terpisah supaya sudut tidak pernah terpotong.
    """
    pts = [tuple(map(float, p)) for p in pts]
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts = pts[:-1]
    if len(pts) < 4:
        return pts
    corners = sorted(_corner_indices(pts))
    if not corners:
        corners = [0]
    out = []
    for ci, start in enumerate(corners):
        end = corners[(ci + 1) % len(corners)]
        if end > start:
            seg = pts[start:end + 1]
        else:
            seg = pts[start:] + pts[:end + 1]
        out.extend(_douglas_peucker(seg, tolerance)[:-1])
    return out


def _douglas_peucker(seg, tolerance):
    if len(seg) < 3:
        return list(seg)
    keep = [False] * len(seg)
    keep[0] = keep[-1] = True
    stack = [(0, len(seg) - 1)]
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        dmax, imax = -1.0, -1
        for i in range(a + 1, b):
            d = _perp_dist(seg[i], seg[a], seg[b])
            if d > dmax:
                dmax, imax = d, i
        if dmax > tolerance:
            keep[imax] = True
            stack.append((a, imax)); stack.append((imax, b))
    return [p for p, k in zip(seg, keep) if k]


def trace_mask_contours(mask: np.ndarray, tolerance=1.5, min_contour_area=24):
    """Marching squares (skimage find_contours) -> contour tersederhanakan.

    Contour luar dan lubang (hole) sama-sama dikembalikan; path diisi
    dengan fill-rule evenodd sehingga lubang tetap bolong.
    """
    padded = np.pad(mask.astype(float), 1)
    raw = measure.find_contours(padded, 0.5)
    contours = []
    for c in raw:
        # c: (row, col) di koordinat padded -> (x, y) asli, geser -1 lalu
        # +0.5 agar tepi jatuh di batas pixel
        pts = [(float(col - 0.5), float(row - 0.5)) for row, col in c]
        if len(pts) < 4:
            continue
        # luas shoelace untuk membuang contour serpihan
        area = abs(sum(pts[i][0] * pts[(i + 1) % len(pts)][1]
                       - pts[(i + 1) % len(pts)][0] * pts[i][1]
                       for i in range(len(pts)))) / 2
        if area < min_contour_area:
            continue
        contours.append(simplify_contour(pts, tolerance))
    return contours


# ---------------------------------------------------------------- trace
def trace_image(img: Image.Image, colors=12, remove_bg=False,
                tolerance=2.0, min_area=150, min_contour_area=60) -> TraceResult:
    """Trace gambar bitmap jadi shape vektor per warna.

    colors: jumlah warna palet 2..40 (otomatis dari warna dominan).
    remove_bg: buang region warna border yang terhubung ke tepi.
    tolerance: toleransi Douglas-Peucker dalam pixel (kecil = detail).
    min_area: region lebih kecil dari ini digabung ke tetangga.
    """
    labels, palette = quantize_palette(img, colors)
    labels = despeckle(labels, min_area)
    removed = False
    if remove_bg:
        labels, removed = remove_border_background(labels)
    h, w = labels.shape
    order = sorted([i for i in range(len(palette)) if (labels == i).any()],
                   key=lambda i: int((labels == i).sum()), reverse=True)
    shapes = []
    for idx in order:
        mask = labels == idx
        filled = ndimage.binary_fill_holes(mask)
        shapes.append(ColorShape(
            index=idx, color=palette[idx], area=int(mask.sum()),
            contours=trace_mask_contours(mask, tolerance, min_contour_area),
            contours_filled=trace_mask_contours(filled, tolerance,
                                                min_contour_area),
            mask=mask))
    return TraceResult(w, h, [palette[i] for i in order], shapes,
                       labels=labels, removed_bg=removed)


# --------------------------------------------------------------- export
def _path_d(contours, smooth=True, corner_deg=55.0):
    """Contour -> atribut d SVG. Ruas halus jadi kurva Bezier
    (Catmull-Rom), sudut tajam tetap garis lurus bertemu runcing."""
    parts = []
    for pts in contours:
        n = len(pts)
        if n < 3:
            continue
        corners = _corner_indices(pts, corner_deg)
        parts.append(f"M{pts[0][0]:.1f},{pts[0][1]:.1f}")
        for i in range(n):
            p0 = pts[i - 1]; p1 = pts[i]; p2 = pts[(i + 1) % n]; p3 = pts[(i + 2) % n]
            if not smooth or i in corners or (i + 1) % n in corners:
                parts.append(f"L{p2[0]:.1f},{p2[1]:.1f}")
            else:
                c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
                c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
                parts.append(f"C{c1[0]:.1f},{c1[1]:.1f} {c2[0]:.1f},{c2[1]:.1f} "
                              f"{p2[0]:.1f},{p2[1]:.1f}")
        parts.append("Z")
    return "".join(parts)


def to_svg(result: TraceResult, layout="stacked", smooth=True) -> str:
    """SVG dengan satu grup per warna (layer terpisah).

    layout 'stacked': warna terbesar di bawah, terkecil di atas.
    layout 'cutout' : grup per warna dengan id cutout-*, geometri sama
    (segmentation memang partisi tanpa tumpang tindih), siap dipotong
    per warna seperti separasi sablon.
    """
    lines = [f'<svg xmlns="http://www.w3.org/2000/svg" '
             f'width="{result.width}" height="{result.height}" '
             f'viewBox="0 0 {result.width} {result.height}">']
    for i, s in enumerate(result.shapes):
        gid = f"{layout}-{i}-{s.hex[1:]}"
        contours = s.contours_filled if layout == "stacked" else s.contours
        lines.append(f'<g id="{gid}" fill="{s.hex}">'
                     f'<path fill-rule="evenodd" d="{_path_d(contours, smooth)}"/></g>')
    lines.append("</svg>")
    return "\n".join(lines)


def to_eps(result: TraceResult, smooth=False) -> str:
    """EPS sederhana: path per warna, eofill (lubang bolong), y dibalik."""
    h = result.height
    lines = ["%!PS-Adobe-3.0 EPSF-3.0",
             f"%%BoundingBox: 0 0 {result.width} {h}",
             "%%Creator: xbanner vectorize (konsep VectorFree)",
             "%%EndComments"]
    for s in result.shapes:
        r, g, b = (c / 255 for c in s.color)
        lines.append(f"{r:.3f} {g:.3f} {b:.3f} setrgbcolor")
        for pts in s.contours_filled:
            if len(pts) < 3:
                continue
            lines.append(f"newpath {pts[0][0]:.1f} {h - pts[0][1]:.1f} moveto")
            for x, y in pts[1:]:
                lines.append(f"{x:.1f} {h - y:.1f} lineto")
            lines.append("closepath")
        lines.append("eofill")
    lines.append("showpage")
    lines.append("%%EOF")
    return "\n".join(lines)


def render_color_png(shape: ColorShape, width: int, height: int) -> Image.Image:
    """PNG transparan satu warna dari mask segmentation (tepi persis)."""
    arr = np.zeros((height, width, 4), np.uint8)
    arr[shape.mask] = (*shape.color, 255)
    return Image.fromarray(arr, "RGBA")


def render_composite_png(result: TraceResult) -> Image.Image:
    """Render semua warna dari mask (hasil segmentation apa adanya)."""
    arr = np.zeros((result.height, result.width, 4), np.uint8)
    for s in result.shapes:
        arr[s.mask] = (*s.color, 255)
    return Image.fromarray(arr, "RGBA")


def save_trace(result: TraceResult, out_dir: str, stem="trace",
               layout="stacked"):
    """Tulis SVG + EPS + PNG transparan per warna. Kembalikan dict path."""
    os.makedirs(out_dir, exist_ok=True)
    paths = {}
    svg_path = os.path.join(out_dir, f"{stem}.svg")
    with open(svg_path, "w") as f:
        f.write(to_svg(result, layout=layout))
    paths["svg"] = svg_path
    eps_path = os.path.join(out_dir, f"{stem}.eps")
    with open(eps_path, "w") as f:
        f.write(to_eps(result))
    paths["eps"] = eps_path
    paths["layers"] = []
    for i, s in enumerate(result.shapes):
        p = os.path.join(out_dir, f"{stem}-warna{i:02d}-{s.hex[1:]}.png")
        render_color_png(s, result.width, result.height).save(p)
        paths["layers"].append(p)
    return paths


if __name__ == "__main__":
    import argparse, json
    ap = argparse.ArgumentParser(description="Trace bitmap -> vektor per warna")
    ap.add_argument("image")
    ap.add_argument("-c", "--colors", type=int, default=12)
    ap.add_argument("--remove-bg", action="store_true")
    ap.add_argument("--tolerance", type=float, default=2.0)
    ap.add_argument("--min-area", type=int, default=150)
    ap.add_argument("-o", "--out", default="output/trace")
    ap.add_argument("--layout", choices=["stacked", "cutout"], default="stacked")
    a = ap.parse_args()
    res = trace_image(Image.open(a.image), colors=a.colors,
                      remove_bg=a.remove_bg, tolerance=a.tolerance,
                      min_area=a.min_area)
    stem = os.path.splitext(os.path.basename(a.image))[0]
    paths = save_trace(res, a.out, stem, layout=a.layout)
    print(json.dumps({"warna": len(res.shapes), "path": res.path_count,
                      "node": res.node_count,
                      "svg_byte": os.path.getsize(paths["svg"]),
                      "eps_byte": os.path.getsize(paths["eps"]),
                      "paths": paths}, indent=1))
