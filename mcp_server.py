"""MCP server editor X-banner berlayer (Fase 1).

Jalankan: python mcp_server.py  (stdio)
Satu dokumen aktif dalam memori per sesi.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mcp.server import MCPServer
from document import Document, Layer, import_image_cover
import export as exporter

mcp = MCPServer("xbanner-editor")
_doc: Document | None = None


def _require():
    if _doc is None:
        raise ValueError("belum ada banner; panggil create_banner dulu")
    return _doc


@mcp.tool()
def create_banner(width: int = 1616, height: int = 4450, dpi: int = 72) -> str:
    """Buat banner baru. Default preset X-banner 57x157cm @72dpi CMYK."""
    global _doc
    _doc = Document(width, height, dpi, "CMYK")
    return f"banner {width}x{height} @{dpi}dpi CMYK dibuat"


@mcp.tool()
def import_image(path: str, name: str = "Foto") -> str:
    """Import foto utuh JPG/PNG jadi layer pixel (cover, tanpa stretch)."""
    doc = _require()
    layer = doc.add(import_image_cover(path, doc, name))
    return f"layer {layer.id} '{name}' ditambahkan"


@mcp.tool()
def add_gradient(name: str, colors: list, angle: float = 90,
                 kind: str = "linear", blend: str = "normal",
                 opacity: float = 1.0) -> str:
    """Tambah layer gradasi. colors: [[pos0-1,[r,g,b]],...]"""
    doc = _require()
    layer = doc.add(Layer(name, "gradient", blend=blend, opacity=opacity,
                          params={"colors": [(c[0], tuple(c[1])) for c in colors],
                                  "angle": angle, "kind": kind}))
    return f"layer {layer.id} '{name}' ditambahkan"


@mcp.tool()
def add_shape(name: str, shape: str, x: int, y: int, width: int, height: int,
              fill: list = [255, 0, 0], gradient: list = None, angle: float = 90,
              stroke: list = None, stroke_width: int = 0, radius: int = 40,
              blend: str = "normal", opacity: float = 1.0) -> str:
    """Tambah shape vektor: rect/rounded_rect/ellipse/polygon/star/arrow/ribbon."""
    doc = _require()
    params = {"shape": shape, "width": width, "height": height,
              "fill": tuple(fill), "radius": radius,
              "stroke_width": stroke_width, "angle": angle}
    if gradient:
        params["gradient"] = [(c[0], tuple(c[1])) for c in gradient]
    if stroke:
        params["stroke"] = tuple(stroke)
    layer = doc.add(Layer(name, "shape", x, y, opacity=opacity, blend=blend, params=params))
    return f"layer {layer.id} '{name}' ditambahkan"


@mcp.tool()
def add_text(name: str, text: str, x: int, y: int, size: int = 120,
             family: str = "Montserrat", weight: str = "extrabold",
             color: list = [255, 255, 255], align: str = "center",
             max_width: int = None, letter_spacing: int = 0,
             blend: str = "normal", opacity: float = 1.0) -> str:
    """Tambah text layer parametrik. Font bebas diganti (Montserrat/Arial)."""
    doc = _require()
    params = {"text": text, "family": family, "weight": weight, "size": size,
              "color": tuple(color), "align": align, "letter_spacing": letter_spacing}
    if max_width:
        params["max_width"] = max_width
    layer = doc.add(Layer(name, "text", x, y, opacity=opacity, blend=blend, params=params))
    return f"layer {layer.id} '{name}' ditambahkan"


@mcp.tool()
def list_layers() -> str:
    """Daftar layer bawah->atas."""
    doc = _require()
    lines = []
    def walk(layers, depth=0):
        for l in layers:
            lines.append("  " * depth + f"{l.id} {l.name} [{l.kind}] "
                         f"blend={l.blend} opacity={l.opacity} visible={l.visible} pos=({l.x},{l.y})")
            walk(l.children, depth + 1)
    walk(doc.layers)
    return "\n".join(lines) or "(kosong)"


@mcp.tool()
def set_layer(name_or_id: str, opacity: float = None, blend: str = None,
              visible: bool = None, x: int = None, y: int = None,
              rename: str = None) -> str:
    """Ubah properti layer."""
    doc = _require()
    layer = doc.find(int(name_or_id) if str(name_or_id).isdigit() else name_or_id)
    if layer is None:
        raise ValueError(f"layer tidak ditemukan: {name_or_id}")
    if opacity is not None: layer.opacity = opacity
    if blend is not None: layer.blend = blend
    if visible is not None: layer.visible = visible
    if x is not None: layer.x = x
    if y is not None: layer.y = y
    if rename is not None: layer.name = rename
    return f"layer {layer.id} '{layer.name}' diperbarui"


@mcp.tool()
def trace_to_vector(path: str, colors: int = 12, remove_bg: bool = False,
                    tolerance: float = 2.0, layout: str = "stacked",
                    out_dir: str = None, add_to_banner: bool = False,
                    x: int = 0, y: int = 0) -> str:
    """Trace bitmap jadi vektor per warna (konsep VectorFree).

    Segmentation palet N warna (2-40) -> contour marching squares ->
    Douglas-Peucker (sudut tajam dipertahankan) -> SVG + EPS + PNG
    transparan per warna sebagai layer terpisah. remove_bg membuang
    region warna border. layout: stacked|cutout. add_to_banner=True
    memasang layer per warna ke banner aktif di posisi (x, y).
    Mengembalikan ringkasan + path file hasil.
    """
    from PIL import Image
    import vectorize
    img = Image.open(path)
    result = vectorize.trace_image(img, colors=colors, remove_bg=remove_bg,
                                   tolerance=tolerance)
    stem = os.path.splitext(os.path.basename(path))[0] + "-trace"
    out = out_dir or os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                  "output", "trace")
    paths = vectorize.save_trace(result, out, stem, layout=layout)
    added = ""
    if add_to_banner:
        doc = _require()
        for i, shape in enumerate(result.shapes):
            png = vectorize.render_color_png(shape, result.width, result.height)
            doc.add(Layer(f"Vektor {i} {shape.hex}", "pixel", x, y,
                          params={"image": png}))
        added = f" {len(result.shapes)} layer warna dipasang ke banner di ({x},{y})."
    return (f"trace {result.width}x{result.height}: {len(result.shapes)} warna, "
            f"{result.path_count} path, {result.node_count} node, "
            f"SVG {os.path.getsize(paths['svg'])} byte -> {paths['svg']}, "
            f"EPS -> {paths['eps']}, layer PNG per warna: "
            f"{len(paths['layers'])} file di {out}.{added}")


@mcp.tool()
def split_image_to_layers(path: str, colors: int = 16,
                          model: str = "u2net_human_seg",
                          ocr: bool = True, color_layers: bool = True,
                          out_dir: str = None,
                          tiff_path: str = None,
                          panel_path: str = None) -> str:
    """Pecah gambar flat jadi layer (Fase 2): background bersih
    (inpaint area subjek), subjek transparan (rembg), layer per warna
    dominan (Color Range otomatis via vectorize), dan text layer
    parametrik hasil OCR (RapidOCR). Hasil pecahan menjadi dokumen
    aktif (ukuran = ukuran gambar) sehingga export_tiff/list_layers/
    set_layer langsung bekerja padanya. Text layer OCR default tidak
    visible (teks asli masih di layer warna; nyalakan saat mengedit).
    tiff_path/panel_path opsional untuk langsung export."""
    import json as _json
    import split as splitter
    global _doc
    res = splitter.split_image(path, colors=colors, model=model,
                               do_color=color_layers, do_ocr=ocr)
    _doc = splitter.build_document(res)
    stem = os.path.splitext(os.path.basename(path))[0] + "-pecahan"
    out = out_dir or os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                  "output", "split")
    paths = splitter.save_split(res, out, stem)
    extra = ""
    if tiff_path:
        exporter.export_layered_tiff(_doc, tiff_path,
                                     icc_profile=res.icc_profile)
        extra += (f" TIFF berlayer CMYK -> {tiff_path} "
                  f"({os.path.getsize(tiff_path)} byte).")
    if panel_path:
        from PIL import Image
        splitter.make_panel(res, Image.open(path).convert("RGB"), panel_path)
        extra += f" Panel perbandingan -> {panel_path}."
    ocr_info = res.report.get("ocr", {})
    return (f"pecahan {res.width}x{res.height}: {len(_doc.layers)} layer "
            f"(background bersih, "
            f"{len(res.trace.shapes) if res.trace else 0} warna dominan, "
            f"subjek bbox {res.subject_bbox}, "
            f"{len(res.texts)} teks OCR"
            + (f", OCR gagal: {ocr_info['gagal']}" if "gagal" in ocr_info else "")
            + f"). Layer PNG + report JSON di {out} "
            f"({paths['report']}). Dokumen aktif = hasil pecahan.{extra}")


@mcp.tool()
def export_tiff(path: str) -> str:
    """Export layered TIFF CMYK."""
    doc = _require()
    exporter.export_layered_tiff(doc, path)
    return f"TIFF berlayer CMYK ditulis ke {path} ({os.path.getsize(path)} byte)"


@mcp.tool()
def export_preview(path: str) -> str:
    """Export preview PNG RGB kecil."""
    doc = _require()
    exporter.export_preview(doc, path)
    return f"preview ditulis ke {path}"


@mcp.tool()
def unpack_layers(path: str, out_dir: str = None, zip_output: bool = False, drive: bool = False) -> str:
    """Bongkar TIFF/PSD berlayer jadi PNG per layer + manifest detail.

    Setiap layer (urutan bawah->atas) diexport PNG transparan ukuran
    kanvas penuh (posisi dipertahankan) + PNG crop sebatas rect layer
    (+ PNG mask bila ada), nama berurutan NN-nama-layer.png. Manifest
    JSON + MD mencatat per layer: blend mode (nama Photoshop), opacity,
    fill opacity, visible, rect, grup induk, mask, clipping, tipe
    layer (pixel/text/shape/smart object/adjustment/group), channel,
    dan info dokumen (kanvas, DPI, mode warna, ICC). File flat
    dilaporkan jujur sebagai flat, composite-nya yang diexport.
    out_dir default: output/unpack-<nama file> di samping server.
    zip_output=True: hasil dibungkus satu ZIP STORED tanpa compress
    (<nama-file>-unpacked.zip di samping folder hasil).
    drive=True: zip dibuat dan path-nya dilaporkan siap upload Google
    Drive; upload dilakukan Muse lewat konektor Drive, bukan server ini.
    """
    import unpack as unpacker
    out = out_dir or os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "output",
        "unpack-" + os.path.splitext(os.path.basename(path))[0])
    m = unpacker.unpack(path, out, zip_output=zip_output, drive=drive)
    d = m["document"]
    lines = [f"{d['file']}: {d['width']}x{d['height']} {d['color_mode']}"
             f"{' FLAT (tanpa layer)' if d.get('flat') else ''}, "
             f"{d['layer_count']} layer -> {out}"]
    for l in m["layers"]:
        lines.append(f"  {l['z']:02d} {l['name']} [{l['type']}] "
                     f"blend={l['blend_mode']} opacity={l['opacity_percent']}%"
                     f" visible={l['visible']} -> {l['png_canvas']}")
    lines.append(f"manifest: {m['manifest_json']} + {m['manifest_md']}")
    if m.get("zip_path"):
        lines.append(f"zip (stored, tanpa compress): {m['zip_path']} "
                     f"({m['zip_bytes']} byte, {len(m['zip_files'])} file)")
    if m.get("drive_upload_ready"):
        lines.append(f"siap upload Google Drive: {m['drive_upload_ready']} "
                     "(upload lewat konektor Drive Muse)")
    return "\n".join(lines)


if __name__ == "__main__":
    mcp.run()
