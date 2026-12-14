# Circle photo with outer hairline ring

## When to use

Round portrait photos where the reference has a thin outline ring
floating outside the photo, separated by a gap — easy to miss, and
the circles look wrong without it.

## Technique

1. Measure radially from the reference, do not eyeball: photo radius,
   gap width, ring thickness, outer diameter.
   (Proven case: photo diameter 620, black gap, white ring about
   5 px thick, outer diameter 665.)
2. Build in order: photo clipped to its circle, gap (background
   shows through), hairline ring as a stroked ellipse layer on top.
3. Same center, same measurements for every circle in the design.

## Notes / limits

- The common mistake is enlarging the photo to the outer diameter and
  stroking its edge — that kills the gap and changes the framing.
- Verify with a radial pixel profile of your render vs the reference.

## Example

Proven on a streaming-style banner with two circular portraits; the
outer hairline ring was the detail that made the circles match.
