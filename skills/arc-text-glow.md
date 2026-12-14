# Arc text with stroke and glow

## When to use

Celebration text curved along an arc with a colored outline and
glow, e.g. a "CONGRADUATIONS" arc over a nav bar.

## Technique

1. **Check the arc direction from the reference before rendering.**
   Measure letter-center height at both ends and in the middle:
   middle lower than ends = arc curves downward (smile); middle
   higher = upward. Getting this backwards is the classic mistake.
2. Place each letter along the arc, rotated to the local tangent.
3. Add a stroke in the accent color, then a blurred copy of the
   stroked text underneath as the glow.
4. Verify measured end/middle heights of your render against the
   reference.

## Notes / limits

- Letter spacing widens on the outside of the arc; compensate
  slightly so the word does not look stretched.
- Glow blur radius scales with canvas size; tune at final size, not
  on the preview.

## Example

Proven on a streaming-style banner: red-stroke arc text with glow,
arc direction corrected after measuring the reference (middle about
80 px lower than the ends).
