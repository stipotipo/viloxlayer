"""Text layer parametrik: Montserrat (variable, semua weight) + Arial
(Liberation Sans, metrik identik). Font bebas diganti lewat params."""
from __future__ import annotations

import os
from PIL import Image, ImageDraw, ImageFont

FONTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")

MONTSERRAT_WEIGHTS = {
    "thin": 100, "extralight": 200, "light": 300, "regular": 400,
    "medium": 500, "semibold": 600, "bold": 700, "extrabold": 800, "black": 900,
}


def load_font(family="Montserrat", weight="bold", size=100, italic=False):
    fam = family.strip().lower()
    if fam == "montserrat":
        font = ImageFont.truetype(os.path.join(FONTS_DIR, "Montserrat-Variable.ttf"), size)
        w = MONTSERRAT_WEIGHTS.get(str(weight).lower().replace(" ", ""), 700) \
            if not str(weight).isdigit() else int(weight)
        try:
            font.set_variation_by_axes([w])
        except Exception:
            pass
        return font
    if fam in ("oswald", "barlow condensed", "barlowcondensed"):
        if fam == "oswald":
            font = ImageFont.truetype(os.path.join(FONTS_DIR, "Oswald-Variable.ttf"), size)
            w = MONTSERRAT_WEIGHTS.get(str(weight).lower().replace(" ", ""), 700) \
                if not str(weight).isdigit() else int(weight)
            try:
                font.set_variation_by_axes([min(w, 700)])
            except Exception:
                pass
            return font
        bold = str(weight).lower() in ("bold", "extrabold", "black") or \
            (str(weight).isdigit() and int(weight) >= 700)
        return ImageFont.truetype(os.path.join(
            FONTS_DIR, "BarlowCondensed-" + ("Bold" if bold else "SemiBold") + ".ttf"), size)
    if fam in ("arial", "liberation sans", "liberation"):
        bold = str(weight).lower() in ("bold", "extrabold", "black", "semibold") or \
            (str(weight).isdigit() and int(weight) >= 600)
        name = "LiberationSans-" + ("BoldItalic" if bold and italic else
                                    "Bold" if bold else
                                    "Italic" if italic else "Regular") + ".ttf"
        return ImageFont.truetype(os.path.join(FONTS_DIR, name), size)
    # font upload sendiri: cari file di fonts/ berdasarkan nama
    for f in os.listdir(FONTS_DIR):
        if f.lower().startswith(fam.replace(" ", "")) and f.lower().endswith((".ttf", ".otf")):
            return ImageFont.truetype(os.path.join(FONTS_DIR, f), size)
    raise FileNotFoundError(f"font tidak ditemukan: {family}")


def render_text(params) -> Image.Image:
    """params: text, family, weight, size, color (rgb), align, line_spacing,
    letter_spacing, max_width (wrap), italic, stroke_width, stroke_color."""
    size = int(params.get("size", 100))
    font = load_font(params.get("family", "Montserrat"), params.get("weight", "bold"),
                     size, params.get("italic", False))
    text = params["text"]
    max_w = params.get("max_width")
    ls = params.get("letter_spacing", 0)
    lines = []
    for para in text.split("\n"):
        if max_w:
            words, cur = para.split(), ""
            for word in words:
                trial = (cur + " " + word).strip()
                if font.getlength(trial) + ls * len(trial) <= max_w or not cur:
                    cur = trial
                else:
                    lines.append(cur); cur = word
            lines.append(cur)
        else:
            lines.append(para)
    line_h = int(size * params.get("line_spacing", 1.15))
    widths = [font.getlength(l) + ls * max(0, len(l) - 1) for l in lines]
    w = int(max(widths)) + 8
    h = line_h * len(lines) + int(size * 0.3)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    color = tuple(params.get("color", (0, 0, 0))) + (255,)
    sw = int(params.get("stroke_width", 0))
    sc = tuple(params.get("stroke_color", (0, 0, 0))) + (255,)
    align = params.get("align", "left")
    for i, line in enumerate(lines):
        x = 4 if align == "left" else (w - widths[i]) / 2 if align == "center" else w - widths[i] - 4
        y = i * line_h
        if ls:
            cx = x
            for ch in line:
                d.text((cx, y), ch, font=font, fill=color, stroke_width=sw, stroke_fill=sc)
                cx += font.getlength(ch) + ls
        else:
            d.text((x, y), line, font=font, fill=color, stroke_width=sw, stroke_fill=sc)
    return img
