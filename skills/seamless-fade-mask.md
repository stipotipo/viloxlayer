# Seamless fade mask (photo into background)

## When to use

A photo must melt into the background — e.g. models whose legs fade
out into black, so the subject does not need to be shown down to the
feet and text can sit over the fade.

## Technique

1. Give the photo layer a gradient alpha mask, opaque at the top,
   transparent at the bottom.
2. Use a **smoothstep curve** (zero slope at both ends). A power
   curve starts bending abruptly and leaves a visible kink line where
   the fade begins.
3. Make the fade range **long** — start it higher than feels
   necessary (e.g. just below the chin) so the transition is gradual.
4. Add **ordered dithering** (Bayer 8x8) to the alpha in the
   transition zone to break up gradient banding.
5. Verify numerically: sample strip luminance down the fade; it must
   fall gradually with no step or plateau. Then zoom-check visually.

## Notes / limits

- A short fade over a bright photo always shows its boundary; length
  is the fix, not a stronger curve.
- Text over the fade must stay readable (QC rule 4); darken the
  lower part of the fade if the title competes with the photo.

## Example

Proven on a streaming-style graduation banner: two models fade into
black, title text over the fade. First attempt showed a hard band;
smoothstep + longer range + dither removed it completely.
