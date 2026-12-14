# ViloxLayer skills

Techniques that have been **tried and proven** on real designs.
ViloxLayer's reconstruction quality depends on the techniques it
knows — the more proven techniques collected here, the closer every
reconstruction gets. This folder is where they live, one file per
technique, so both humans and AI assistants can read them before
making a layer plan.

## Index

| Skill | What it solves |
|---|---|
| [Layer-plan reconstruction](layer-plan-reconstruction.md) | The core workflow: plan the stack, assign a technique per layer, rebuild from zero, QC |
| [Skewed text](skewed-text.md) | Slanted text whose letters still stand straight (skew, never rotate) |
| [Transparent text, 3 layers](transparent-text-3-layers.md) | Text outline visible over a photo that covers the text |
| [Seamless fade mask](seamless-fade-mask.md) | Photo melting into the background with no visible fade boundary |
| [Conic metallic ring](conic-metallic-ring.md) | Gold photo frames that match the reference |
| [Circle photo, outer ring](circle-photo-outer-ring.md) | Round portraits with a hairline ring floating outside the photo |
| [Pill-centered text](pill-centered-text.md) | Labels dead-center in pill shapes, one font, one size |
| [Arc text with glow](arc-text-glow.md) | Curved celebration text, arc direction measured, stroke + glow |
| [Color separation + Color Range](color-separation-trace.md) | Flat artwork to per-color vector layers, screen-print style |
| [Font matching](font-matching.md) | Closest freely licensed font, chosen by side-by-side render |

## Contribute a skill

Tried a technique that worked? Leave it here for the next person.

1. Copy [TEMPLATE.md](TEMPLATE.md) to `skills/<your-technique>.md`.
2. Fill in when to use it, the steps, limits, and a real example.
3. Add a row to the index above.
4. Open a pull request. The maintainer reviews before anything merges.

**The one rule:** only contribute techniques you have actually tried
yourself and proven on a real design — no theory, no untested ideas.
Do not include customer photos or stock assets you do not have the
rights to share; describe the example instead.
