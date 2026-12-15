"""Export: layered TIFF RGB/CMYK (psdtags), PSD (psd-tools), preview PNG."""
from __future__ import annotations

import numpy as np
import tifffile
from PIL import Image
from psdtags import (PsdBlendMode, PsdChannel, PsdChannelId, PsdColorSpaceType,
                     PsdCompressionType, PsdFormat, PsdKey, PsdLayer, PsdLayerFlag, PsdLayers,
                     PsdRectangle, PsdUserMask, TiffImageSourceData)

BLEND_MAP = {
    "normal": PsdBlendMode.NORMAL, "multiply": PsdBlendMode.MULTIPLY,
    "screen": PsdBlendMode.SCREEN, "overlay": PsdBlendMode.OVERLAY,
    "soft_light": PsdBlendMode.SOFT_LIGHT,
}


def _layer_cmyk_channels(doc, layer):
    """Render layer -> (rect, [alpha, C, M, Y, K] array uint8)."""
    img = layer.render_rgba(doc)
    rgb = Image.new("RGB", img.size, (255, 255, 255))
    rgb.paste(img, (0, 0), img)
    cmyk = np.asarray(rgb.convert("CMYK"))
    alpha = np.asarray(img)[:, :, 3]
    # Photoshop menyimpan CMYK terbalik (255 = tanpa tinta) di channel layer
    chans = [alpha] + [255 - cmyk[:, :, i] for i in range(4)]
    rect = PsdRectangle(layer.y, layer.x, layer.y + img.height, layer.x + img.width)
    return rect, chans


def _layer_rgb_channels(doc, layer):
    """Render layer -> (rect, [alpha, R, G, B] array uint8)."""
    img = layer.render_rgba(doc)
    arr = np.asarray(img)
    chans = [arr[:, :, 3], arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]]
    rect = PsdRectangle(layer.y, layer.x, layer.y + img.height, layer.x + img.width)
    return rect, chans


def export_layered_tiff(doc, path, icc_profile=None, mode=None):
    """Export layered TIFF. mode: "CMYK" (default, print) or "RGB".
    Defaults to doc.mode when mode is None."""
    mode = (mode or getattr(doc, "mode", "CMYK") or "CMYK").upper()
    if mode not in ("CMYK", "RGB"):
        raise ValueError(f"mode tidak dikenal: {mode}")
    if mode == "CMYK":
        comp = np.asarray(doc.render_composite_cmyk())
        # composite TIFF CMYK standar: 0 = tanpa tinta (Pillow sudah begitu)
        nch, photometric = 4, "separated"
        colorspace = PsdColorSpaceType.CMYK
        components = (0, 0, 0, 65535)
    else:
        comp = np.asarray(doc.render_composite_rgb())
        nch, photometric = 3, "rgb"
        colorspace = PsdColorSpaceType.RGB
        components = (65535, 65535, 65535, 0)
    psd_layers = []
    # export SEMUA layer termasuk invisible (mis. text layer OCR yang
    # dimatikan agar tidak dobel); composite tetap dari layer visible.
    for layer in doc.all_layers():
        if mode == "CMYK":
            rect, chans = _layer_cmyk_channels(doc, layer)
        else:
            rect, chans = _layer_rgb_channels(doc, layer)
        channels = [PsdChannel(PsdChannelId.TRANSPARENCY_MASK,
                               PsdCompressionType.RLE, chans[0])]
        for i in range(nch):
            channels.append(PsdChannel(PsdChannelId(i), PsdCompressionType.RLE, chans[i + 1]))
        psd_layers.append(PsdLayer(
            name=layer.name, channels=channels, rectangle=rect,
            opacity=int(round(layer.opacity * 255)),
            blendmode=BLEND_MAP.get(layer.blend, PsdBlendMode.NORMAL),
            # bit2 flags PSD = layer disembunyikan (Adobe/psd-tools:
            # bit2 = not visible); nama PsdLayerFlag.VISIBLE menyesatkan
            flags=(PsdLayerFlag.PHOTOSHOP5 if layer.visible else
                   PsdLayerFlag.PHOTOSHOP5 | PsdLayerFlag.VISIBLE),
        ))
    src = TiffImageSourceData(
        psdformat=PsdFormat.LE32BIT,
        layers=PsdLayers(key=PsdKey.LAYER, layers=psd_layers, has_transparency=True),
        usermask=PsdUserMask(colorspace=colorspace,
                             components=components, opacity=50),
    )
    tag_bytes = src.tobytes()
    extratags = [(37724, "B", len(tag_bytes), tag_bytes, True)]
    if icc_profile:
        # tag 34675 = ICCProfile; pertahankan profil file sumber (SWOP)
        extratags.append((34675, "B", len(icc_profile), icc_profile, True))
    tifffile.imwrite(
        path, comp, photometric=photometric, compression="lzw",
        resolution=(doc.dpi, doc.dpi), resolutionunit="INCH",
        extratags=extratags,
        metadata=None,
    )
    return path


def export_preview(doc, path, max_w=540):
    img = doc.render_composite_rgb()
    img.thumbnail((max_w, max_w * 4), Image.LANCZOS)
    img.save(path)
    return path


def export_psd(doc, path):
    """PSD CMYK via psd-tools bila memungkinkan."""
    from psd_tools import PSDImage
    psd = PSDImage.new(mode="CMYK", size=(doc.width, doc.height), depth=8)
    for layer in doc.flat_layers():
        img = layer.render_rgba(doc)
        rgb = Image.new("RGB", img.size, (255, 255, 255))
        rgb.paste(img, (0, 0), img)
        cmyk = rgb.convert("CMYK")
        # psd-tools pixel layer dari PIL CMYK + alpha mask terpisah tidak
        # langsung didukung; gabungkan alpha sebagai channel ke-5 tidak bisa,
        # jadi layer ditulis CMYK dengan alpha diterapkan ke putih.
        psd.create_pixel_layer(cmyk, name=layer.name, top=layer.y, left=layer.x,
                               opacity=int(round(layer.opacity * 255)))
    psd.save(path)
    return path
