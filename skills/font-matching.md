# Font matching with free candidates

## When to use

The reference uses a font you do not have (script titles, condensed
display type, serif quotes) and the reconstruction needs the closest
freely licensed substitute.

## Technique

1. Identify the style first: script vs sans vs serif, condensed vs
   normal width, weight, slant.
2. Download 2-3 freely licensed candidates in that style (SIL OFL
   fonts such as Montserrat, Oswald, Dancing Script, Playfair
   Display).
3. Render the same words in each candidate at the same size,
   side-by-side with a crop of the reference text.
4. Pick visually — letterforms, width, and slant — not by name.
5. Keep one family and exactly one size per text group; record the
   substitution honestly, since it will be close, not identical.
6. If the original font file becomes available later, drop it into
   `fonts/` and re-render; parametric text makes this a one-line
   change.

## Notes / limits

- Width is the usual failure: a normal-width font where the original
  is condensed forces smaller sizes and breaks the layout. Match
  width before details.
- Never redistribute a commercial font with a template or repo; use
  metric-compatible free substitutes (e.g. Liberation Sans for Arial).

## Example

Proven choosing a script title font from three OFL candidates rendered
against the reference crop; the casual bold script won over two
calligraphic ones, and a condensed sans replaced a too-wide default
for name blocks.
