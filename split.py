"""Fase 2: pecah gambar flat jadi layer (background + subjek + warna + teks).

Pipeline:
1. Subject segmentation — rembg (u2net_human_seg / isnet-general-use /
   birefnet bila modelnya ada) -> subjek transparan + mask. Komponen
   terhubung terbesar yang dipertahankan (orang utama), komponen lain
   (siluet ilustrasi, ornamen) dibuang dari mask subjek.
2. Background bersih — area subjek di-inpaint (OpenCV Telea). Jujur:
   inpaint klasik hanya bagus untuk tekstur/gradasi; elemen desain yang
   tertutup subjek (pita, teks) TIDAK bisa ditebak, hasilnya smear.
3. Color Range otomatis per warna dominan — vectorize.trace_image pada
   gambar dengan area subjek dibuat transparan, jadi layer per warna
   hanya berisi elemen flat (pita, siluet, ornamen, teks asli).
4. OCR teks — RapidOCR (PP-OCRv4 via onnxruntime, ringan, tanpa torch)
   dijalankan per pita horizontal agar teks kecil tetap terbaca. Teks
   terbaca jadi text layer parametrik Montserrat/Arial dengan posisi,
   ukuran, dan warna perkiraan. Teks outline/dekoratif sering gagal
   terbaca; itu dilaporkan apa adanya di report.

Hasil pecahan tidak pernah 100% sempurna; layer hasil pecahan memang
dimaksudkan untuk dikoreksi manual di UI editor (Fase 3).
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

import numpy as np
from PIL import Image
from scipy import ndimage

import vectorize
from document import Document, Layer


@dataclass
class TextBlock:
    text: str
    x: int
    y: int
    width: int
    height: int
    confidence: float
    size: int = 60            # ukuran font perkiraan (px)
    family: str = "Montserrat"
    weight: str = "extrabold"
    color: tuple = (0, 0, 0)


@dataclass
class SplitResult:
    width: int
    height: int
    background: Image.Image           # RGB, subjek sudah di-inpaint
    subject: Image.Image              # RGBA transparan, ukuran penuh
    subject_mask: object              # np.uint8 HxW 0..255
    subject_bbox: tuple               # (x0, y0, x1, y1)
    trace: object = None              # vectorize.TraceResult | None
    texts: list = field(default_factory=list)   # [TextBlock]
    report: dict = field(default_factory=dict)
    icc_profile: bytes = None
    dpi: int = 72


# --------------------------------------------------------------- subjek
def segment_subject(img: Image.Image, model="u2net_human_seg",
                    alpha_matting=True):
    """rembg -> (RGBA ukuran penuh, mask uint8, bbox, info).

    Hanya komponen terhubung terbesar yang dipertahankan supaya siluet
    ilustrasi/ornamen tidak ikut jadi 'subjek'. Alpha matting dijalankan
    pada crop bbox komponen terbesar (lebih ringan + tepi lebih bersih
    daripada matting gambar penuh)."""
    from rembg import new_session, remove
    session = new_session(model)
    cut = remove(img, session=session)          # RGBA, tanpa matting dulu
    alpha = np.asarray(cut)[:, :, 3]
    binary = alpha > 128
    lab, n = ndimage.label(binary)
    if n == 0:
        raise ValueError("rembg tidak menemukan subjek")
    sizes = ndimage.sum(binary, lab, range(1, n + 1))
    keep = int(np.argmax(sizes)) + 1
    comp = lab == keep
    ys, xs = np.where(comp)
    pad = 30
    x0 = max(0, xs.min() - pad); x1 = min(img.width, xs.max() + pad)
    y0 = max(0, ys.min() - pad); y1 = min(img.height, ys.max() + pad)
    info = {"model": model, "komponen_ditemukan": int(n),
            "komponen_terbesar_px": int(sizes.max()),
            "komponen_dibuang_px": int(sizes.sum() - sizes.max())}
    if alpha_matting:
        crop = img.crop((x0, y0, x1, y1))
        matted = remove(crop, session=session, alpha_matting=True,
                        alpha_matting_foreground_threshold=240,
                        alpha_matting_background_threshold=15,
                        alpha_matting_erode_size=10)
        a = np.asarray(matted)[:, :, 3].astype(np.float32)
        # batasi ke komponen terbesar (dilasi sedikit agar tepi rambut utuh)
        comp_crop = ndimage.binary_dilation(comp[y0:y1, x0:x1], iterations=6)
        a = np.where(comp_crop, a, 0)
        mask = np.zeros((img.height, img.width), np.uint8)
        mask[y0:y1, x0:x1] = a.astype(np.uint8)
        info["alpha_matting"] = True
    else:
        mask = np.where(comp, alpha, 0).astype(np.uint8)
        info["alpha_matting"] = False
    rgba = np.dstack([np.asarray(img), mask])
    # bersihkan fringe: erosi 1px pada alpha penuh
    eroded = ndimage.grey_erosion(mask, size=(3, 3))
    rgba[:, :, 3] = np.where(mask > 200, eroded, mask)
    ys, xs = np.where(rgba[:, :, 3] > 10)
    bbox = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
    return Image.fromarray(rgba, "RGBA"), rgba[:, :, 3].copy(), bbox, info


# ------------------------------------------------------------ background
def inpaint_background(img: Image.Image, mask: np.ndarray,
                       dilate=8, radius=12, method="row"):
    """Isi area subjek. Mask didilasi agar fringe tepi ikut terhapus.

    method="row" (default): interpolasi linear per baris antara pixel
    dikenal di kiri-kanan mask. Untuk banner (background kertas/gradasi
    + pita horizontal) ini jauh lebih bersih daripada Telea, yang pada
    area subjek besar meninggalkan blob warna subjek (medali/jubah).
    method="telea": OpenCV inpaint klasik, untuk tekstur organik.
    Keduanya tidak bisa mengarang elemen desain yang tertutup subjek."""
    import cv2
    m = (mask > 10).astype(np.uint8)
    if dilate:
        m = cv2.dilate(m, np.ones((dilate, dilate), np.uint8))
    arr = np.asarray(img).astype(np.float32)
    if method == "telea":
        bgr = cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)
        filled = cv2.inpaint(bgr, m, radius, cv2.INPAINT_TELEA)
        return Image.fromarray(cv2.cvtColor(filled, cv2.COLOR_BGR2RGB), "RGB")
    out = arr.copy()
    h, w = m.shape
    xs = np.arange(w)
    for y in range(h):
        known = m[y] == 0
        if known.all():
            continue
        if not known.any():
            continue                      # baris penuh mask: diisi vertikal nanti
        for c in range(3):
            out[y, :, c] = np.interp(xs, xs[known], arr[y, known, c])
    # baris yang seluruhnya tertutup: interpolasi vertikal dari baris dikenal
    full = np.where(m.all(axis=1))[0]
    if len(full):
        known_rows = np.where(~m.all(axis=1))[0]
        for y in full:
            y0 = known_rows[known_rows < y]
            y1 = known_rows[known_rows > y]
            a = out[y0[-1]] if len(y0) else out[y1[0]]
            b = out[y1[0]] if len(y1) else a
            t = 0.5 if len(y0) and len(y1) else 0.0
            out[y] = a * (1 - t) + b * t
    # haluskan hanya di dalam mask agar streak interpolasi tidak kasar
    blurred = cv2.GaussianBlur(out, (0, 0), 6)
    sel = m.astype(bool)
    out[sel] = blurred[sel] * 0.55 + out[sel] * 0.45
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGB")


# ------------------------------------------------------------------ OCR
def ocr_texts(img: Image.Image, band=1300, overlap=260, min_conf=0.55):
    """RapidOCR per pita horizontal -> [TextBlock] + info.

    Gambar banner tinggi; OCR sekali jalan akan mengecilkan gambar dan
    teks kecil hilang. Pita tumpang tindih, hasil duplikat dijahit
    berdasarkan IoU bbox + teks sama."""
    from rapidocr_onnxruntime import RapidOCR
    engine = RapidOCR()
    raw = []
    y = 0
    while y < img.height:
        crop = img.crop((0, y, img.width, min(img.height, y + band)))
        result, _ = engine(np.asarray(crop))
        for box, text, conf in (result or []):
            if conf < min_conf or not text.strip():
                continue
            xs = [p[0] for p in box]; ys = [p[1] + y for p in box]
            raw.append(TextBlock(text.strip(), int(min(xs)), int(min(ys)),
                                 int(max(xs) - min(xs)),
                                 int(max(ys) - min(ys)), float(conf)))
        if y + band >= img.height:
            break
        y += band - overlap
    # dedupe: bbox tumpang tindih besar + teks mirip -> simpan conf tertinggi
    raw.sort(key=lambda t: -t.confidence)
    kept = []
    for t in raw:
        dup = False
        for k in kept:
            ix = max(0, min(t.x + t.width, k.x + k.width) - max(t.x, k.x))
            iy = max(0, min(t.y + t.height, k.y + k.height) - max(t.y, k.y))
            inter = ix * iy
            union = t.width * t.height + k.width * k.height - inter
            if union and inter / union > 0.45:
                dup = True
                break
        if not dup:
            kept.append(t)
    kept.sort(key=lambda t: (t.y, t.x))
    for t in kept:
        _estimate_text_style(img, t)
    return kept, {"mesin": "RapidOCR PP-OCRv4 (onnxruntime)",
                  "pita": int(np.ceil(img.height / (band - overlap))),
                  "terbaca": len(kept)}


def _estimate_text_style(img: Image.Image, t: TextBlock):
    """Perkiraan ukuran font, keluarga, dan warna dari bbox OCR.

    Ukuran: dari lebar teks (bbox teks miring/skew tingginya membengkak
    karena garis naik, jadi tinggi bbox tidak bisa dipercaya untuk
    display text). Lebar rata-rata karakter ~0,55em (display condensed)
    / 0,48em (Arial); diambil yang lebih kecil dari perkiraan tinggi.
    Warna: cluster warna terbesar di antara pixel yang jauh dari warna
    median bbox (background setempat) — bukan median semua pixel fg,
    supaya ornamen kecil (confetti) tidak mengalahkan warna huruf.
    Keluarga: teks besar display -> Montserrat ExtraBold; kecil -> Arial."""
    nchar = max(1, len(t.text.replace(" ", "")))
    if t.height >= 55:
        t.family, t.weight = "Montserrat", "extrabold"
        size_w = t.width / (nchar * 0.55)
    else:
        t.family, t.weight = "Arial", "regular"
        size_w = t.width / (nchar * 0.48)
    t.size = max(12, int(round(min(t.height / 0.72, size_w))))
    crop = np.asarray(img.crop((t.x, t.y, t.x + t.width,
                                t.y + t.height))).reshape(-1, 3).astype(float)
    if len(crop) == 0:
        return
    bg = np.median(crop, axis=0)
    dist = np.linalg.norm(crop - bg, axis=1)
    fg = crop[dist > max(60, np.percentile(dist, 70))]
    if len(fg):
        q = (fg // 32).astype(int)
        keys, counts = np.unique(q, axis=0, return_counts=True)
        best = keys[int(np.argmax(counts))]
        sel = fg[np.all(q == best, axis=1)]
        t.color = tuple(int(c) for c in np.median(sel, axis=0))


# ------------------------------------------------------------- pipeline
def split_image(path: str, colors=16, model="u2net_human_seg",
                do_color=True, do_ocr=True, alpha_matting=True) -> SplitResult:
    src = Image.open(path)
    icc = src.info.get("icc_profile")
    dpi = int(round((src.info.get("dpi") or (72, 72))[0])) or 72
    img = src.convert("RGB")            # CMYK -> RGB untuk pipeline edit
    report = {"sumber": os.path.basename(path), "ukuran": [img.width, img.height],
              "mode_asli": src.mode, "dpi": dpi,
              "icc_byte": len(icc) if icc else 0}

    subject, mask, bbox, info = segment_subject(img, model, alpha_matting)
    report["subjek"] = {**info, "bbox": list(bbox),
                        "area_px": int((mask > 10).sum())}
    background = inpaint_background(img, mask)
    report["background"] = "inpaint interpolasi per-baris (mask dilasi 8px); Telea tersedia via method=telea"

    trace = None
    if do_color:
        # area subjek dibuat transparan: layer warna = elemen flat saja
        flat = np.dstack([np.asarray(img),
                          np.where(mask > 10, 0, 255).astype(np.uint8)])
        trace = vectorize.trace_image(Image.fromarray(flat, "RGBA"),
                                      colors=colors, tolerance=2.0,
                                      min_area=80, min_contour_area=60)
        report["warna_dominan"] = {
            "jumlah": len(trace.shapes),
            "warna": [{"hex": s.hex, "area_px": int(s.area)}
                      for s in trace.shapes]}

    texts = []
    if do_ocr:
        try:
            texts, ocr_info = ocr_texts(img)
            report["ocr"] = {**ocr_info, "teks": [
                {"teks": t.text, "x": t.x, "y": t.y, "w": t.width,
                 "h": t.height, "conf": round(t.confidence, 3),
                 "size_perkiraan": t.size, "font": f"{t.family} {t.weight}",
                 "warna": "#%02x%02x%02x" % t.color} for t in texts]}
        except Exception as e:      # OCR gagal tidak menggagalkan pecahan
            report["ocr"] = {"gagal": repr(e)}

    return SplitResult(img.width, img.height, background, subject, mask,
                       bbox, trace, texts, report, icc, dpi)


def build_document(res: SplitResult, text_visible=False) -> Document:
    """Susun hasil pecahan jadi Document berlayer (bawah -> atas):
    background bersih, layer per warna dominan, subjek, teks OCR.

    Teks OCR default TIDAK visible: teks asli masih ada di layer warna,
    menyalakan keduanya membuat teks dobel. Nyalakan text layer +
    matikan/sembunyikan bagian teks asli saat mau mengedit teks."""
    doc = Document(res.width, res.height, res.dpi, "CMYK")
    doc.add(Layer("Background bersih (inpaint)", "pixel", 0, 0,
                  params={"image": res.background.convert("RGBA")}))
    if res.trace is not None:
        for i, shape in enumerate(res.trace.shapes):
            png = vectorize.render_color_png(shape, res.width, res.height)
            doc.add(Layer(f"Warna {i} {shape.hex}", "pixel", 0, 0,
                          params={"image": png}))
    x0, y0, x1, y1 = res.subject_bbox
    doc.add(Layer("Subjek (transparan)", "pixel", x0, y0,
                  params={"image": res.subject.crop((x0, y0, x1, y1))}))
    for i, t in enumerate(res.texts):
        doc.add(Layer(f"Teks OCR {i}: {t.text[:28]}", "text", t.x, t.y,
                      visible=text_visible,
                      params={"text": t.text, "family": t.family,
                              "weight": t.weight, "size": t.size,
                              "color": t.color, "align": "left",
                              "sumber": "ocr", "confidence": t.confidence}))
    return doc


def save_split(res: SplitResult, out_dir: str, stem="pecahan"):
    """Tulis PNG per layer + report JSON. Kembalikan dict path."""
    os.makedirs(out_dir, exist_ok=True)
    paths = {}
    p = os.path.join(out_dir, f"{stem}-background-bersih.png")
    res.background.save(p); paths["background"] = p
    p = os.path.join(out_dir, f"{stem}-subjek-transparan.png")
    res.subject.crop(res.subject_bbox).save(p); paths["subjek"] = p
    p = os.path.join(out_dir, f"{stem}-mask-subjek.png")
    Image.fromarray(res.subject_mask).save(p); paths["mask"] = p
    paths["warna"] = []
    if res.trace is not None:
        for i, shape in enumerate(res.trace.shapes):
            p = os.path.join(out_dir, f"{stem}-warna{i:02d}-{shape.hex[1:]}.png")
            vectorize.render_color_png(shape, res.width, res.height).save(p)
            paths["warna"].append(p)
    p = os.path.join(out_dir, f"{stem}-report.json")
    with open(p, "w") as f:
        json.dump(res.report, f, indent=1, ensure_ascii=False)
    paths["report"] = p
    return paths


def make_panel(res: SplitResult, original: Image.Image, path: str,
               panel_h=1150):
    """Panel perbandingan layer hasil pecahan:
    Asli | Background bersih | Subjek | Warna dominan | Teks OCR | Composite."""
    from PIL import ImageDraw
    from text import load_font
    doc = build_document(res)
    composite = doc.render_composite_rgb()
    # subjek di atas checkerboard
    checker = Image.new("RGB", (res.width, res.height), (255, 255, 255))
    d = ImageDraw.Draw(checker)
    s = 90
    for yy in range(0, res.height, s):
        for xx in range(0, res.width, s):
            if (xx // s + yy // s) % 2:
                d.rectangle([xx, yy, xx + s, yy + s], fill=(205, 205, 205))
    checker.paste(res.subject, (0, 0), res.subject)
    warna = Image.new("RGB", (res.width, res.height), (255, 255, 255))
    if res.trace is not None:
        comp = vectorize.render_composite_png(res.trace)
        warna.paste(comp, (0, 0), comp)
    teks = Image.new("RGB", (res.width, res.height), (150, 150, 150))
    d = ImageDraw.Draw(teks)
    for t in res.texts:
        d.rectangle([t.x, t.y, t.x + t.width, t.y + t.height],
                    outline=(220, 40, 40), width=6)
        try:
            f = load_font(t.family, t.weight, t.size)
        except Exception:
            f = load_font("Arial", "regular", t.size)
        d.text((t.x, t.y), t.text, font=f, fill=t.color)
    panels = [("ASLI (flat)", original), ("BACKGROUND BERSIH", res.background),
              ("SUBJEK", checker), ("WARNA DOMINAN", warna),
              ("TEKS OCR (editable)", teks), ("COMPOSITE PECAHAN", composite)]
    pw = int(res.width * panel_h / res.height)
    label_h = 46
    sheet = Image.new("RGB", (pw * len(panels), panel_h + label_h),
                      (255, 255, 255))
    d = ImageDraw.Draw(sheet)
    try:
        lf = load_font("Arial", "bold", 30)
    except Exception:
        lf = None
    for i, (label, im) in enumerate(panels):
        sheet.paste(im.resize((pw, panel_h), Image.LANCZOS),
                    (i * pw, label_h))
        d.text((i * pw + 10, 8), label, font=lf, fill=(0, 0, 0))
    sheet.save(path)
    return path


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Pecah gambar flat jadi layer")
    ap.add_argument("image")
    ap.add_argument("-c", "--colors", type=int, default=16)
    ap.add_argument("--model", default="u2net_human_seg")
    ap.add_argument("--no-ocr", action="store_true")
    ap.add_argument("--no-color", action="store_true")
    ap.add_argument("-o", "--out", default="output/split")
    ap.add_argument("--tiff", default=None, help="path export layered TIFF CMYK")
    ap.add_argument("--panel", default=None, help="path panel perbandingan PNG")
    a = ap.parse_args()
    res = split_image(a.image, colors=a.colors, model=a.model,
                      do_color=not a.no_color, do_ocr=not a.no_ocr)
    stem = os.path.splitext(os.path.basename(a.image))[0] + "-pecahan"
    paths = save_split(res, a.out, stem)
    doc = build_document(res)
    out = {"layer": [l.name for l in doc.layers], "paths": paths,
           "report": res.report}
    if a.tiff:
        import export as exporter
        exporter.export_layered_tiff(doc, a.tiff, icc_profile=res.icc_profile)
        out["tiff"] = a.tiff
        out["tiff_byte"] = os.path.getsize(a.tiff)
    if a.panel:
        make_panel(res, Image.open(a.image).convert("RGB"), a.panel)
        out["panel"] = a.panel
    print(json.dumps(out, indent=1, ensure_ascii=False))
