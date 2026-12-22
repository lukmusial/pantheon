# How spectators and visitors move (the access round of December 2026)

What each way in and up is based on. Sources in sources.md ("How spectators and visitors moved"). **Estimate**
marks what the sources do not give and the model chooses. Bays are numbered as in blender/grid.py (80, counter-
clockwise from the east entrance; 0 east, 20 north, 40 west, 60 south).

## Why the visitor stopped at the seats (both states)
The seats, aisles, podium and the temple's crepis have their step edges bevelled at 45 degrees (blender/kit.py). The
visitor's movement walks on floors up to 44.8 degrees; stepping up, it sweeps down onto the next step, lands on the
bevel first and refuses the step. So the visitor could walk down the aisles from a walkway but not up them, nor up
from the podium or a walkway onto the first row, nor onto the temple's crepis (walk test "route", December 2026:
1 of 6 aisle and doorway routes walked). The reach flood counted these places as reached, because its floor check
falls back to a ray under the middle. Now each bevelled part people step on has an unbevelled twin that Unreal
uses as its collision (kit.FLAT_COLLISION, build_scene.py); the bevel is still what is seen.

## 130 AD

### Onto the seats (blender/access.py, grid.PODIUM_STAIRS, IMA_STAIRS, MEDIA_STAIRS, grid.slots)
Bomgardner (2021, after Golvin 1988) counts the stairways of every maenianum. The model now follows his counts and
the corridors he names:

- **Podium**: twelve stairs from the innermost ground-floor corridor, two groups of six about the east and west
  gates (Bomgardner). Bays 75, 77, 79, 1, 3, 5 and 35 to 45 odd. **Estimate**: each is a straight flight of 22 steps
  rising inwards up the radial passage under the first maenianum, through a taller, narrower opening in the
  innermost ring wall and over the innermost corridor (which stays passable under it, 2 m clear), onto the back
  of the podium; rows 0-3 of the first maenianum are left open over it, 1.3 m wide (the stair then passes under row 4 with 1.8 m clear).
- **First maenianum, lower part**: sixteen stairs from the middle ground-floor corridor through vomitoria,
  symmetric about both axes, every fourth bay (Bomgardner). Bays 6, 10, 14, 18, 22, 26, 30, 34 and their mirror
  images (46 to 74). **Estimate**: a straight flight of 31 steps up the radial passage onto row 3, through a mouth
  cut through rows 4-7, 1.3 m wide.
- **First maenianum, upper part**: unchanged: the 20 doorways from the second floor onto the first walkway
  (grid.DOORS), Bomgardner's "20 short stairways from the inner ambulacrum".
- **Second maenianum**: sixteen vomitoria onto the walkway at its top (Bomgardner). Bays 4, 8, 12, 16, 24, 28, 32,
  36 and their mirror images. **Estimate**: in the radial room of the second floor, a flight of 42 steps out from
  under the first walkway's wall to a landing by the third wall at the walkway's height (20.08 m), then a level
  passage back in beside it, through a mouth cut through rows 0-4 of the third maenianum, onto the second walkway.
  Bomgardner's intermediate gallery (+19.5 m) is not modelled as a gallery: the landing stands in for it.
- **Third maenianum**: unchanged: the doorways in the third wall at the even bays onto the third walkway, and the
  aisles.
- **Top gallery**: sixteen stairs from the third storey's inner corridor (Bomgardner: sixteen to the attic gallery),
  at bays 3, 7, 13, 17, 23, 27, 33, 37 and their mirror images; before, four. The 24 stairs on up to the top
  gallery and its own corridor are not modelled (the model's gallery has one level). **Estimate**: their places.
- **Colonnade roof** (user, 2026-12-22: "the highest viewing platform seems to have no access"): the roof over the
  top gallery's colonnade (z 39.50, from d 37.05 to the attic's inner face at d 50.60) is where the sailors of the
  Misenum fleet worked the velarium (Platner 1929 reconstructs the top portico with a roof reaching the outer wall;
  https://en.wikipedia.org/wiki/Velarium, https://penelope.uchicago.edu/encyclopaedia_romana/romanurbs/colosseum.html,
  https://digi.ub.uni-heidelberg.de/diglit/platner1929/0040). No source names the way up, so it is an **estimate**:
  four timber stairs (access.roof_stair, bays 9, 31, 49 and 71) from the gallery's top walkway (33.80), along the
  attic wall, two flights of 15 risers with a landing at 36.65, up through a railed opening in the roof. The ruin has
  no gallery and no roof there; nothing is opened in it.
- Seats over the new mouths are left empty in the crowd (tools/crowd_places.py over_slots: 960 places, 843 of
  them newly empty).
- Cressets at the foot of each new stair (torches kind "stair"), as at the existing stairwells. **Estimate**.

### The stairwells' separator walls (blender/parts.flights)
The wall between the two flights of each stairwell now rises with the upper flight's treads instead of to the
second floor's ceiling. On it a marble parapet with a coping, 0.87 m above the nosings: colosseo.it ("Barriers and
balustrades") holds white marble barriers and balustrades from Rosa's excavations, used as parapets and handrails.
Their height and profile here are an **estimate**. In the ruin the same wall carries a plain steel rail (two tubes,
0.5 and 1.0 m), as modern handrails on the site; **estimate**.

### The hypogeum
Platner: the substructures were reached by subterranean passages on the lines of both axes; Parker: two newel
stairs (cochleae) led from the substructures to the arena's level at the south-east end of the great central
passage. The model keeps its existing way in (a timber stair from the cellar floor up to a hatch at the arena's
north edge), which is an **estimate** and not one of these; the cochleae and the axial galleries are not modelled
(see "Left open" below).

### The Temple of Venus and Roma
- OL (via temple_venus_roma.py) gives two double flights at the north-east and south-east corners of the platform.
  The porticoes' end walls closed the way from their top landings into the precinct; the model now stops both
  porticoes' east ends 1.5 m short of the east parapet (their last end wall stands inside the last bay, under the
  entablature's end), with a step up onto and down off the porticoes' raised floor, and the parapet 0.5 m higher
  beside it. How the stairs met the porticoes is not in the sources: **estimate**.
- The cella doors stand closed in their doorways (user, 2026-12-22; from 2026-12-22 02:17 to then they stood open and
  both cellae could be entered). The visitor reaches the corner stairs, the platform, the porticoes and the pronaos
  in front of each door.

## Today (the ruin)

- **Hypogeum**: today visits start on the modern stage over the arena's east end and walk the central corridor and
  the outer rim (tour reports; Turismo Roma: a 170 m walkway). The model's steel stair from the cellar floor up to
  the edge passage beside the stage is kept; it stands for that way in.
- **Temple of Venus and Roma**: the platform is open daily as part of the Forum-Palatine entrance (History Hit). The
  modern stair on the east face ended at its foot on the lawn, with the piazza's cobbles some 20 m away, and at its
  top the gravel walk on the platform met the edge 4-7 m north of the stair's landing. Now a gravel path runs from
  the foot to the piazza and the walk on the platform starts at the landing (temple_venus_roma.grounds); both lines
  are **estimates**. The cellae are not enterable today (Roma's in the convent and the Antiquarium Forense, Venus's
  a closed garden): the walk ends on the temple's grassed footprint.

## Left open
- The cochleae from the hypogeum to the arena and the axial galleries (towards the Ludus Magnus in the east, the
  Caelian passage near the south entrance, the Passage of Commodus opened to visitors in October 2025): not
  modelled. The past and the ruin each keep one walkable stair down.
- Bomgardner's intermediate gallery of the second floor and the 24 stairs to the top gallery.

## Checked (Mac, 2026-12-22)
Walk tests 70 pass, 0 fail; the 12 routes all walked (podium, lower-first and media vomitoria, up and down the aisles
of every maenianum, a row, the doorway onto walk 1, the temple's corner stair and cella in 130 AD, the ruin temple's
east stair); 13 of 13 targets of 130 AD reached; no leaks in either state; the invader tour 22 of 22; the facing check
passes on both maps. The flood of the shared walk test still misses the ruin temple's top (1 of 3 ruin targets), which
the route walks: the flood's step test rejects the 0.29 m steps there; the shared code is unchanged.

## Checked again (flick37, Mac, 2026-12-22)
The temple's cella doors are shut again (the user, 2026-12-22); the walk ends in the pronaos (target and route
temple_pronaos_venus). The colonnade roof's stair: route roof_stair_bay9 walks all 11 points up to the roof; the reach
flood's 50 cm grid cannot climb its narrow flight, which runs diagonal to the grid, so walk_routes.txt adds a flood
start on the roof ("start" lines, ColosseumWalkTests), and the four roof targets (bays 9, 31, 49, 71) show the ring is
one walkable piece. Walk tests 131 pass, 0 fail, 2 of the 50 random places on the roof; leak 0 of 800 seeds; facing check passes in both
states (on the new reach with the roof, only the awning's sheets, which the check ignores: seen from below); invader tour 22 of 22.
