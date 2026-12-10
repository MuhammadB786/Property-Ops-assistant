# Corbel redesign (round 2)

The product is renamed from Fuze to **Corbel**. A corbel is the stone bracket that steps out of a wall and holds the weight above it. The logo is that stepped profile.

## Why round 2
The first redesign was judged too "beginner" for a CEO demo. Mustafa's design plugins were the reference: unslop, impeccable, taste-skill, Emil Kowalski's skills, ponytail, egm and graphify. They flagged three things as the template tells: green on every surface, italic serif in the interface, and too many weights.

## Direction
- **Chrome stays quiet.** Graphite neutrals for every surface (light `#f4f4f2` / `#ffffff`, dark `#0d0e0f` / `#141517`). There is one brass accent (`#855a10` light, `#e2b65d` dark). It marks only citations, the pending count and selection.
- **One rich moment.** The source page sheet. Each answer shows the page it was quoted from, set like a printed page: a running head, a serif section heading, the passage with the quoted lines marked, and the version line. Newsreader serif appears only inside these sheets. That covers the Ask sources, the "why this is urgent" rule on work orders, and the sign-in preview.
- **Type.** Inter Tight in two weights, 400 and 500. Sentence case throughout. Tabular numbers in tables, times and counts.
- **Layout.** A neutral sidebar. Content sits in an inset panel with a 14 px radius. Every page has a compact title bar. Work orders are now a list plus a detail view, with the actions on a sticky bar.
- **Motion.** `cubic-bezier(0.23, 1, 0.32, 1)`, 150 to 250 ms. Buttons scale to 0.97 when pressed. All motion is cut when reduced motion is on.
- **Bans kept.** No side stripes on rounded boxes, no eyebrow labels, no gradient text, no emoji icons, no greeting headlines.

## Unchanged
Every API call, URL, RLS rule and feature stays the same. The static export still builds for Vercel.
