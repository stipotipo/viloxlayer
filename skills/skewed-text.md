# Skewed text (never rotate)

## When to use

The reference shows slanted display text — titles or names leaning
upward — but the letters themselves still stand upright. Common in
graduation banners and sports-style posters.

## Technique

1. Render the text straight, as a normal parametric text layer.
2. Apply a vertical affine shear, not a rotation:
   `y' = y - tan(angle) * (x - x_left)`.
   The right side of the text rises; vertical letter stems stay
   vertical.
3. Measure the angle from the reference first (about 5 degrees in the
   case this was proven on) and apply the same angle to every line of
   the group, including any stroke-only copy above a photo.
4. Ribbon/banner text follows the ribbon's slant with the same shear.

## Notes / limits

- Rotating instead makes every letter lean; at a glance it looks
  "almost right" and is the first thing a designer spots as wrong.
- Shear widens the bounding box; keep the layer rect generous so
  nothing clips at export.

## Example

Proven on a graduation X-banner: title, name block, and ribbon text
sheared 5-5.3 degrees. Letters stand straight while the lines climb,
matching the reference exactly.
