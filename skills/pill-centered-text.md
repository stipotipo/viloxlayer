# Text centered in a pill shape

## When to use

Names or labels sitting inside rounded pill/badge shapes, repeated in
a grid — every label must sit dead center and share one font size.

## Technique

1. Match the pill rectangle to the reference exactly (position and
   size per row/column).
2. Render the text with a center anchor on the pill's center point.
3. Correct for the descender space: all-caps text sits slightly high;
   nudge down by a few px (about 5 px at banner scale) so the glyphs
   center optically, not just mathematically.
4. One font family, one size for the whole group — never shrink a
   long name to fit; if it does not fit, the size for all is wrong.
5. Verify by measuring: text bounding-box center vs pill center
   should differ by at most about 1 px.

## Notes / limits

- Grouped text at mixed sizes is the fastest way to look amateur;
  this is QC rule 3.
- Check the longest name first when choosing the shared size.

## Example

Proven on an 8-name graduation banner: names centered in magenta
pills within 1 px, all one size.
