# Layer-plan reconstruction workflow

## When to use

Any reference image that must become an editable layered template.
This is the core ViloxLayer workflow.

## Technique

1. **Plan before executing.** Write the layer stack explicitly —
   background, layer 1, layer 2, ... — with the technique assigned
   to each layer (parametric shape, skewed text, transparent photo,
   fade mask, traced vector, stock asset, watermark...). Get the
   plan approved/corrected before rendering; a wrong direction is
   caught in a minute, not after a render.
2. **Rebuild from zero, layer by layer.** The reference is a visual
   guide, not material to slice up. Split-then-inpaint of a finished
   design leaves streaks where elements were covered, because the
   covered pixels do not exist in the flat file.
3. Splitting tools (subject cutout, tracing, OCR, Color Range) are
   for **harvesting assets only** — lifting a subject, tracing an
   illustration, reading text to retype.
4. Person photos enter as transparent PNGs, never pasted flat and
   lifted again.
5. Save the result as a layered template; the next order swaps photo,
   name, and text only.
6. **QC before final render:**
   1. No empty/unfilled shape.
   2. Every reference element present.
   3. Grouped text: one font family, exactly the same size.
   4. Text may be partly covered only while it stays readable.
   5. Nothing transparent/faded that should be solid.
   6. Slanted text via skew, never rotate.
   7. Composite compared side-by-side with the reference, visually
      inspected before calling it done.

## Notes / limits

- Worth the overhead for complex, repeatable designs; for a simple
  one-off, skip the written plan but keep the QC.
- Layers fully hidden in the reference cannot be mapped; the plan is
  where that guess gets reviewed.

## Example

Proven on three graduation-banner templates (flat CMYK, layered RGB,
and flat streaming-style references), each rebuilt layer by layer and
passed through the QC checklist.
