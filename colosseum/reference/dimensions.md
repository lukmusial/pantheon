# Colosseum: reference dimensions

All values in metres. Compiled 2026-12-14. The grid in `blender/grid.py` takes its numbers from here.

## Confidence tags

- **[P]** published figure, read in a source this session.
- **[V]** survey points, read from the vector figure of a paper and scaled by us (see "Plan").
- **[D]** derived here from [P] or [V] values; the sum or reasoning is given.
- **[E]** estimate, no source found yet. Replace when one turns up.

Sources: **PA** = Platner & Ashby 1929, *Amphitheatrum Flavium* (LacusCurtius); **RT** = Rosin & Trucco,
*The Amphitheatre Construction Problem*, figure 7 (survey data from Migliari, Trevisan, Docci and Carlucci);
**N** = the-colosseum.net "numbers"; **C** = colosseo.it (the archaeological park); **W** = Wikipedia.
Files in `reference/papers/` (not committed).

## Plan

The walls are ellipses to within a few centimetres on the outer rings. `tools/survey_rings.py` reads the
points from RT's figure 7 and fits them. The figure has no scale, so it is scaled to PA's 188 m long axis.
Check: the short axis then comes out at 155.8 m, against 156 published, and the fit residuals agree with RT's
table 1 (0.038 against 0.036 on ring 1, 0.134 against 0.118 on ring 7). Three stray points on ring 3 are dropped.

| Ring | Semi-axes | Points | What it is taken to be |
|---|---|---|---|
| 1 | 94.00 x 77.90 | 60 | Outer wall, outside face. Points only where the wall stands [V] |
| 2 | 86.45 x 70.64 | 78 | Second wall, outside face [V] |
| 3 | 80.04 x 63.83 | 160 | Third wall (two points for each of 80 piers) [V] |
| 4 | 63.62 x 47.54 | 128 | Wall at the third corridor [V] |
| 5 | 49.81 x 33.81 | 75 | Wall at the innermost corridor [V] |
| 6 | 46.15 x 30.28 | 95 | Wall behind the podium [V] |
| 7 | 39.17 x 22.53 | 63 | Innermost wall, at the arena's edge [V] |

RT does not name the rings: the last column is our reading of the figure.

| Item | Value | Tag |
|---|---|---|
| Overall axes | 188 x 156 (PA, N); 189 x 156 (W) | [P] |
| Axis direction | long axis runs north-west to south-east | [P] PA |
| Outer piers | 2.40 wide, 2.70 deep | [P] PA |
| Outer arches | 4.20 wide | [P] PA, N |
| Gap, outer wall to second wall | 5.80 | [P] PA |
| Gap, second wall to third wall | 4.50 | [P] PA |
| Bays | 80; 76 numbered, 4 unnumbered on the axes | [P] PA |
| Paving round the building | 17.50 wide, edged by stone posts | [P] PA |
| Arena | 86 x 54 (PA); 83 x 48 (W); 76 x 44 (N); ring 7 gives 78.3 x 45.1 | conflict |

**Arena, decision.** The published figures probably measure different edges: ring 7 (78 x 45) lies near the
smallest and the podium wall would lie further out. The model uses 83 x 48 for the arena floor [P, W]. This
reading is ours and is not stated by any source.

**Corridor widths, decision.** Platner's gaps (5.80 and 4.50, after a 2.70 pier) put the second wall's face
8.50 m in and the third wall's about 15 m in. The surveyed rings 2 and 3 lie 7.3 to 7.5 m and 14.0 m in. The
model follows the survey: 7.40 and 14.00, which leaves corridors of 4.70 and 4.50 with a 2.10 m second wall.
What Platner's 5.80 was measured between is not known.

## Heights of the outer wall

| Item | Value | Tag |
|---|---|---|
| Total | 48.50 (PA, N) | [P] |
| Base | two steps | [P] PA |
| Storey 1: arch height / entablature | 7.05 / 2.35 | [P] PA |
| Storey 2: pedestal zone / arch / entablature | "the same height" as the entablature below (2.35) / 6.45 / 2.10 | [P] PA |
| Storey 3: pedestal zone / arch | 1.95 / 6.40 | [P] PA |
| Attic: pedestal zone | 2.10, a small window over every second arch | [P] PA |
| Wall between arch crown and entablature | 1.00 | [E] |
| Storey tops (cornices) | 10.40 / 22.30 / 33.65 / 48.50 | [D] sums of the rows above, with the [E] 1.00 and 2.00 for the third entablature |
| Attic windows | one between every second pair of pilasters | [P] PA |
| Mast brackets | three between each pair of pilasters, 240 in all | [P] PA; 240 also N |

## Seating

| Item | Value | Tag |
|---|---|---|
| Podium platform | about 4 above the arena (PA); seating starts 3.60 above (N) | [P] conflict; 4.0 used |
| Slope | 37 degrees | [P] N |
| Lower section | about 20 rows | [P] PA |
| Upper section | about 16 rows, split in two | [P] PA |
| Wall behind the upper section | rises 5 above the seating, doors and windows | [P] PA |
| Gallery on top | Corinthian colonnade (cipollino and granite), flat roof, wooden seats for women; standing room on the roof | [P] PA |
| Row depth | 0.72 (one secondary source, through a search summary) | [P] weak |
| Row height | 0.44 in the lower section, 0.54 above (the published 37 degrees at 0.72 deep) | [E] / [D] |
| Walkways between sections | 2.2, 1.8 and 3.4 wide; the wall above the first is 2.5 high with doorways | [E] |
| Gallery | 11 wooden rows, roof at 39.5 with standing room | [E] |
| Stairs | 1.0 wide at every second pier; 20 doorways to the first walkway | [E] |
| Width per person | 0.44 | [P] secondary source, through a search summary only |

## Below the arena

| Item | Value | Tag |
|---|---|---|
| Substructure walls | 5.50 to 6.08 high | [P] PA |
| Layout | some walls follow the curve, others run parallel to the long axis | [P] PA |
| Passages | underground, on the lines of both axes | [P] PA |

## What stands today

| Item | Value | Tag |
|---|---|---|
| Outer wall | arches XXIII to LIV (32 arches), on the north side | [P] PA; W agrees |
| Behind it | the part between that wall and the inner wall | [P] PA |
| Skeleton | "practically the whole" of the ring and radial walls between the inner wall and the arena | [P] PA |
| Lost | marble seats, lining and all decoration | [P] PA |
| South side | the two outer ring corridors are gone | [P] C |
| East buttress (Stern) | at the east end of the standing wall, arches XXIII and XXIV walled up; C says arch XVIII, the-colosseum.net says north-west, the photos show neither | read on aerial photos, see ruin_map.json |
| West buttress (Valadier) | 1826; west end of the standing wall, stepping down to the west entrance | read on photos, see ruin_map.json |

Ring 1's points show the same picture: a continuous run of piers on one side and a short separate group.

## Statues

156 statues of gods, heroes and demigods in the second and third storeys ([P] C). All 80 arches of
storey 3 and 76 of storey 2, without its four axial ones, would give 156; no source read so far explains the number. Sizes: not found.

## Still open

Seat row sizes, vault heights of the corridors, stairs, the exact storey tops (check against a measured
elevation), attic window sizes, the plan of the substructure, the awning's shape.
