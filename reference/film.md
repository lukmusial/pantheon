# The fly-through film: shots, sound and Latin script (draft, 2026-12-15)

Video only: 1920x1080, 30 fps, MP4 (H.264, AAC stereo), rendered offscreen from the game (bench mode, fixed time step),
with a sound track mixed from a cue sheet the same run writes. The bout is seeded, so picture and sound agree.

## Shots (3 min 48 s)

Camera path: `tools/film_path.py` writes `tools/film/flythrough.txt`; `ue/film.sh <folder>` renders it (frames and
`cues.csv`: per frame the crowd's excitement, its wave, the counts of blows caught and landed, the camera's place).

| # | Time (s) | Shot | Sound |
|---|---|---|---|
| 1 | 0-20 | High over the valley from the west, descending past the Colossus and the Meta Sudans | city murmur far off, wind |
| 2 | 20-45 | Along the outer wall of the north-west quarter, level with the statues of the second and third storeys | distant crowd inside, rising as we near |
| 3 | 45-60 | Down to the west axial gate (the Porta Triumphalis) and through the passage under the cavea | the crowd behind the walls, muffled |
| 4 | 60-75 | Out onto the sand: look round the cavea and the awning, ending on the pair before the emperor's box | the crowd opens up; the announcer (from about 62 s) |
| 5 | 75-95 | Hold on the gladiators facing the box; swords raised at 85.5 s | "Ave, Imperator, morituri te salutant" (86 s); the crowd answers |
| 6 | 95-131 | The bout starts (96 s); the camera circles the fighters and keeps with them; a blow lands at about 117 s | crowd follows the excitement curve; cries at blows |
| 7 | 131-149 | Up over the front rows of the north side and low over the ghost crowd, up the tiers | the crowd close, then spreading |
| 8 | 149-160 | Turn and fly across the arena to the emperor's box on the south side | |
| 9 | 160-176 | The emperor's view of the fight; a blow lands at about 166 s | the crowd erupts ("Habet!") |
| 10 | 176-179 | The switch to today, from the box: the wave of mist | the crowd cut off, a breath of wind |
| 11 | 179-228 | The ruin today: up out of the cavea, a slow climbing orbit, ending on the standing north wall | wind, a far-off city, birds |

The emperor's box is put on the south side, by the passage named after Commodus; the north box held the
magistrates. Both placements are the usual reading, not a certainty.

## Latin script (to be voiced; check before recording)

Announcer (praeco), as we come onto the sand:

> Audite, Quirites! Imperator Caesar Traianus Hadrianus Augustus munus vobis edit!
> Hic murmillo, illic thraex. Pugnabunt usque ad victoriam!
> Favete, cives, et spectate!

("Hear, citizens! The emperor Hadrian gives you this show! Here the murmillo, there the thraex. They will fight to victory! Cheer them on, citizens, and watch!")

The gladiators to the emperor (the salute recorded by Suetonius, Claudius 21):

> Ave, Imperator, morituri te salutant!

Crowd calls during the bout (layered over the recorded crowd):

> Verbera! (strike!) — Iugula! (cut his throat!) — Habet, hoc habet! (he's hit!) — Mitte! (let him go!)

## Sound sources

- Voices: a paid AI voice service, approved per use (user's account). Male, strong, declamatory; the gladiators two voices in unison.
- Crowd and ambience: CC0 / CC BY recordings (Freesound or similar), credited in the film's end card.
- Mixed in code from the cue sheet: crowd bed gain follows the bout's excitement; one-shot reactions at each hit.
