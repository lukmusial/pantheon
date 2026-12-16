# The fly-through film: shots, sound and Latin script (revision 2, 2026-12-15)

Video only: portrait 1080x1920, 30 fps, MP4 (H.264, AAC stereo), rendered offscreen from the game (bench mode, fixed
time step), with a sound track mixed from a cue sheet the same run writes. The bouts are seeded, so picture and
sound agree. Revision 2 (the user's notes on film 1): portrait; a much faster opening to the gate, banking into its
turns; eight gladiators in four pairs and no referee; the emperor seated in his box; the switch to today after a
pan of the whole building from the emperor's place.

## Shots (2 min 55 s)

Camera path: `tools/film_path.py` writes `tools/film/flythrough.txt`; `ue/film.sh <folder>` renders it (frames and
`cues.csv`: per frame the crowd's excitement, its wave, the counts of blows caught and landed, the camera's place).
Fields of view are chosen as vertical angles; the roll on the flights comes from the path's turn rate.

| # | Time (s) | Shot | Sound |
|---|---|---|---|
| 1 | 0-8 | A fast dive from the north-west, slowing as it nears the building | wind, the city far off |
| 2 | 8-14 | Banking right onto the north-west outer wall, low along it heading south past the statues | the crowd inside, rising |
| 3 | 14-23 | Banking left into the west gate and through the passage under the cavea | the crowd behind the walls, muffled |
| 4 | 23-35 | Out onto the sand, rising and turning, to settle behind the eight gladiators lined up before the box | the crowd opens up; the announcer (24 s) |
| 5 | 35-46 | Down to the line; swords up at 37.5 s; round its west end to face them | "Ave, Imperator, morituri te salutant" (38 s); the crowd answers |
| 6 | 46-62 | The pairs go to their places; round the lead pair (murmillo and thraex) before the box; a blow at 56 s | crowd follows the excitement; cries at blows |
| 7 | 62-74 | West to the net fighter and the secutor; the net is cast (66 s) | |
| 8 | 74-82 | High across the arena along its long axis, all four pairs below | |
| 9 | 82-86 | The hoplomachus and his murmillo at the east end; a blow at 83 s | |
| 10 | 86-98 | Up over the front rows of the north side and low over the ghost crowd, up the tiers | the crowd close, then spreading |
| 11 | 98-109 | Bank round and across the arena to the emperor's box; Hadrian face to face | |
| 12 | 109-116 | Round to his shoulder: the emperor's view of the lead pair; a blow at 113 s | the crowd erupts ("Habet!") |
| 13 | 116-131 | From his place the view pans the whole building, west end, north side, east end, and holds on the north cavea | the crowd |
| 14 | 131-135 | The switch to today (131.3 s), the camera still on the north cavea: the wave of mist | the crowd cut off, a breath of wind |
| 15 | 135-175 | The ruin today: up out of the cavea, a climbing orbit, ending on the standing north wall | wind, a far-off city, birds |

The emperor's box is put on the south side, by the passage named after Commodus; the north box held the
magistrates. Both placements are the usual reading, not a certainty. Four pairs fighting at once is not the usual
format (one pair at a time was the rule); it follows the user's request and the mosaics that show pairs side by
side (Zliten, Nennig). Moves, stances and timings: `reference/fighting.md`.

## Latin script (to be voiced; check before recording)

Announcer (praeco), as we come onto the sand:

> Audite, Quirites! Imperator Caesar Traianus Hadrianus Augustus munus vobis edit!
> Gladiatorum paria quattuor! Pugnabunt usque ad victoriam!
> Favete, cives, et spectate!

("Hear, citizens! The emperor Hadrian gives you this show! Four pairs of gladiators! They will fight to victory! Cheer them on, citizens, and watch!")

The gladiators to the emperor (the salute recorded by Suetonius, Claudius 21):

> Ave, Imperator, morituri te salutant!

Crowd calls during the bout (layered over the recorded crowd):

> Verbera! (strike!) — Iugula! (cut his throat!) — Habet, hoc habet! (he's hit!) — Mitte! (let him go!)

## Sound sources

- Voices: a paid AI voice service, approved per use (user's account). Male, strong, declamatory; the gladiators two voices in unison.
- Crowd and ambience: CC0 / CC BY recordings (Freesound or similar), credited in the film's end card.
- Mixed in code from the cue sheet: crowd bed gain follows the bout's excitement; one-shot reactions at each hit.
