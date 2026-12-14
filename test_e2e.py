"""Tes ujung-ke-ujung Fase 1: banner contoh -> TIFF CMYK berlayer -> baca lagi."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from document import Document, Layer
import export as exporter

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
os.makedirs(OUT, exist_ok=True)

doc = Document.xbanner()
doc.add(Layer("Background gradasi", "gradient", params={
    "colors": [(0.0, (12, 24, 84)), (0.55, (16, 92, 168)), (1.0, (8, 160, 190))],
    "angle": 90}))
doc.add(Layer("Pita emas", "shape", 0, 1180, params={
    "shape": "ribbon", "width": 1616, "height": 340, "wave": 70,
    "gradient": [(0.0, (212, 160, 32)), (0.5, (250, 215, 110)), (1.0, (196, 138, 24))],
    "angle": 0}))
doc.add(Layer("Lingkaran aksen", "shape", 1080, 300, opacity=0.35, blend="screen", params={
    "shape": "ellipse", "width": 760, "height": 760, "fill": (120, 210, 255)}))
doc.add(Layer("Judul", "text", 108, 560, params={
    "text": "PROMO\nSPESIAL", "family": "Montserrat", "weight": "extrabold",
    "size": 300, "color": (255, 255, 255), "align": "center", "max_width": 1400}))
doc.add(Layer("Isi", "text", 208, 1750, params={
    "text": "Diskon hingga 50% untuk semua layanan cetak\nselama bulan ini. Kunjungi gerai kami\ndan tunjukkan banner ini.",
    "family": "Arial", "weight": "regular", "size": 92,
    "color": (255, 255, 255), "align": "center", "max_width": 1200}))
doc.add(Layer("Bintang", "shape", 120, 2600, params={
    "shape": "star", "width": 420, "height": 420, "points": 5,
    "fill": (255, 205, 60), "stroke": (160, 110, 10), "stroke_width": 6}))
doc.add(Layer("Kaki", "text", 108, 3950, params={
    "text": "METRO DIGITAL PRINTING", "family": "Montserrat", "weight": "bold",
    "size": 104, "color": (255, 230, 150), "align": "center",
    "max_width": 1400, "letter_spacing": 6}))

tiff = os.path.join(OUT, "xbanner-contoh.tif")
preview = os.path.join(OUT, "xbanner-contoh-preview.png")
exporter.export_layered_tiff(doc, tiff)
exporter.export_preview(doc, preview)
print("TIFF:", tiff, os.path.getsize(tiff), "byte")
print("Preview:", preview, os.path.getsize(preview), "byte")

# baca kembali
import tifffile
from psdtags import TiffImageSourceData
with tifffile.TiffFile(tiff) as tif:
    page = tif.pages[0]
    print("composite:", page.shape, page.photometric, "dpi tags:",
          page.tags[282].value, page.tags[283].value)
    print("tag 37724 ada:", 37724 in page.tags)
src = TiffImageSourceData.fromtiff(tiff)
print("layer terbaca:", len(src.layers))
for l in src.layers:
    print("-", l.name, "| rect", l.rectangle, "| blend", l.blendmode,
          "| opacity", l.opacity, "| channels",
          [(int(c.channelid), None if c.data is None else c.data.shape) for c in l.channels])

try:
    psd = os.path.join(OUT, "xbanner-contoh.psd")
    exporter.export_psd(doc, psd)
    print("PSD:", psd, os.path.getsize(psd), "byte")
    from psd_tools import PSDImage
    p = PSDImage.open(psd)
    print("PSD terbaca:", p.width, p.height, "layers:", [l.name for l in p])
except Exception as e:
    print("PSD GAGAL:", type(e).__name__, e)
