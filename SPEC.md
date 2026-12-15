# ViloxLayer — design spec (summary)

Goal: build fully layered, editable TIFF files (RGB or CMYK) at any
canvas size, driven by an AI through MCP tools. X-banner
57x157 cm @72dpi CMYK is the default preset, not a limit.

## Document model
Layer tree rendered parametrically: pixel/photo, text, vector shape,
gradient, group. Per layer: name, position, opacity, visibility,
blend mode (Normal/Multiply/Screen/Overlay/Soft Light), alpha mask.
Photos import cover-crop, never stretched. Text stays parametric —
font family/weight/size/color/spacing changeable at any time
(Montserrat for headings, Arial/Liberation Sans for body by default).

## Export
Layered TIFF via psdtags ImageSourceData (tag 37724): composite +
per-layer alpha and color channels, names, rects, blend, opacity,
visibility; optional ICC profile embedding. CMYK for print, RGB for
screen. PSD export secondary.

## Unpack
`unpack.py` reverses export: a layered TIFF (tag 37724 via psdtags) or
PSD (psd-tools) is dismantled into transparent PNGs per layer in
stacking order — full-canvas PNG (position preserved), cropped PNG per
layer rect, grayscale PNG per user mask — plus `manifest.json` /
`manifest.md` recording blend mode, opacity, fill opacity, visibility,
rect, parent group, mask, clipping, layer type, channels, and document
info (canvas, DPI, color mode, ICC). Group/shape/adjustment layers
without stored pixels get an empty transparent canvas PNG and an honest
note. Flat files are reported as flat; only the composite is exported.
Note: PSD layer-flag bit 2 means *hidden* (Adobe convention), despite
psdtags naming it `VISIBLE`. Options: `--zip` / `zip_output=True`
bundles the unpacked PNGs + manifest into `<name>-unpacked.zip` using
ZIP STORED (no compression); `--drive` / `drive=True` additionally
reports the zip path as ready for Google Drive upload, which the
calling agent performs through its own Drive connector — no Drive
credentials are stored in this code or repo.

## Techniques in the toolbox
- Skewed text (vertical shear, right side up — letters stand straight),
  never rotated text.
- Transparent-looking text: solid text layer below the photo, copy
  above with fill opacity 0 and a thin stroke.
- Fade masks (smoothstep gradient alpha) for photo-to-background blends.
- Conic metallic gradients (e.g. gold rings), pill shapes with
  exactly centered text, text on an arc with stroke + glow.
- Bitmap-to-vector tracing by color separation; automatic Color Range
  per dominant color; subject cutout; OCR text recovery.

## Workflow
Reconstruct from a reference image: plan the layer stack and the
technique per layer first, rebuild from zero layer by layer, QC
before final render (see README checklist), save as a layered
template. Splitting a flat image is for harvesting assets only —
split-then-inpaint is not the production path.
