# Color separation + Color Range tracing

## When to use

Flat artwork — logos, stickers, illustrations, ornaments — that must
become editable vector layers, or a small JPG logo that must print
clean at banner size.

## Technique

Borrowed from screen printing: split the image into one film per ink
color.

1. Denoise, then quantize to a palette of dominant colors (2-40).
2. Merge near-identical colors and tiny regions into their nearest
   large neighbor (noise filter).
3. Trace each color region's contour (marching squares, holes
   included); simplify with Douglas-Peucker while keeping sharp
   corners as mandatory points; smooth stretches become Bezier
   curves.
4. Layouts: **stacked** (largest color below, hole-closed contours)
   for display, **cutout** (exact contour per color) for screen-print
   separation. Each color stays its own layer.
5. Automatic Color Range: detect dominant colors, then select each
   color across the whole image by color distance with an adjustable
   fuzziness threshold — flat shapes separate cleanly because edges
   follow color boundaries exactly.
6. Export SVG/EPS plus a transparent PNG per color.

## Notes / limits

- Gradients become flat bands (inherent to tracing); photos belong to
  subject segmentation, not tracing.
- Contour follows the quantized pixel boundary; sub-pixel edge
  inference and forced straight lines are not there yet, so geometric
  lettering is less clean than dedicated tracers.
- Background removal must only remove border-connected regions, or a
  large object touching one edge gets deleted.

## Example

Proven tracing a graduation silhouette illustration: 24-color input
reduced to 8 clean colors, 116 paths, installed as 8 separate layers
at the exact original position.
