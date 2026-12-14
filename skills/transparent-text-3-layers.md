# Transparent-looking text over a photo (3 layers)

## When to use

Big text passes behind a person, yet its outline stays visible over
the body — the text looks transparent where the photo covers it.

## Technique

Build three layers, bottom to top:

1. **Text layer, full opacity** — the complete text.
2. **Model photo layer** — the transparent-PNG subject, covering the
   middle of the text.
3. **Copy of layer 1, fill opacity 0, thin stroke added** — only the
   stroke at the edge of the letters shows over the photo.

The copy must be an exact duplicate (same font, size, position,
shear) so the stroke registers perfectly with the filled text below.

## Notes / limits

- Keep the stroke thin (a few px at banner scale); a heavy stroke
  reads as an outline font instead of transparency.
- If the photo ends above the text block, the stroke layer is nearly
  invisible — that matches the reference too; keep it anyway so the
  template stays correct when the photo changes.

## Example

Proven on a graduation X-banner name block: solid name below the
graduate photo, stroke-only copy above it. Swapping the photo keeps
the effect with no rework.
