# ViloxLayer

![ViloxLayer](assets/hero.png)

**MCP server and engine for building fully layered, editable TIFF files
(RGB or CMYK) at any canvas size** — banners, posters, stickers, and
print designs. An X-banner (57×157 cm @ 72 dpi, CMYK) is just the
default preset, not a limit.

ViloxLayer lets an AI assistant build a design layer by layer —
background, shapes, gradients, parametric text, photos, traced vectors —
and export a layered TIFF whose layers stay editable in Photoshop-style
tools, instead of one flat image.

> **Status: experimental.** ViloxLayer is still being tried out and is
> under active development. A reconstruction may not match the reference
> image exactly — how close it gets depends on how difficult the image
> is: unavailable original fonts, complex illustrations, elements hidden
> behind others, and similar details can all leave visible differences.

## Features

- **Any canvas size** (pixels + DPI), **RGB or CMYK** output.
- **Layered TIFF export** with Photoshop layer data
  (`ImageSourceData` tag 37724 via
  [psdtags](https://github.com/cgohlke/psdtags)): layer names, position,
  blend mode, opacity, visibility, alpha + color channels per layer.
  Optional ICC profile embedding (e.g. U.S. Web Coated SWOP for print).
- **Parametric layers**: pixel/photo (cover-crop, never stretched),
  text (font family/weight/size/color/spacing freely changeable),
  vector shapes (rect, rounded rect, ellipse, polygon, star, arrow,
  ribbon) with solid/gradient fill and stroke, linear/radial gradients,
  groups. Blend modes: Normal, Multiply, Screen, Overlay, Soft Light.
- **Bitmap-to-vector tracer** (`vectorize.py`, own Python implementation
  of the color-separation concept): palette segmentation (2–40 colors),
  marching-squares contours, Douglas–Peucker with sharp corners kept,
  stacked/cutout layouts, background removal, SVG + EPS export and a
  transparent PNG per color (ready for screen-print separation).
- **Flat-image splitter** (`split.py`): subject cutout (rembg), clean
  background inpaint, dominant-color layers (automatic Color Range),
  and OCR text recovered as parametric text layers (RapidOCR).
- **Bundled free fonts** (SIL OFL / Liberation): Montserrat, Oswald,
  Barlow Condensed, Dancing Script, Great Vibes, Allura,
  Playfair Display Italic, Liberation Sans (Arial-metric-compatible).
  Drop your own TTF/OTF into `fonts/` to use it by name.
- **Layer unpacker** (`unpack.py`): dismantle a layered TIFF/PSD into
  one transparent PNG per layer in stacking order (bottom → top),
  full-canvas (position preserved) plus a cropped PNG per layer rect
  and a grayscale PNG for user masks, with a JSON + Markdown manifest
  recording every layer's blend mode (Photoshop name), opacity, fill
  opacity, visibility, rect, parent group, mask, clipping, layer type
  (pixel/text/shape/smart object/adjustment/group), and channels, plus
  document info (canvas, DPI, color mode, ICC). Flat files are
  reported honestly as flat. CLI: `python -m unpack file.tif outdir`.
  Add `--zip` to bundle all unpacked files into one ZIP stored without
  compression (`<name>-unpacked.zip`, like `zip -0`); `--drive` also
  marks the zip ready for Google Drive upload (the upload itself is
  done by the calling agent through its Drive connector — no Drive
  credentials live in this code).
- **MCP server** (stdio) with 12 tools, usable from any MCP client.

## Install

```bash
git clone https://github.com/stipotipo/viloxlayer.git
cd viloxlayer
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python test_e2e.py        # end-to-end smoke test, writes output/
python mcp_server.py      # MCP server on stdio
```

Python 3.10+. The splitter's heavier dependencies (rembg, RapidOCR,
OpenCV) are only needed for `split_image_to_layers`; the core engine,
tracer, and export work without them.

## MCP tools

| Tool | What it does |
|---|---|
| `create_banner` | New document, any `width`/`height`/`dpi`, `mode` RGB or CMYK (default: X-banner preset) |
| `import_image` | Add a whole JPG/PNG photo as a pixel layer (cover, no stretch) |
| `add_gradient` | Gradient layer (linear/radial, multi-stop) |
| `add_shape` | Parametric vector shape with fill/gradient/stroke |
| `add_text` | Parametric text layer, font freely changeable |
| `list_layers` | Layer tree, bottom → top |
| `set_layer` | Opacity, blend, visibility, position, rename |
| `trace_to_vector` | Trace a bitmap into per-color vector layers (SVG/EPS/PNG) |
| `split_image_to_layers` | Split a flat image into background/subject/color/text layers |
| `export_tiff` | Layered TIFF, RGB or CMYK |
| `export_preview` | Small RGB PNG preview |
| `unpack_layers` | Dismantle a layered TIFF/PSD into per-layer PNGs + detail manifest |

Example session (what the AI calls, in order):

```text
create_banner(width=1616, height=4450, dpi=72, mode="CMYK")
add_gradient(name="Background", colors=[[0,[16,32,96]],[1,[96,16,64]]])
add_text(name="Title", text="PROMO SPESIAL", x=808, y=300, size=180,
         family="Montserrat", weight="extrabold")
import_image(path="model-transparent.png", name="Model")
export_tiff(path="banner.tif")
```

## Workflow: reconstruction, not splitting

The production workflow this project was built around:

1. Start from a reference image. **Plan the layer stack first** —
   background, layer 1, layer 2, … — and assign a technique to each
   layer (parametric shape, skewed text, transparent photo, fade mask,
   traced vector, stock asset, watermark…).
2. **Rebuild from zero, layer by layer.** The reference is a visual
   guide, not material to slice up. Split-then-inpaint of a finished
   design leaves artifacts where elements were covered; reconstruction
   does not. Splitting tools are for harvesting assets (subject cutout,
   traced illustration, OCR text) only.
3. Save the result as a layered template; the next order only swaps
   photo, name, and text.

### QC checklist before final render

1. No empty/unfilled shape (nothing blank that is filled in the reference).
2. Every reference element present: background, shapes, text, photo,
   ornaments, watermark.
3. Grouped text: one font family, exactly the same size.
4. Text may be partly covered by an element only while it stays readable.
5. Nothing transparent/faded that should be solid.
6. Slanted text via **skew** (right side pulled up, letters stand
   straight), never rotate.
7. Composite compared side-by-side with the reference and visually
   inspected before calling it done.

## Honest limitations

- Editing/compositing happens in RGB; CMYK conversion happens at export
  (preview shows the CMYK result). Embed a source ICC profile when
  print color must match an existing file.
- Layered TIFFs are verified by reading them back with psdtags
  (names/rects/blend/opacity/channels intact); validate in your
  Photoshop version before production runs.
- PSD export flattens layer alpha onto white (psd-tools limitation);
  TIFF is the primary layered format.
- OCR text size/position is approximate; traced gradients become flat
  color bands (inherent to tracing).

## Techniques / Skills

Reconstruction quality depends on the techniques behind each layer —
and that library grows. Proven techniques live in
[`skills/`](skills/README.md), one file each: skewed text,
transparent text over a photo, seamless fade masks, conic metallic
rings, arc text with glow, color-separation tracing, font matching,
and the layer-plan workflow itself. Read them before making a layer
plan; an AI assistant using the MCP tools can do the same.

**Tried a technique that worked?** Add it: copy
[`skills/TEMPLATE.md`](skills/TEMPLATE.md), fill in when to use it,
the steps, limits, and a real example, then open a pull request.
Only techniques you have actually tried and proven — no theory. The
maintainer reviews before anything merges.

## Privacy

ViloxLayer has **no accounts and no login**. It never asks for, stores,
or sends your email address, password, API keys, or any other
credentials, and it contains **no telemetry, analytics, or
phone-home code**. The engine, tracer, exporter, layer unpacker, and
the MCP server (stdio, on your own machine) process your files
locally and make no network requests of their own; your images and
designs stay on your computer.

Two honest caveats:

- Installing dependencies with `pip` obviously uses the network, and
  the optional flat-image splitter's `rembg` dependency may download
  its segmentation model file the first time it runs if the model is
  not already cached. That is a model download by the dependency —
  ViloxLayer itself does not upload your images anywhere.
- The unpacker's `--drive` flag does **not** log in to Google Drive
  and holds no Drive credentials or tokens. It only bundles the
  unpacked files into a local ZIP and reports the ZIP's path as ready
  for upload. Any upload is done by you, or by your own agent through
  your own connected Drive account, entirely outside ViloxLayer. If
  Drive is not connected, unpacking and ZIP creation still work
  fully, locally.

## License

MIT — see [LICENSE](LICENSE). Bundled fonts keep their own free
licenses (SIL Open Font License 1.1; Liberation Sans under the SIL OFL).
