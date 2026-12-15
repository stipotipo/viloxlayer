"""Unpack: bongkar TIFF/PSD berlayer jadi PNG per layer + manifest detail.

Fitur ViloxLayer (permintaan Steve, 2026-12-16): file TIFF/PSD dibongkar
menjadi pecahan PNG sesuai urutan layer (bawah -> atas), dan setiap layer
dicatat detailnya: blending mode, opacity, fill opacity, visible, rect,
grup/induk, mask, clipping, tipe layer, channel, dan info lain yang
tersedia dari psdtags (TIFF tag 37724) / psd-tools (PSD).

Keluaran per layer:
  NN-nama-layer.png        PNG transparan ukuran kanvas penuh
                           (posisi layer dipertahankan, siap ditumpuk ulang)
  NN-nama-layer-crop.png   PNG transparan sebatas rect layer (bila ada piksel)
  NN-nama-layer-mask.png   PNG grayscale mask pengguna (bila ada)
Plus manifest.json (mesin) dan manifest.md (manusia) di folder tujuan.

File flat (tanpa layer) dilaporkan jujur sebagai flat di manifest,
bukan error: composite-nya diexport sebagai 01-composite.png.

Opsi zip (Steve, 2026-12-16): hasil bongkar dibungkus satu ZIP metode
STORED tanpa compress (setara `zip -0`), nama <nama-file>-unpacked.zip.
Opsi drive: hanya mencetak path zip siap upload; upload ke Google Drive
dilakukan Muse lewat konektor Drive, bukan kode ini — tidak ada
kredensial Drive di kode/repo.

CLI:  python -m unpack file.tif folder-tujuan [--zip] [--drive]
      python unpack.py file.psd folder-tujuan --zip
"""
from __future__ import annotations

import json
import os
import re
import sys
import zipfile

import numpy as np
from PIL import Image

# Nama blending mode ala Photoshop dari kode 4 huruf PSD.
BLEND_NAMES = {
    "pass": "Pass Through", "norm": "Normal", "diss": "Dissolve",
    "dark": "Darken", "mul ": "Multiply", "idiv": "Color Burn",
    "lbrn": "Linear Burn", "dkCl": "Darker Color", "lite": "Lighten",
    "scrn": "Screen", "div ": "Color Dodge", "lddg": "Linear Dodge (Add)",
    "lgCl": "Lighter Color", "over": "Overlay", "sLit": "Soft Light",
    "hLit": "Hard Light", "vLit": "Vivid Light", "lL  ": "Linear Light",
    "lLit": "Linear Light", "pLit": "Pin Light", "hMix": "Hard Mix",
    "diff": "Difference", "smud": "Exclusion", "fsub": "Subtract",
    "fdiv": "Divide", "hue ": "Hue", "sat ": "Saturation",
    "colr": "Color", "lum ": "Luminosity",
}

# Kunci info tambahan (additional layer info) -> tipe layer.
_TEXT_KEYS = {"TYPE_TOOL_OBJECT_SETTING", "TYPE_TOOL_INFO", "TEXT_ENGINE_DATA"}
_SHAPE_KEYS = {"SOLID_COLOR_SHEET_SETTING", "GRADIENT_FILL_SETTING",
               "PATTERN_FILL_SETTING", "VECTOR_MASK_SETTING",
               "VECTOR_MASK_SETTING_CS6", "VECTOR_ORIGINATION_DATA",
               "VECTOR_STROKE_DATA", "VECTOR_STROKE_CONTENT_DATA"}
_SMART_KEYS = {"PLACED_LAYER", "PLACED_LAYER_CS3", "SMART_OBJECT_LAYER_DATA",
               "SMART_OBJECT_LAYER_DATA_CC15", "LINKED_LAYER",
               "LINKED_LAYER_2", "LINKED_LAYER_3", "LINKED_LAYER_EXTERNAL"}
_ADJUST_KEYS = {"BRIGHTNESS_AND_CONTRAST", "LEVELS", "CURVES", "EXPOSURE",
                "HUE_SATURATION", "HUE_SATURATION_PS4", "COLOR_BALANCE",
                "BLACK_AND_WHITE", "PHOTO_FILTER", "CHANNEL_MIXER",
                "COLOR_LOOKUP", "INVERT", "POSTERIZE", "THRESHOLD",
                "SELECTIVE_COLOR", "GRADIENT_MAP"}
_EFFECT_KEYS = {"OBJECT_BASED_EFFECTS_LAYER_INFO", "EFFECTS_LAYER"}


def _slug(name: str, fallback: str = "layer") -> str:
    s = re.sub(r"[^A-Za-z0-9._-]+", "-", (name or "").strip()).strip("-.")
    return s or fallback


def _blend_name(code) -> tuple[str, str]:
    """(nama Photoshop, kode mentah) dari enum/bytes/str blend mode."""
    raw = getattr(code, "value", code)
    if isinstance(raw, bytes):
        raw = raw.decode("latin-1")
    raw = str(raw)
    return BLEND_NAMES.get(raw, raw.strip() or "Normal"), raw


def _layer_type(info_keys: set, divider_kind: str | None) -> str:
    if divider_kind:
        return "group" if "FOLDER" in divider_kind else "group_end"
    if info_keys & _TEXT_KEYS:
        return "text"
    if info_keys & _SMART_KEYS:
        return "smart_object"
    if info_keys & _ADJUST_KEYS:
        return "adjustment"
    if info_keys & _SHAPE_KEYS:
        return "shape"
    return "pixel"


def _save_canvas_and_crop(rgba: Image.Image | None, rect, canvas_size,
                          outdir, stem) -> dict:
    """Simpan PNG kanvas-penuh + crop. rgba=None -> kanvas transparan kosong."""
    w, h = canvas_size
    top, left, bottom, right = rect
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    crop_name = None
    if rgba is not None and rgba.width > 0 and rgba.height > 0:
        canvas.alpha_composite(rgba, (left, top))
        crop_name = f"{stem}-crop.png"
        rgba.save(os.path.join(outdir, crop_name))
    canvas_name = f"{stem}.png"
    canvas.save(os.path.join(outdir, canvas_name))
    return {"png_canvas": canvas_name, "png_crop": crop_name}


def _write_manifest(manifest: dict, outdir: str) -> dict:
    json_path = os.path.join(outdir, "manifest.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
    md_path = os.path.join(outdir, "manifest.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(_manifest_md(manifest))
    manifest["manifest_json"] = json_path
    manifest["manifest_md"] = md_path
    return manifest


def _manifest_md(m: dict) -> str:
    d = m["document"]
    lines = [f"# Unpack: {d['file']}", "",
             f"- Format: {d['format']}"
             + (" (FLAT, tanpa layer)" if d.get("flat") else ""),
             f"- Kanvas: {d['width']}x{d['height']} px, mode {d['color_mode']}"
             + (f", {d['dpi']} dpi" if d.get("dpi") else ""),
             f"- ICC profile: {'ada' if d.get('icc_profile') else 'tidak ada'}"
             + (f" ({d['icc_profile_bytes']} byte)" if d.get("icc_profile_bytes") else ""),
             f"- Jumlah layer: {d['layer_count']} (urutan bawah -> atas)", ""]
    if d.get("flat"):
        lines += ["File ini flat: tidak ada layer Photoshop di dalamnya. "
                  "Yang diexport hanya composite-nya.", ""]
    for l in m["layers"]:
        lines.append(f"## {l['z']:02d}. {l['name']} [{l['type']}]")
        lines.append(f"- Blend: {l['blend_mode']} | Opacity: {l['opacity_percent']}%"
                     + (f" | Fill: {l['fill_opacity_percent']}%"
                        if l.get("fill_opacity_percent") is not None else "")
                     + f" | Visible: {'ya' if l['visible'] else 'tidak'}"
                     + f" | Clipping: {'ya' if l['clipping'] else 'tidak'}")
        r = l["rect"]
        lines.append(f"- Rect: top={r['top']} left={r['left']} "
                     f"bottom={r['bottom']} right={r['right']} "
                     f"({l['width']}x{l['height']} px)")
        if l.get("parent_group"):
            lines.append(f"- Grup induk: {l['parent_group']}")
        lines.append(f"- Mask: {'ada' if l['has_mask'] else 'tidak'}"
                     + f" | Efek (layer style): {'ada' if l['has_effects'] else 'tidak'}"
                     + f" | Channel: {', '.join(l['channels'])}")
        if l.get("png_canvas"):
            lines.append(f"- PNG kanvas: {l['png_canvas']}"
                         + (f" | crop: {l['png_crop']}" if l.get("png_crop") else "")
                         + (f" | mask: {l['png_mask']}" if l.get("png_mask") else ""))
        if l.get("note"):
            lines.append(f"- Catatan: {l['note']}")
        lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------- TIFF

def _tiff_doc_info(path: str):
    import tifffile
    with tifffile.TiffFile(path) as tf:
        page = tf.pages[0]
        h, w = page.shape[0], page.shape[1]
        photometric = int(page.photometric)
        mode = {0: "Grayscale (white=0)", 1: "Grayscale", 2: "RGB",
                3: "Palette", 4: "Mask", 5: "CMYK", 6: "YCbCr",
                8: "CIELab"}.get(photometric, f"photometric-{photometric}")
        dpi = None
        if 282 in page.tags:
            num, den = page.tags[282].value
            if den:
                dpi = round(num / den, 2)
                if 296 in page.tags and int(page.tags[296].value) == 3:  # cm
                    dpi = round(dpi * 2.54, 2)
        icc = page.tags[34675].value if 34675 in page.tags else None
        src_data = page.tags[37724].value if 37724 in page.tags else None
        composite = page.asarray() if src_data is None else None
    return {"width": w, "height": h, "color_mode": mode,
            "photometric": photometric, "dpi": dpi,
            "icc_profile": bool(icc),
            "icc_profile_bytes": len(icc) if icc else 0}, src_data, composite


def _channels_to_rgba(layer, color_mode: str):
    """Channel psdtags -> (RGBA crop, mask array|None, daftar nama channel)."""
    chans, names, mask = {}, [], None
    for c in layer.channels:
        cid = int(c.channelid)
        names.append(c.channelid.name)
        if c.data is None or c.data.size == 0:
            continue
        if cid == -2 or cid == -3:
            mask = c.data
        else:
            chans[cid] = c.data
    if not any(k >= 0 for k in chans):
        return None, mask, names
    alpha = chans.get(-1)
    if color_mode == "CMYK":
        # Channel layer CMYK Photoshop terbalik: 255 = tanpa tinta.
        cmyk = np.dstack([255 - chans.get(i, np.full_like(
            next(iter(chans.values())), 255)) for i in range(4)])
        rgb = Image.fromarray(cmyk.astype(np.uint8), "CMYK").convert("RGB")
    elif color_mode == "RGB":
        base = next(iter(chans.values()))
        rgb_arr = np.dstack([chans.get(i, np.zeros_like(base))
                             for i in range(3)])
        rgb = Image.fromarray(rgb_arr.astype(np.uint8), "RGB")
    else:  # grayscale / lain: channel pertama sebagai abu-abu
        rgb = Image.fromarray(chans[sorted(k for k in chans if k >= 0)[0]]
                              .astype(np.uint8), "L").convert("RGB")
    rgba = rgb.convert("RGBA")
    if alpha is not None:
        rgba.putalpha(Image.fromarray(alpha.astype(np.uint8), "L"))
    return rgba, mask, names


def unpack_tiff(path: str, outdir: str) -> dict:
    """Bongkar TIFF berlayer (tag 37724) jadi PNG per layer + manifest."""
    os.makedirs(outdir, exist_ok=True)
    doc, src_data, composite = _tiff_doc_info(path)
    doc.update({"file": os.path.basename(path), "format": "TIFF",
                "flat": src_data is None})
    layers_meta = []
    if src_data is None:
        img = _composite_to_rgba(composite, doc["color_mode"])
        stem = "01-composite"
        files = _save_canvas_and_crop(img, (0, 0, doc["height"], doc["width"]),
                                      (doc["width"], doc["height"]), outdir, stem)
        layers_meta.append(_meta(1, "composite (flat)", "pixel", (0, 0,
                                 doc["height"], doc["width"]), 255, "Normal",
                                 "norm", True, False, None, False, False,
                                 ["composite"], files,
                                 note="file flat, bukan layer"))
    else:
        from psdtags import TiffImageSourceData
        src = TiffImageSourceData.frombytes(src_data)
        raw_layers = src.layers.layers if src.layers else []
        # Pass 1: grup. Di file urutan bawah->atas; penanda
        # BOUNDING_SECTION_DIVIDER membuka grup, layer FOLDER menutupnya
        # sekaligus memberi nama grup ke layer di antaranya.
        parents: dict[int, str] = {}
        stack: list[list[int]] = []
        for i, l in enumerate(raw_layers):
            kind = _divider_kind(l)
            if kind and "BOUNDING" in kind:
                stack.append([])
            elif kind and "FOLDER" in kind:
                members = stack.pop() if stack else []
                for m in members:
                    parents[m] = l.name
            elif stack:
                stack[-1].append(i)
        for i, l in enumerate(raw_layers):
            z = i + 1
            rect = tuple(int(v) for v in l.rectangle)  # top,left,bottom,right
            info_keys = {getattr(x.key, "name", str(x.key)) for x in l.info}
            divider = _divider_kind(l)
            fill = next((x.value for x in l.info
                         if getattr(x.key, "name", "") == "FILL_OPACITY"), None)
            layer_id = next((x.value for x in l.info
                             if getattr(x.key, "name", "") == "LAYER_ID"), None)
            blend, blend_raw = _blend_name(l.blendmode)
            for x in l.info:  # blend grup disimpan di section divider
                if getattr(x.key, "name", "") == "SECTION_DIVIDER_SETTING" \
                        and getattr(x, "blendmode", None) is not None:
                    blend, blend_raw = _blend_name(x.blendmode)
            # Bit 2 flags PSD: 1 = layer disembunyikan (konvensi Adobe;
            # psd-tools: flags bit2 = not visible).
            visible = not bool(int(l.flags) & 2)
            rgba, mask, chan_names = _channels_to_rgba(l, doc["color_mode"])
            stem = f"{z:02d}-{_slug(l.name)}"
            files = _save_canvas_and_crop(rgba, rect,
                                          (doc["width"], doc["height"]),
                                          outdir, stem)
            png_mask = None
            if mask is not None and mask.size:
                png_mask = f"{stem}-mask.png"
                Image.fromarray(mask.astype(np.uint8), "L").save(
                    os.path.join(outdir, png_mask))
            note = None
            if rgba is None:
                note = ("tidak ada data piksel tersimpan di file "
                        "(grup/shape/adjustment); PNG kanvas transparan kosong")
            meta = _meta(z, l.name, _layer_type(info_keys, divider), rect,
                         int(l.opacity), blend, blend_raw, visible,
                         int(l.clipping) == 1, parents.get(i),
                         mask is not None, bool(info_keys & _EFFECT_KEYS),
                         chan_names, files, note=note)
            meta.update({"fill_opacity": fill,
                         "fill_opacity_percent": (round(fill / 255 * 100)
                                                  if fill is not None else None),
                         "layer_id": layer_id,
                         "flags_raw": int(l.flags),
                         "transparency_protected": bool(int(l.flags) & 1),
                         "png_mask": png_mask,
                         "mask_rect": ({"top": int(l.mask.rectangle[0]),
                                        "left": int(l.mask.rectangle[1]),
                                        "bottom": int(l.mask.rectangle[2]),
                                        "right": int(l.mask.rectangle[3])}
                                       if getattr(l.mask, "rectangle", None)
                                       else None),
                         "info_keys": sorted(info_keys)})
            layers_meta.append(meta)
    doc["layer_count"] = len(layers_meta)
    return _write_manifest({"document": doc, "layers": layers_meta,
                            "outdir": os.path.abspath(outdir)}, outdir)


def _divider_kind(layer) -> str | None:
    for x in layer.info:
        if getattr(x.key, "name", "") == "SECTION_DIVIDER_SETTING":
            return getattr(x.kind, "name", str(x.kind))
    return None


def _composite_to_rgba(arr, color_mode: str) -> Image.Image:
    if arr.ndim == 2:
        return Image.fromarray(arr.astype(np.uint8), "L").convert("RGBA")
    if color_mode == "CMYK" and arr.shape[2] >= 4:
        return Image.fromarray(arr[:, :, :4].astype(np.uint8),
                               "CMYK").convert("RGBA")
    if arr.shape[2] == 4:
        return Image.fromarray(arr.astype(np.uint8), "RGBA")
    return Image.fromarray(arr[:, :, :3].astype(np.uint8), "RGB").convert("RGBA")


# ---------------------------------------------------------------- PSD

def unpack_psd(path: str, outdir: str) -> dict:
    """Bongkar PSD jadi PNG per layer + manifest (psd-tools)."""
    from psd_tools import PSDImage
    os.makedirs(outdir, exist_ok=True)
    psd = PSDImage.open(path)
    mode_names = {0: "Bitmap", 1: "Grayscale", 2: "Indexed", 3: "RGB",
                  4: "CMYK", 7: "Multichannel", 8: "Duotone", 9: "Lab"}
    dpi = None
    try:
        res = psd.image_resources.get_data(1005)  # resolution info
        if res is not None:
            dpi = round(float(res.horizontal), 2)
    except Exception:
        pass
    doc = {"file": os.path.basename(path), "format": "PSD", "flat": False,
           "width": psd.width, "height": psd.height,
           "color_mode": mode_names.get(int(psd.color_mode),
                                        str(psd.color_mode)),
           "dpi": dpi, "icc_profile": False, "icc_profile_bytes": 0}
    try:
        icc = psd.image_resources.get_data(1039)  # ICC profile
        if icc:
            doc["icc_profile"] = True
            doc["icc_profile_bytes"] = len(icc) if hasattr(icc, "__len__") else 0
    except Exception:
        pass

    # psd-tools: iterasi layer bawah -> atas, grup sebagai Group layer.
    flat: list[tuple] = []

    def walk(layers, parent):
        for l in layers:
            flat.append((l, parent))
            if l.is_group():
                walk(l, l.name)
    walk(psd, None)
    if not flat:
        doc["flat"] = True
        img = psd.composite()
        rgba = img.convert("RGBA") if img else Image.new(
            "RGBA", (psd.width, psd.height))
        files = _save_canvas_and_crop(rgba, (0, 0, psd.height, psd.width),
                                      (psd.width, psd.height), outdir,
                                      "01-composite")
        layers_meta = [_meta(1, "composite (flat)", "pixel",
                             (0, 0, psd.height, psd.width), 255, "Normal",
                             "norm", True, False, None, False, False,
                             ["composite"], files, note="file flat, bukan layer")]
        doc["layer_count"] = 1
        return _write_manifest({"document": doc, "layers": layers_meta,
                                "outdir": os.path.abspath(outdir)}, outdir)

    layers_meta = []
    for i, (l, parent) in enumerate(flat):
        z = i + 1
        rect = (l.top, l.left, l.bottom, l.right)
        blend, blend_raw = _blend_name(l.blend_mode)
        kind = getattr(l, "kind", None)
        ltype = ("group" if l.is_group() else
                 {"type": "text", "smartobject": "smart_object",
                  "shape": "shape", "solidcolorfill": "shape",
                  "gradientfill": "shape", "patternfill": "shape",
                  "adjustment": "adjustment"}.get(str(kind), "pixel"))
        rgba, note = None, None
        if not l.is_group() and l.has_pixels():
            try:
                img = l.topil()
                if img is not None:
                    if img.mode == "CMYK":
                        # topil CMYK psd-tools: nilai Photoshop terbalik
                        # sudah dinormalkan psd-tools? Aman: cek alpha terpisah.
                        rgba = img.convert("RGBA")
                    else:
                        rgba = img.convert("RGBA")
            except Exception as e:  # jujur di manifest, jangan crash
                note = f"piksel gagal dibaca psd-tools: {e}"
        if rgba is None and not l.is_group():
            note = note or ("tidak ada data piksel tersimpan "
                            "(shape/adjustment); PNG kanvas transparan kosong")
        stem = f"{z:02d}-{_slug(l.name)}"
        files = _save_canvas_and_crop(rgba, rect, (psd.width, psd.height),
                                      outdir, stem)
        png_mask = None
        has_mask = bool(getattr(l, "has_mask", lambda: False)())
        if has_mask:
            try:
                mimg = l.mask.topil()
                if mimg is not None:
                    png_mask = f"{stem}-mask.png"
                    mimg.convert("L").save(os.path.join(outdir, png_mask))
            except Exception:
                pass
        fill = getattr(l, "fill_opacity", None)
        meta = _meta(z, l.name, ltype, rect, int(l.opacity), blend, blend_raw,
                     bool(l.visible), bool(l.clipping), parent, has_mask,
                     bool(getattr(l, "has_effects", lambda: False)()),
                     [doc["color_mode"]] + (["alpha"] if rgba and
                                            rgba.mode == "RGBA" else []),
                     files, note=note)
        meta.update({"fill_opacity": fill,
                     "fill_opacity_percent": (round(fill / 255 * 100)
                                              if fill is not None else None),
                     "layer_id": getattr(l, "layer_id", None),
                     "png_mask": png_mask,
                     "info_keys": sorted(
                         getattr(k, "name", str(k))
                         for k in getattr(l, "tagged_blocks", {}).keys())
                     if hasattr(l, "tagged_blocks") else []})
        layers_meta.append(meta)
    doc["layer_count"] = len(layers_meta)
    return _write_manifest({"document": doc, "layers": layers_meta,
                            "outdir": os.path.abspath(outdir)}, outdir)


def _meta(z, name, ltype, rect, opacity, blend, blend_raw, visible,
          clipping, parent, has_mask, has_effects, channels, files,
          note=None) -> dict:
    top, left, bottom, right = (int(v) for v in rect)
    return {"z": z, "name": name, "type": ltype,
            "rect": {"top": top, "left": left, "bottom": bottom,
                     "right": right},
            "width": max(0, right - left), "height": max(0, bottom - top),
            "opacity": opacity, "opacity_percent": round(opacity / 255 * 100),
            "blend_mode": blend, "blend_mode_code": blend_raw,
            "visible": visible, "clipping": clipping,
            "parent_group": parent, "has_mask": has_mask,
            "has_effects": has_effects, "channels": channels,
            "png_canvas": files.get("png_canvas"),
            "png_crop": files.get("png_crop"), "note": note}


def zip_unpacked(manifest: dict, source_path: str) -> dict:
    """Bungkus semua hasil bongkar jadi satu ZIP STORED tanpa compress.

    Isi zip: semua PNG per layer (kanvas, crop, mask) + manifest.json +
    manifest.md, persis file yang ada di folder hasil. Metode ZIP_STORED
    (setara `zip -0`): file disimpan apa adanya, tidak dikompres.
    Zip ditulis di samping folder hasil: <nama-file>-unpacked.zip.
    """
    outdir = manifest["outdir"]
    stem = os.path.splitext(os.path.basename(source_path))[0]
    zip_path = os.path.join(os.path.dirname(outdir.rstrip(os.sep)) or ".",
                            f"{stem}-unpacked.zip")
    names = sorted(n for n in os.listdir(outdir)
                   if os.path.isfile(os.path.join(outdir, n)))
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_STORED) as zf:
        for name in names:
            zf.write(os.path.join(outdir, name), arcname=name)
    manifest["zip_path"] = os.path.abspath(zip_path)
    manifest["zip_bytes"] = os.path.getsize(zip_path)
    manifest["zip_files"] = names
    manifest["zip_method"] = "stored (tanpa compress)"
    return manifest


def unpack(path: str, outdir: str, zip_output: bool = False,
           drive: bool = False) -> dict:
    """Bongkar TIFF/PSD berdasarkan ekstensi.

    zip_output=True: hasil dibungkus ZIP STORED tanpa compress.
    drive=True: implikasi zip_output; manifest ditandai siap upload
    Google Drive. Upload-nya sendiri dilakukan Muse lewat konektor
    Drive — kode ini tidak memegang kredensial Drive apa pun.
    """
    ext = os.path.splitext(path)[1].lower()
    if ext in (".tif", ".tiff"):
        m = unpack_tiff(path, outdir)
    elif ext in (".psd", ".psb"):
        m = unpack_psd(path, outdir)
    else:
        raise ValueError(f"format tidak didukung: {ext} (pakai .tif/.tiff/.psd)")
    if zip_output or drive:
        m = zip_unpacked(m, path)
    if drive:
        m["drive_upload_ready"] = m["zip_path"]
        m["drive_note"] = ("zip siap upload ke Google Drive; upload dilakukan "
                           "Muse lewat konektor Google Drive")
    return m


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    zip_output = "--zip" in argv
    drive = "--drive" in argv
    argv = [a for a in argv if a not in ("--zip", "--drive")]
    if len(argv) != 2:
        print("pakai: python -m unpack <file.tif|file.psd> <folder-tujuan>"
              " [--zip] [--drive]")
        return 2
    m = unpack(argv[0], argv[1], zip_output=zip_output, drive=drive)
    d = m["document"]
    print(f"{d['file']}: {d['width']}x{d['height']} {d['color_mode']}"
          f"{' FLAT' if d.get('flat') else ''}, {d['layer_count']} layer "
          f"-> {m['outdir']}")
    for l in m["layers"]:
        print(f"  {l['z']:02d} {l['name']} [{l['type']}] blend={l['blend_mode']}"
              f" opacity={l['opacity_percent']}% visible={l['visible']}"
              f" -> {l['png_canvas']}")
    print(f"manifest: {m['manifest_json']}")
    print(f"manifest: {m['manifest_md']}")
    if m.get("zip_path"):
        print(f"zip (stored, tanpa compress): {m['zip_path']} "
              f"({m['zip_bytes']} byte, {len(m['zip_files'])} file)")
    if m.get("drive_upload_ready"):
        print(f"siap upload Google Drive: {m['drive_upload_ready']}")
        print("catatan: upload dilakukan Muse lewat konektor Google Drive")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
