# The audience: who sat where, and in what

What the crowd shows (`AColosseumCrowd::ClassFor`, `blender/crowd_real.py`, `ue/scripts/crowd_look.py`,
`tools/crowd_places.py`) and what it rests on. By the user's decision of 2026-12-16 the audience are real, solid
figures in natural colours, lit like the rest of the scene, no longer ghosts (the code keeps its "ghost" names and
key G; the old capsule ghosts still build with `CROWD_LOOK=0 ue/build.sh crowd`). Ancient sources are cited by author and passage, modern ones by author and year; none was
downloaded, and no text or image of them is in the repository.

## Seating by rank

The rule is Augustus's theatre law (the *lex Iulia theatralis*), which the amphitheatre followed: Suetonius,
*Augustus* 44, lists it: the front row for senators, soldiers apart from civilians, married commoners in rows of
their own, boys with their tutors, those in dark dress (*pullati*) kept to the upper part, women at the very top
except the Vestals. For the Colosseum itself the seats' inscriptions name places kept for senators by name on the
podium and for groups such as the *equites Romani*, the *praetextati* (boys), guests of the state and others
(CIL VI 32098-32248; Orlandi 2004). Calpurnius Siculus, *Eclogue* 7.23-29, has a countryman watching "among the
dingy crowd, by the women's seats", high up. Modern syntheses: Rawson 1987 (*Discrimina ordinum*), Edmondson 1996
(*Dynamic arenas*), Bomgardner 2000 (*The Story of the Roman Amphitheatre*), Coarelli and others 2001 (*The
Colosseum*).

| Part of the cavea | In the model (`blender/grid.py`) | Who | Class |
|---|---|---|---|
| Podium | the two rows of chairs, 4.0 and 4.3 m up | senators | 0 |
| Maenianum primum | tier 0, 20 rows | knights (9 in 10), other citizens in the toga | 1, 2 |
| Maenianum secundum imum | tier 1, 9 rows | citizens in the toga (6 in 10), men in the tunic, a few in dark cloaks | 2, 3, 4 |
| Maenianum secundum summum | tier 2, 7 rows | the poor: tunics and dark cloaks, a few togas | 3, 4, 2 |
| Maenianum summum in ligneis | tier 3, the wooden gallery | women (6 in 7), with a few men (slaves, attendants) | 5, 3, 4 |
| Roof of the gallery | tier 4 | standing room | 6 |

The shares within a tier are our choice; the sources give the order, not numbers.

## Dress

- **Toga.** Augustus required citizens to wear it at the games (Suetonius, *Augustus* 40.5) and the white-clad
  cavea became a commonplace (Martial 4.2: one spectator in a dark cloak among the white, until snow whitens him
  too; Martial 14.135 on cloaks worn over the toga in the amphitheatre in cold weather). The toga here is undyed
  wool, a shade below the marble and never pure white (only candidates whitened theirs): off-white, cream or
  grey-white by seat, each a little lighter or darker, and the tunic under it in another of the three. The
  toga of Hadrian's time (the *toga* of the imperial type, about 5 m long) is worn folded lengthwise: one end
  falls in front from the left shoulder to the feet, the cloth passes across the back and under the right arm,
  its full width hangs in front in a curve (the *sinus*), and the edge climbs across the chest back to the left
  shoulder (the *balteus*), where a pouch is pulled out over it (the *umbo*); the rest falls down the back. The
  left forearm is held forward under the fold; the right arm is free (Goette 1990, *Studien zu römischen
  Togadarstellungen*; Stone 1994, in Sebesta and Bonfante). Seated, the sinus lies across the lap and falls over
  the knees; the front end lies down the left shin.
- **Stripes.** Senators wore the tunic with the broad purple stripe (*latus clavus*) and red shoes (*calcei
  mullei* in strict use are patrician; the model gives red to all senators), knights the tunic with the narrow
  stripe (*angustus clavus*): Pliny, *Natural History* 33.29; Suetonius, *Augustus* 38. The stripes are the
  tunic's two *clavi*, one from each shoulder to the hem, front and back; under a seated man's toga only the part
  on the right breast and shoulder shows, and when he stands to cheer both show down the front. The
  purple-bordered toga (*praetexta*) of magistrates and boys is not shown.
- **Tunics and cloaks.** Plain men: a belted, sleeveless tunic to the knee in undyed, brown, dull red, ochre,
  grey-blue or green wool. The poor (*pullati*): the same under a dark round cloak (*paenula*), some with the
  hood up.
- **Women.** A long *stola* belted high, in saffron, rose, violet, sea green, sky blue or white, and a *palla*
  in another of them, over the head or on the shoulders; the hair parted and drawn back into a knot (the plain
  style that lasts through the period beside the tall court styles: Bartman 2001; Croom 2002, *Roman Clothing
  and Fashion*; Sebesta and Bonfante 1994, *The World of Roman Costume*). The figures have two styles: a low
  knot at the nape, and hair drawn back into one plait (a stand-in for the plait coiled at the back, which the
  free asset sets do not have); half the women wear the palla over the head.
- **Men's hair and beards.** Short, cropped hair combed forward, and from Hadrian's time on the full beard for
  many grown men (Hadrian is the first emperor shown bearded, and the fashion spread: Zanker 1995, *The Mask of
  Socrates*). Of the 26 male figures 17 are bearded: full beards, short trimmed ones and a few longer, untidy
  ones on the poor; the young are mostly clean-shaven. Three figures have short tight curls.
- **Shoes.** Closed leather shoes (*calcei*) with the toga, brown or black; pale soft leather for the rest.
- **Skin and hair.** Skin is toned per seat from fair to dark olive. Hair and beard take their colour per seat:
  black (26 %), dark brown (30 %), brown (20 %), light brown (9 %), grey (8 %), white (3 %), red-brown (4 %); the
  shares are our choice for a Mediterranean crowd of all ages, with no source behind the numbers.

## How they sit

The benches were continuous stone; places were given out as lengths of bench (the Arval brothers' record of
AD 80 lists theirs in feet, tier by tier: CIL VI 2059), so people sat unevenly. The user asked for this on 2026-12-16
("Audience too regurarly spaced, they should not be perfectly aligned, gaps are possible too").
`tools/crowd_places.py` writes it once per seat into `ue/Colosseum/Content/Data/crowd_places.bin`, so it is the
same every frame, at every quality level and for a seat's card and its near figure alike:

- **Groups.** Along each row those present are cut into groups of one (30 %), two (42 %) or three (28 %). The
  members draw up to 7.5 cm each towards the group's middle and turn 9 to 20 degrees towards one another.
- **Own shift.** Besides, everyone sits up to 3.5 cm either way along the row, up to 5 cm fore or aft on the step
  (15 cm in the standing room) and up to 7 degrees turned. Rows are worked out one by one, so the columns up
  the tiers are gone. Neighbours never sit closer than 0.33 m (the grid's pitch is 0.44 m); the seat at the end
  of a run, by a stair or an opening, only ever moves inwards.
- **Empty places.** 10 % of the places are empty (by tier, podium to roof: 7, 9, 12, 11, 13 %; the senators'
  chairs least): a slow noise along each row gives runs (711 runs of two to four, 18 longer) and a quick one
  single gaps (1,666), with more at the ends of a run, by the stairs. An empty place is empty at every quality
  level.
- **Mirror images.** Half of those not in a toga are their figure's mirror image (a toga lies over the left
  shoulder only).
- **Rising.** One spectator in five never rises to cheer (of the senators one in three); the others rise each at
  his own excitement and in his own time, into one of several cheers (one arm high, both arms, a raised fist,
  clapping).

`-ColosseumCrowdGrid` puts everyone back on the grid, for comparison.

## What is simplified

- The figures are a crowd, not portraits: since 2026-12-16 evening 36 figures made on the free MakeHuman
  figure set (`blender/crowd_mh_cast.py`, `blender/crowd_mh.py`; asset licences in `assets/crowd/mh/LICENSES.md`):
  three senators, six knights, five other men in the toga, six in the tunic, four cloaked (two hooded), ten
  women, two for the standing room. Each has its own face, body (thin to heavy, young to old; the women have
  women's bodies), hair and beard; each is seated and standing, varied per seat in the colour of dress, skin and
  hair, in size and (outside the toga) as mirror images. Near seats are given different figures, so a row seen
  from close by does not show the same face twice within 2 m.
- Each figure's dress is made for it: a tunic with its clavi, the stola, the palla and the paenula are dropped
  on the posed figure by cloth simulation, seated and standing apart. The toga is laid along the path above on
  each posed figure (seated and standing differ) and smoothed, not simulated: simulating the 5 m band through
  the self-collision of its layers tore and tangled it.
- The seats of the second and third tiers rise 0.54 m and those of the gallery 0.40 m, the figures are seated
  for 0.44 m: the engine draws each seated figure's lower legs out (or in) to the step under it, and lowers or
  raises a standing one by the difference.
- Children, soldiers, Vestals, foreign guests and the colleges with seats of their own are not shown.
