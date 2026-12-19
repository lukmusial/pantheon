<!-- Research for the arena's gladiators (ue/Colosseum/Source/Colosseum/ColosseumArena.cpp), 2026-12-15. Estimates are marked (est.). -->

# Gladiatorial fight moves for procedural animation (Colosseum, about AD 130)

## How to read this report

The written and artistic sources say what each type carried, who fought whom, where blows landed and how a bout ended. They give almost no measured timings. Sports science on fencing and kendo is the closest measured analogue for how fast a thrust is. **Any figure marked "(est.)" is my own estimate for animation, not a source value.** Where I only saw a search-result summary of a page rather than reading it, I say so.

Two points matter for the scene setup:

- **Body size.** The Ephesus gladiators had a mean male height of 168 cm (SD 5 cm), so the 170 cm rig is right ([Kanz & Grossschmidt 2006, abstract via Europe PMC](https://europepmc.org/article/MED/16289900); [DOI](https://doi.org/10.1016/j.forsciint.2005.10.010)).
- **Four pairs at once.** Normal practice was one pair at a time through the afternoon. Dunkle gives 12–13 matches of 10–15 minutes each (Dunkle, *Gladiators: Violence and Spectacle in Ancient Rome*, 2008, p. 129, [PDF](https://x-legio.com/file/11/Gladiators%20Violence%20and%20Spectacle%20in%20Ancient%20Rome%20-%20Roger%20Dunkle.pdf)). Group fights (*gregatim*) did happen, for example five *retiarii tunicati* against five *secutores* under Caligula (Suetonius, via Dunkle pp. 110–111). The Zliten and Nennig mosaics show several pairs side by side, so four simultaneous pairs is defensible artistically, but it was not the standard format.

---

## 1. The types: equipment, guard, attacks and defences

### General principles from experimental work (Junkelmann)

Marcus Junkelmann's reconstruction chapters in *Gladiators and Caesars* (Köhne & Ewigleben, eds., 2000) are summarised in a [review in the Journal of Western Martial Art](https://ejmas.com/jwma/articles/2004/jwmaart_eiland_1104.htm). These principles apply to every shield-carrying type:

- **Blades rarely met.** "The swords were so short that blades can have crossed only in exceptional cases" (p. 67). Do not animate sword-on-sword parries; parries are made with the shield.
- **The shield was the main tool for attack and defence.** "A man would attack and defend principally with his shield." It was used to impede the opponent, push him back and lure him. The sword was kept behind the shield for surprise thrusts, and he describes "striking horizontally with the lower edge of the shield" (p. 67).
- **Armour covered the limbs, not the body.** The design principle was "protecting the extremities while leaving the body core exposed." The head was covered by the helmet, the right arm by padding and the left by the shield. Legs were armoured when the shield was small.
  - Effect on fighting: stray hits were less likely to end a bout early, which encouraged more aggressive fighting.
  - Effect on targets: the intended targets were the bare torso and the gaps at the shield edges.
- **The sword-arm padding (*manica*) was for collisions.** It mainly cushioned impacts against one's own or the opponent's shield, not blows.
- **Helmets** found at Pompeii average about 4 kg, in bronze 1–3 mm thick. Grille visors "would have afforded protection while remaining easy to see and breathe through."

Further evidence:

- **Training** used a 6-foot post (*palus*, about 1.75 m). Recruits attacked "now… his opponent's face, now threatening his sides, sometimes striving to cut his knees and legs," springing forward and drawing back without exposing themselves (Vegetius, quoted by Dunkle p. 41).
- **The Carnuntum gladiator school** had a circular training arena about 19 m across. A central foundation may have held a *palus* "used for exercising blows with the sword and body slams with the shield" ([Scientific American](https://www.scientificamerican.com/article/gladiator-school-dating-to-2nd-century-ad-discovered-in-austria/)).
- **Feints were expected.** Quintilian compares a skilled orator to a gladiator who does not use simple straight thrusts but feints and varies his attack (Carter 2006, p. 105, [PDF](https://gwern.net/doc/history/2006-carter.pdf)).
- **Handedness.** In a right-hander against right-hander bout, each man's sword faces the other's shield. To reach the open right side, a right-hander attacks "with his right arm moving across his body" (Coleman, via Dunkle p. 101). Left-handers (*scaeva*) were rare and prized enough to be named on tombstones, and Commodus fought as a left-handed secutor (Carter p. 105 n. 27).
- **Bodies were not "fit" in the modern sense.** Ephesus researchers argue the gladiators kept subcutaneous fat, which cushioned shallow cuts. Such wounds "look more spectacular" but let a man fight on (Grossschmidt, via [Archaeology 2008](https://archive.archaeology.org/0811/abstracts/gladiator.html)).

### Equipment that affects movement

| Type | Shield | Weapon | Armour | Helmet and vision | Total load |
|---|---|---|---|---|---|
| **Murmillo** | Tall curved rectangular *scutum*, about 100–105 cm high ([Collegium Gladiatorium, citing Junkelmann](https://gladiator.hu/en/fegyvernemek/murmillo.html)); covers "almost his whole body from neck to feet" (Dunkle p. 104). Weight unclear (see note 1); use 6–8 kg (est.) | *Gladius* (see note 2 on length) | *Manica* on right arm; short greave on left shin; padded leg wrappings ([Wikipedia list, Junkelmann 2000 pp. 48–51](https://en.wikipedia.org/wiki/List_of_Roman_gladiator_types)) | Broad-brimmed helmet, tall angular crest, grille visor; a murmillo-type helmet weighs "almost eight pounds" (about 3.6 kg; [Encyclopaedia Romana](https://penelope.uchicago.edu/encyclopaedia_Romana/gladiators/murmillohelmet.html), seen in search summary); restricted peripheral view | 15–20 kg: about 20 kg per Brice Lopez ([National Geographic](https://www.nationalgeographic.com/magazine/article/two-gladiators-enter-only-one-leaves-alive-right-think-again-feature)); 15–18 kg in popular sources |
| **Thraex** | Small *parmula*, about 60 × 65 cm ([Wikipedia: Thraex](https://en.wikipedia.org/wiki/Thraex)), about half the size of the scutum (Dunkle p. 106); about 3 kg (Junkelmann's 6.5 lb, Dunkle p. 102) | Curved *sica*, about 34 cm (Wikipedia list, Junkelmann 2000 pp. 51–57), "elbow-shaped" (Dunkle p. 104) | *Manica* on right arm; two high greaves over quilted leggings that run up the thighs to the hips (Dunkle p. 104) | Broad-brimmed helmet with griffin crest and grille visor | 13–18 kg (est.) |
| **Hoplomachus** | Very small, round, strongly convex bronze shield, about 4 lb (1.8 kg) (Dunkle p. 127); 40–50 cm across (popular source, est.) | Medium-length light thrusting spear ([de.wikipedia](https://de.wikipedia.org/wiki/Hoplomachus)); use 180–200 cm (est.). Dagger or short sword held **in the shield hand** ([Encyclopaedia Romana](https://penelope.uchicago.edu/~grout/encyclopaedia_Romana/gladiators/hoplomachus.html)) | *Manica* on right arm; two greaves to mid-thigh over quilted leggings ([Wikipedia](https://en.wikipedia.org/wiki/Hoplomachus)) | Thraex-like brimmed helmet with plume and side feathers, no griffin | 13–18 kg (est.) |
| **Retiarius** | None. Shoulder guard (*galerus*) on left shoulder: 30–35 cm, 1.1–1.2 kg, projecting 12–13 cm "beyond the shoulder blade" (Junkelmann 59, Zoll 118, via [Wikipedia: Retiarius](https://en.wikipedia.org/wiki/Retiarius)) | Round net about 3 m across, lead weights on the edge, rope tied to the wrist (Junkelmann 59). Trident about as tall as a man (Auguet 57; Junkelmann 59); a bronze trident from Ephesus harbour has 21.6 cm prongs. Dagger | *Manica* on the **left** arm; loincloth and belt; barefoot | None: full vision and hearing | 7–8 kg, the lightest type (Junkelmann 60) |
| **Secutor** | Same scutum as the murmillo | *Gladius* | As murmillo: *manica* right arm, greave left leg ([Dunkle p. 112](https://x-legio.com/file/11/Gladiators%20Violence%20and%20Spectacle%20in%20Ancient%20Rome%20-%20Roger%20Dunkle.pdf)) | Smooth egg-shaped helmet with small fin crest and two tiny eye holes (diameter not found; use about 3 cm, est.). Narrow field of view, poor hearing, little air: "could quickly tire out the secutor in any pursuit" (Dunkle pp. 112–113; [Encyclopaedia Romana](https://penelope.uchicago.edu/encyclopaedia_Romana/gladiators/secutorhelmet.html)) | As murmillo |
| **Provocator** | Concave rectangular scutum; in a 3rd-century relief "smaller and curved, reinforced with ribs" ([Encyclopaedia Romana](https://penelope.uchicago.edu/encyclopaedia_romana/gladiators/provocator.html)) | Straight *gladius* | Breastplate (*cardiophylax*) over the upper chest, the only type with chest armour (rectangular earlier, crescent-shaped later); greave on left leg to just above the knee; *manica* on right arm (Dunkle p. 101; Wikipedia list, Junkelmann pp. 37, 57–59) | Visored helmet with no brim or crest, neck guard, a feather each side | As murmillo |

**Notes on the table**

1. **Scutum weight.** Dunkle (p. 102) reports Junkelmann's murmillo shield as "between 35 and 39 pounds" (16–18 kg). That is almost certainly the whole kit misread as the shield. Replica legionary scuta weigh 4–5 kg; Book and Sword argues 6–7 kg for a heavy one ([bookandsword.com](https://www.bookandsword.com/?p=13741), seen in search summary only).
2. **Gladius length.** The 64–81 cm in Wikipedia is the military gladius. Gladiator swords were shorter: National Geographic says "roughly a foot long", and Junkelmann's no-crossing remark points the same way. For animation, use a 35–45 cm blade and 50–55 cm overall (est.).
3. **Provocator breastplate in AD 130.** Whether it was rectangular or crescent-shaped at that date is uncertain.

### Guard stances (reconstruction-based; all heights are estimates for a 170 cm figure)

No source I could read gives measured guard angles. These come from the iconography, Junkelmann's principles above, and standard sport anthropometry: standing hip joint about 88 cm, shoulder about 140 cm, eye about 158 cm, knee about 47 cm.

| Type | Feet | Knees and pelvis | Torso | Shield | Weapon |
|---|---|---|---|---|---|
| Murmillo / secutor | Left foot forward; 60–65 cm apart along the line to the opponent, 20 cm apart sideways; rear toes turned out 45° | Front knee 35°, rear 30°; pelvis at 78 cm (secutor 76 cm, deeper) | Leaning forward 15–20°; left shoulder turned forward 30° | Rim just under the eye line (top at 143–145 cm, bottom at about 43 cm), 30–40 cm in front of the chest, top tilted forward 5°; left elbow at 90° | Right hand at the right hip (about 98 cm), elbow 95°, blade level and pointing forward, hidden behind the shield's right edge |
| Thraex | Left forward; 55–65 cm apart | Front 40°, rear 35°; pelvis at 76 cm (lowest; greaved legs can be left exposed) | Leaning 15°; left shoulder forward 20° | Parmula covering chin to groin (top 145 cm, bottom 80 cm), centred about 35 cm forward | Sica hand at about 108 cm beside the shield's right edge, blade forward and 20° up, curve pointing at the opponent |
| Hoplomachus | Left forward; 60–70 cm apart | Front 30°, rear 25°; pelvis at 80 cm | Leaning 10°; left shoulder forward 35° (spear line) | Small shield centred at about 120 cm, 30 cm forward; dagger point forward beside the shield grip | **Low guard:** right hand under the shaft at the hip (about 100 cm), gripped 65 cm from the butt, shaft 5° below level, point at about 95 cm. **High guard:** right hand over the shaft at 150 cm, point angled down 10° |
| Retiarius | Left (*galerus*) side forward; 50–60 cm apart; on the balls of the feet | 20–25°; pelvis at 84 cm (most upright, most mobile) | Leaning 5–10°; left shoulder forward 45° | None; the *galerus* protects the left neck and head | **With net:** trident and dagger in the left hand, prongs down (Junkelmann 59–60); net gathered in the right hand low behind the right hip. **Without net:** trident in both hands, left hand forward near the prongs, right hand at the butt (Auguet 57; Junkelmann 60) |
| Provocator | As murmillo | Front 30°, rear 25°; pelvis at 80 cm (a little higher, since the chest is armoured) | Left shoulder forward 20° (squarer) | Top at about 140 cm | Sword point showing past the shield's right edge at chest height (about 110 cm) |

### Typical attacks and defences by type

**Murmillo**
- **Attack:** presses behind the scutum and thrusts from behind it at the bare torso.
- **Attack:** strikes over the shield at the neck and back. On the Zliten mosaic his "attack on the back of [the thraex's] neck" forces the thraex to raise his shield (Dunkle p. 104).
- **Attack:** strikes with the shield itself, including the lower edge (Junkelmann).
- **Defence:** the scutum absorbs. The common popular claim that he "absorbed the slashing attacks until the Thraex tired" is interpretation, not evidence.
- **Footwork:** short step-and-slide steps forward.

**Thraex**
- **Character:** mobile and aggressive; Artemidorus says the Thracian "employs the advancing technique" ([Encyclopaedia Romana](https://penelope.uchicago.edu/encyclopaedia_romana/gladiators/thraex.html)).
- **Attack around the shield:** the sica "could thrust behind his opponent's shield" ([Carnuntum](https://www.carnuntum.at/en/magazine/morituri-te-salutant-gladiatorenkampfe-im-antiken-carnuntum/1259)).
- **Attack behind the knee:** in Lucian's *Toxaris* the hero is "cut behind the knee by a curved sword" by a thraex (Dunkle p. 130).
- **Rising attack from below:** on the Zliten mosaic the thraex, shield raised, delivers "with an upward movement a serious puncture wound just below his opponent's right buttock… that would not have been possible with the straight gladius" (Dunkle p. 104).
- **Defence:** raises the parmula high and relies on the greaves for the legs.

**Hoplomachus**
- **Attack:** spear thrusts from out of sword range. The spear gave him an advantage against the thraex's short sword, but his tiny shield was a weakness (Dunkle p. 101).
- **Attack with the shield:** the shield was "used as much as a weapon as for defense" (Wikipedia).
- **Close range:** dagger from the shield hand.
- **Defence:** retreats to keep range; the high greaves protect the legs.

**Retiarius**
- **Net cast:** thrown underarm with the right hand (Junkelmann 59–60). On a hit he tightens the rope to unbalance the opponent (Auguet 57, 72); on a miss he hauls it back by the rope (Grant 60; Wisdom 62). He can also whip the net at the eyes or legs or snag a sword or shield (Wikipedia, citing Baker, Wisdom, Auguet).
- **Trident:** two-handed jabs at the legs or the helmet eye holes. He parries with the shaft and strikes with either end, and parries sword strikes with the prongs to try to disarm (Auguet 57; Junkelmann 60–61).
- **Tactics:** keeps distance, uses speed and evasion, and jabs at the shield to wear the secutor down (Junkelmann 51, 60–61; Baker 55, 189).
- **Dagger:** a last resort and for close work; in the Zliten scene he is down to the dagger.
- **Defence:** footwork only, plus the *galerus*.

**Secutor**
- **Pursues and closes under the trident:** his heavy kit made him prone to exhaustion, so he needed to end the fight quickly ([Wikipedia: Secutor](https://en.wikipedia.org/wiki/Secutor); Dunkle p. 113).
- **Defence:** shield and smooth helmet; nothing for a net or prongs to catch on.

**Provocator**
- **Character:** fought only other provocatores. It is a legionary-like, shield-to-shield fight.
- **Exposed target:** with the chest armoured, the targets are the flanks, armpit, neck, shoulders and thighs.
- **Close-range example:** on a related Berlin relief (possibly from Ephesus), a murmillo who has lost his shield is "slipping his blade under his opponent's armpit" ([Encyclopaedia Romana](https://penelope.uchicago.edu/encyclopaedia_romana/gladiators/provocator.html)). This is a good close-range finish for any sword type.

---

## 2. How each pair fights

**Murmillo against thraex** (the "scutarii against parmularii" pairing; Martial says the thraex rarely won; Dunkle p. 106)
- **Matchup:** a big shield against a small shield with armoured legs.
- **Murmillo's plan:** advance steadily, use the scutum to cramp the thraex's sword arm, and thrust round the shield edge or strike over the rim at the thraex's neck and back when he ducks.
- **Thraex's plan:**
  - Circle toward the murmillo's shield side (away from the sword).
  - Get his curved blade round the scutum edge to the back of the leading knee, thigh or flank.
  - When forced to cover high, counter low and upward (the Zliten sequence).
- **Ranges (est.):** 140–180 cm between pelvises at rest; 90–120 cm during exchanges; shields touching at 70–80 cm.
- **Tempo (est.):** the thraex attacks more often (one action every 2–3 s in an exchange) with quick double steps forward. The murmillo makes fewer, heavier actions and holds shield-to-shield binds of 0.5–1.5 s.

**Retiarius against secutor** (the most popular pairing by the mid-1st century AD; Dunkle pp. 108, 113)
- **Fighting at range:**
  - The retiarius stays outside sword range, circles, and jabs high at the eye holes and helmet, low at the leading knee and shin, and repeatedly at the shield to tire him.
  - He casts the net early, when the secutor is committed or cornered.
  - If the net hits, he tightens it and jabs low. On the Madrid mosaic Kalendio, having netted Astyanax, aims his trident at Astyanax's knee (Dunkle p. 109).
  - If it misses, he hauls it in or abandons it.
- **Secutor's plan:** a tight shield guard, steady pressing, then sudden rushes to get inside the trident's reach, where the retiarius has only the dagger.
- **Running away:** Juvenal's Gracchus flees after missing his throw (via [Encyclopaedia Romana](https://penelope.uchicago.edu/encyclopaedia_romana/gladiators/retiarius.html)). Epitaphs praise retiarii called "Rapidus" and "nimble" (Dunkle p. 109).
- **Ranges (est.):** 300–500 cm at rest; 200–240 cm for trident jabs; the secutor wants under 120 cm.
- **Tempo (est.):** the most separations of any pair, with chases of 3–8 m. The secutor tires visibly over the bout; the retiarius much less (Wikipedia "Gladiator": lightly armed fighters tired less quickly).

**Hoplomachus against murmillo**
- **Hoplomachus's plan:** keep the murmillo at spear range, thrust over the rim at the visor and shoulder and under it at the leading shin and foot, feint high and go low, and stop-thrust into the murmillo's advance.
- **Murmillo's plan:** stalk forward behind the scutum, deflect the spear off the shield face or rim, and close.
- **When the murmillo gets inside:** the spear is useless and the hoplomachus must back off or fight with shield and dagger.
- **Reconstruction example:** in an Acta session at Arles, "the murmillo knocked the hoplomachus's spear away after it was caught under his arm," leaving him with dagger and shield; that bout was a tie ([Arles report](https://projects.ieimedia.com/2025arles/the-gladiators-of-arles-research-their-art/)).
- **Zliten outcome:** the murmillo has thrown down his shield, is bleeding, and raises a finger to surrender (Dunkle p. 131, Fig. 23).
- **Ranges (est.):** 220–280 cm at rest; spear thrusts at 190–220 cm; sword range under 130 cm.
- **Tempo (est.):** cycles of "murmillo closes, hoplomachus thrusts and retreats" lasting 4–8 s each.

**Provocator against provocator**
- **Character:** symmetrical, close and grinding: shields pressed together, shoving, thrusts across the body to the opponent's unshielded right side, over-the-rim thrusts at the neck and shoulder, low thrusts at the leading thigh, and shield punches.
- **Reconstruction:** Brice Lopez's Acta group trains provocator bouts that "demand a strong reading of what the opponent plans to do" (search summary of French press).
- **Animation suggestion:** making one fighter left-handed is historically attested and gives the mirror pair visual variety.
- **Ranges (est.):** 120–160 cm at rest; 70–110 cm in exchanges.

---

## 3. Timing and dynamics

**What the sources give**

- **Bout length: about 10–15 minutes, 20 at most.** This is an estimate from how many matches fitted into a day, not a measurement (Dunkle p. 129; Wikipedia "Gladiator", citing Potter & Mattingly 1999 p. 313). Experimental matches reportedly agreed: long bouts were too exhausting.
- **Breaks.** Referees could pause a bout "for rest, refreshment, and a rub-down" (Futrell 2006 p. 101, via [Wikipedia "Gladiator"](https://en.wikipedia.org/wiki/Gladiator)).
  - Titus, faced with a long deadlock between Priscus and Verus, ordered both to lay down their shields (*parma posita*) and fight on (Martial, via Dunkle p. 132; Carter p. 103).
  - Losing a weapon did not end a fight: a pot from the Netherlands shows the referee halting the bout while an assistant brings a replacement (National Geographic).
- **Three moments in the art.** Steven Tuck's study of 158 images found:
  1. Initial contact, with both fighters moving in and aiming at the body.
  2. A wounded fighter retreating to make distance.
  3. Grappling, with shields dropped.

  The grappling reading is disputed ([EurekAlert 2005](https://www.eurekalert.org/news-releases/812333)).
- **Shield strikes.** These are evidenced indirectly: Junkelmann's lower-edge strikes and shield-led fighting, the Carnuntum *palus* used for "body slams with the shield", and the hoplomachus's shield used as a weapon. No source gives how often they happened.
- **Where the blows landed in the art.** Reconstructors at Arles report "shallow cuts on the shoulder blades and sides, and almost never on deadly areas such as the inner thigh or throat." Their aim is to "conquer without wounding." Their first tests used short daggers "slashing over the opponent's shield." They used two referees so someone could always see over the shields ([Arles report](https://projects.ieimedia.com/2025arles/the-gladiators-of-arles-research-their-art/)).

**Modern measured analogues** (for scaling only; these are not gladiator data)

- Elite fencers' lunges took about 250–600 ms (ISBS proceedings; [Konstanz](https://ojs.ub.uni-konstanz.de/cpa/article/view/1440/1312), seen in search summary).
- Signal-to-hit time for a lunge attack was 0.92–0.96 s including reaction time ([Frontiers in Bioengineering 2024](https://doi.org/10.3389/fbioe.2024.1276025)).
- Peak foil velocity was 3.4–3.9 m/s (search summary of a PLoS ONE review).
- In a kendo study, the head strike ("men" strike) was launched from 2.30 m ([IJSHS 2017](https://www.jstage.jst.go.jp/article/ijshs/15/0/15_201611/_article/-char/en)).

**Animation values (all est.)**

| Action | Duration | Notes |
|---|---|---|
| Gladius thrust from guard | 0.30–0.45 s | Tip at 3–4 m/s; recovery 0.4–0.6 s |
| Over-the-rim cut | 0.25–0.35 s wind-up + 0.20–0.30 s strike | |
| Trident jab | 0.20–0.30 s out, 0.25 s back | Can repeat every 0.6–0.8 s |
| Net cast | 0.40 s wind-up, release at about 0.65 s, 0.3–0.5 s flight | |
| Shield punch or bash | 0.25–0.40 s | |

**Reach and speed (est.)**

- **Gladius lunge:** tip reaches 150–175 cm in front of the starting pelvis (step 40–50 cm, arm to grip about 64 cm, blade about 45 cm). Without a step, 110–125 cm.
- **Sica:** about 15 cm shorter.
- **Trident jab with a step:** tip reaches 200–240 cm.
- **Hoplomachus spear thrust:** tip reaches 190–220 cm.
- **Speeds:** circling 0.5–1.0 m/s; secutor pressing 0.5–0.7 m/s; secutor rush 2.5–3 m/s over 2–3 m; retiarius flight 3–5 m/s.

**Exchange rhythm (est.)**

- Approach or circling: 4–10 s.
- Exchange: 1–4 actions in 1.5–4 s.
- Break: back to the rest distance, about 70% of the time. Otherwise a bind or follow-up.
- Every 2–4 minutes, a longer pause of 10–30 s with weapons lowered (standing in for the absent referee's pauses).

**Fatigue curve (est.)**

- Lengthen durations by about 2% per minute, capped at +25%.
- Lower shield rims 5–10 cm over the bout.
- Raise pelvis height 3–5 cm (legs straighten).
- Lengthen pauses by about 50%.
- Add visible breathing (shoulders rising 1–2 cm about every 2 s).
- Apply all of this most strongly to the secutor (air-starved helmet) and least to the retiarius.

---

## 4. Rules and rituals visible in a bout

**Officials.** The referee (*summa rudis*) and his assistant (*secunda rudis*) wore white tunics with purple stripes and carried long rods. Their main power was to decide when a fight should stop. Art shows them stepping in "before a fatal blow is struck" (Carter p. 102). They could also let a bout continue: the gladiator Diodoros's epitaph blames "the cunning treachery of the summa rudis" for letting his felled opponent fight on (Carter pp. 103, 111). Since you are leaving him out, the fighters themselves should act out the moments when he would stop the bout:

- an appeal for mercy;
- a fall;
- a lost weapon;
- a deadlock or rest pause;
- the verdict.

During the verdict the winner waits. On the Zliten mosaic the referee "restrains the hand of the victorious eques, while both look to a verdict" ([Encyclopaedia Romana](https://penelope.uchicago.edu/encyclopaedia_romana/gladiators/zliten.html)).

**The appeal (*ad digitum*).**
- **Gesture:** fighting continued until one man signalled surrender by raising his finger, hand or arm ([Archaeology glossary](https://archaeology.org/issues/online/features/the-language-of-the-arena/)). Specifically, he raised the left arm with the left index finger up (Dunkle p. 130).
- **Accompaniment:** often he discarded a key piece of kit (shield, helmet or sword), or just lowered his weapon. The Zliten murmillo "has thrown off his shield from his left forearm and hand so that he can signal submission with his finger" (Dunkle p. 131, Fig. 23). A Pompeii graffito shows Raecius Felix with his helmet thrown down.
- **Standing or not:** it mattered whether he appealed standing or from the ground (sitting, leaning, squatting or kneeling). The gladiator Flamma's epitaph counts 8 releases "standing" (*stans missus*) and 4 not standing (Dunkle pp. 131–132).
- **How common:** appeals were available even in "no release" (*sine missione*) bouts. Deaths of professionals were neither necessary nor normal (Carter pp. 103, 106).
- **Estimates:** about 9 in 10 gladiators survived a fight (National Geographic); out of 10 pairs, one or two ended in a death (Welch, same source).

**The decision.**
- **Who decided:** the editor (the giver of the games) decided, prompted by the crowd. The crowd shouted *missos* ("release them") or *iugula* ("cut his throat") and waved handkerchiefs or toga flaps (Dunkle p. 134).
- **Thumb gesture:** its meaning is debated. Dunkle and Corbeill read the hostile thumb as turned *up*. Do not use Gérôme's thumbs-down.
- **Fanfare:** a horn and the band signalled the moment of decision (Dunkle p. 138). The Nennig and Zliten mosaics show a water organ and horns.

**Outcomes.**
- ***Missio*:** the loser leaves alive.
- ***Stans missus*:** the loser is released while standing.
- ***Stantes missi*:** a draw. Both fighters are sent off standing, neither winning nor losing (Carter p. 106). It needed both to appeal at the same moment, as Priscus and Verus did after fighting without shields; Titus gave both the palm (Dunkle p. 132). A relief from Halicarnassus of two women gladiators, Achillia and Amazon, both with helmets set down, is read as this outcome.
- **Death:** the loser was expected to kneel and "receive the iron" (*recipere ferrum*). Seneca describes a man who "offered his throat to his opponent and guided the wavering sword" (Dunkle p. 138).
  - Ephesus vertebrae show cut marks from a downward thrust through the throat into the heart. Four men had cuts consistent with a stab through the shoulder blade into the heart while lying face down ([Archaeology 2008](https://archive.archaeology.org/0811/abstracts/gladiator.html)).
  - The Borghese mosaic shows Astacius delivering the deathblow, and a Θ (theta, for *thanatos*, "death") marks the dead (Dunkle Fig. 25).
  - Bodies were carried out on a couch or stretcher; the Zliten mosaic shows a litter.

**What a wounded gladiator looks like.**
- **On the mosaics:** blood "streams profusely from the wound to the ground" (Zliten thraex/murmillo, Dunkle p. 104). The Zliten retiarius bleeds from the leg (Dunkle Fig. 17), and the murmillo appealing to the hoplomachus is bleeding.
- **In the Arles reading of the art:** mostly shallow cuts on the shoulder blades and sides.
- **For animation:** a wounded man limps (less knee bend on the wounded leg, shorter steps), lets his shield droop 10–20 cm, retreats (Tuck's second phase), and turns his wounded side away.

**Ephesus wound evidence** (Kanz & Grossschmidt 2006, *Forensic Science International* 160: 207–216, abstract)
- **Sample:** at least 68 individuals, almost all men aged 20–30.
- **Healed head wounds:** 11 individuals (16%) had 16 well-healed head injuries; 5 of them had more than one.
- **Fatal head wounds:** 10 individuals (15%) had 10 injuries at or around death. The authors call this surprisingly high given that most types wore helmets.
- **Weapons:** every known gladiator weapon type left at least one wound. The trident accounts for 1 fatal and 2 healed wounds.
- **Rules:** no individual has multiple fatal wounds, which suggests strict rules.
- **Other findings in secondary reports:**
  - Trident holes come in sets of up to three; Ephesus trident skull wounds are about 5 cm apart (Follain, via [Wikipedia: Retiarius](https://en.wikipedia.org/wiki/Retiarius)).
  - Four round or square skull wounds are attributed to a hammer (the paper, p. 214, via Dunkle n. 137).
  - A femur has a healed four-puncture wound just above the knee, linked to a four-pronged dagger ([PBS](https://www.pbs.org/wnet/secrets/what-the-first-gladiator-bones-can-tell-us-about-how-they-lived-q73p4v/8570/); [History Files](https://www.historyfiles.co.uk/FeaturesMiddEast/RomanAnatolia01.htm)).
  - Head injuries are at the front of the skull, consistent with face-to-face fighting ([World Archaeology](https://www.world-archaeology.com/world/europe/turkey/life-as-a-roman-gladiator/)).

---

## 5. Sources and what each contributed

**Experimental archaeology and reconstruction**
- **Junkelmann.** I did not obtain *Das Spiel mit dem Tod* (2000) or his *JRMES* 11 (2000) article ([catalogue](https://zenon.dainst.org/Record/001233777)). His findings reach this report through the [JWMA review](https://ejmas.com/jwma/articles/2004/jwmaart_eiland_1104.htm), [Wikipedia: Retiarius](https://en.wikipedia.org/wiki/Retiarius), the [Wikipedia list of types](https://en.wikipedia.org/wiki/List_of_Roman_gladiator_types), [Collegium Gladiatorium (Hungary)](https://gladiator.hu/en/fegyvernemek/murmillo.html) and Dunkle.
- **Carnuntum.** [Ludus discovery](https://www.scientificamerican.com/article/gladiator-school-dating-to-2nd-century-ad-discovered-in-austria/); [kit and techniques](https://www.carnuntum.at/en/magazine/morituri-te-salutant-gladiatorenkampfe-im-antiken-carnuntum/1259); [Ferocis Apri](https://www.carnuntum.at/en/ferocis-apri) (un-choreographed bouts with blunt weapons). The town's troupe is the Familia Gladiatoria Carnuntina. Their pages give no timings or stances.
- **Ars Dimicandi** (Italy). Signed a 2024 science agreement with the Parco archeologico del Colosseo ([colosseo.it](https://colosseo.it/en/?p=46767)). Its president Dario Battaglia wrote a *Retiarius vs Secutor* book, now out of print ([forum thread](https://romanarmytalk.com/rat/showthread.php?tid=12262), seen in search summary). I found no online technique detail from them.
- **Acta / Brice Lopez** (Arles, Nîmes). [Arles report](https://projects.ieimedia.com/2025arles/the-gladiators-of-arles-research-their-art/); [National Geographic](https://www.nationalgeographic.com/magazine/article/two-gladiators-enter-only-one-leaves-alive-right-think-again-feature).
- **Tuck 2005** (images analysed with the help of medieval fight books): [EurekAlert](https://www.eurekalert.org/news-releases/812333).
- **Mañas, "Evolution of the Retiarius Fighting Technique: Abandoning the Net?"**, *International Journal of the History of Sport* 33 (2016) 704–733, [doi:10.1080/09523367.2016.1196665](https://doi.org/10.1080/09523367.2016.1196665). Abstract not accessible to me. It is relevant if you want net-less retiarii, which much of the art shows.

**Wounds**
- Kanz & Grossschmidt 2006 (abstract only) ([doi](https://doi.org/10.1016/j.forsciint.2005.10.010)).
- [Archaeology 2008](https://archive.archaeology.org/0811/abstracts/gladiator.html); [World Archaeology](https://www.world-archaeology.com/world/europe/turkey/life-as-a-roman-gladiator/); [History Files](https://www.historyfiles.co.uk/FeaturesMiddEast/RomanAnatolia01.htm).

**Rules**
- Carter, "Gladiatorial Combat: The Rules of Engagement", *Classical Journal* 102 (2006) 97–114 ([PDF](https://gwern.net/doc/history/2006-carter.pdf)).
- Dunkle 2008 ([PDF](https://x-legio.com/file/11/Gladiators%20Violence%20and%20Spectacle%20in%20Ancient%20Rome%20-%20Roger%20Dunkle.pdf)).
- [Archaeology glossary](https://archaeology.org/issues/online/features/the-language-of-the-arena/).

**Art**
- **Zliten** (date disputed: Flavian to about AD 200): [Wikipedia](https://en.wikipedia.org/wiki/Zliten_mosaic), [Encyclopaedia Romana](https://penelope.uchicago.edu/encyclopaedia_romana/gladiators/zliten.html), [Livius](https://livius.org/articles/place/villa-dar-buc-ammera), Dunkle pp. 104, 109, 131.
- **Nennig** (3rd century; retiarius with trident and dagger against a secutor, with the referee watching; a warm-up bout with cudgels and whip; water organ and horn): [Following Hadrian](https://followinghadrian.com/2013/08/04/the-gladiator-mosaic-at-nennig-germany/), Dunkle Fig. 16.
- **Bad Kreuznach** (3rd century; thraex against murmillo, thraex against hoplomachus, secutor against retiarius): [Following Hadrian](https://followinghadrian.com/2013/05/29/the-gladiator-mosaic-at-bad-kreuznach-germany/), [World History](https://www.worldhistory.org/image/19156). No pose detail online.
- **Borghese / Torrenova** (4th century, so late for AD 130; deathblow and Θ for the dead): [Wikipedia](https://en.wikipedia.org/wiki/Gladiator_Mosaic) (seen in search summary), Dunkle Fig. 25.
- **Reliefs:** Berlin provocator and murmillo/thraex reliefs ([Encyclopaedia Romana](https://penelope.uchicago.edu/encyclopaedia_romana/gladiators/provocator.html)); Halicarnassus relief of the two women gladiators (Dunkle p. 132).

---

## Move list for animation

**Coordinate conventions**
- **Frame:** each fighter has a local frame with origin on the ground midway between his feet at the start of the move. +x points toward the opponent, +y to his left, z is height in cm.
- **"Gap":** horizontal distance between the two pelvises.
- **Angles:** knee and elbow flexion, 0° = straight. "Lean" = torso pitch forward. "L-fwd n°" = shoulder line turned so the left shoulder leads by n°.
- **Times:** seconds from the start of the move, for a fresh fighter. Multiply by the fatigue factor from section 3.
- **Handedness:** all fighters are right-handed; mirror for a left-hander.
- **Estimates:** every number below is an estimate (est.) unless a source is named. The ordering of targets and actions follows the sources cited above.
- **Guards:** G-MUR, G-THR, G-HOP, G-RET, G-SEC and G-PRO are the guards in the stance table. Opponent target heights assume he is in his own guard: neck base about 135, shield rim 143, belly 95–105, leading knee about 45.

### Murmillo

**M1 Scutum press** (gap 110 → 70)
- **Start:** G-MUR.
- **Key poses:**
  - 0.00–0.25: front foot steps +25; shield pushed forward 15 (left elbow 90°→60°); lean 15°→20°.
  - 0.25–0.50: rear foot slides +25.
  - 0.50–0.70: drive with pelvis +10 and left shoulder into the shield; shield contact at gap 70.
  - 0.70–1.70: hold 0.3–1.0 s with 3–5 cm surges.
- **Target:** the opponent's shield and sword arm, to cramp and push him back (Junkelmann).
- **Defender:** braces (rear knee 30°→45°, pelvis −4, gives 10–20) or circles 30–40° toward the murmillo's shield side in two 30 cm steps over 0.5 s, ending at gap 100, ready for T1.

**M2 Thrust past the shield edge** (gap 140)
- **Start:** G-MUR.
- **Key poses:**
  - 0.00–0.15: shield shifts +10 in y and lifts 5, opening the lane past its right edge.
  - 0.15–0.50: lunge with front foot +45, front knee 35°→65°, rear knee 30°→15°, pelvis 78→72 and +40 forward. Sword hand moves from (5, −22, 98) to (95, 0, 100), elbow 95°→15°, shoulder raised to 60°. Blade crosses the body toward the opponent's right side.
  - 0.50–0.90: recover to G-MUR, front foot −30.
- **Target:** bare right flank or belly at 95–110; thigh at 65–75 if he is unarmoured.
- **Defender:** thraex or hoplomachus turns his shield edge across (centre −10 in height, rotated 15°) and deepens his knees 10°, or makes a 30 cm rear-foot step back that turns the flank away.

**M3 Over-the-rim strike to the neck or back** (Zliten; gap 120)
- **Start:** G-MUR.
- **Key poses:**
  - 0.00–0.30: sword hand rises to (−5, −25, 155), elbow 120°, blade pointing back and 45° up; shield stays.
  - 0.30–0.55: downward strike 30–45° from vertical. Hand to (75, −5, 140); blade passes over the rim at 143 and ends at the opponent's neck, shoulder or upper back at 125–140. Lean 15°→30°; shoulders square from L-fwd 30° to L-fwd −10°; front foot +20.
  - 0.55–0.90: recover.
- **Target:** neck and shoulders, or the back of the neck of a ducking opponent.
- **Defender (thraex):** T4, shield raised high, then T2.

**M4 Lower-edge shield strike** (Junkelmann; gap 90)
- **Start:** G-MUR.
- **Key poses:**
  - 0.00–0.15: shield top tips back 15° so the lower edge leads.
  - 0.15–0.35: shield punched forward 25–30 with a 20 cm front step; the lower edge (at 40–45) hits the opponent's leading shin or knee.
  - 0.35–0.65: recover.
  - Optional chain into M2 at 0.35.
- **Target:** leading shin, knee or foot.
- **Defender:** withdraws the front foot 20–30 or lifts the knee 15 cm and takes it on the greave.

**M5 Boss punch (*umbo*)** (gap 80)
- **Start:** G-MUR.
- **Key poses:**
  - 0.00–0.10: chamber: shield pulled back 10.
  - 0.10–0.35: shield driven 25 straight forward at 95–105 with hip rotation L-fwd 30°→45°.
  - 0.35–0.60: recover.
- **Note:** boss punches are not directly attested for gladiators; this is inferred from shield-led fighting and the *palus* body slams.
- **Target:** the opponent's shield, sword hand or chest.
- **Defender:** absorbs with his shield, is knocked back 15–25, torso rocks back 5°.

**M6 Spear deflect and trap** (against hoplomachus; Acta demonstration)
- **Start:** G-MUR as the spear point arrives at the shield face at about 110.
- **Key poses:**
  - 0.00–0.15: shield rotates 15–20° (right edge forward) so the point glances past the shield's left edge.
  - 0.15–0.40: steps in +40 forward and +15 left; the shield edge pins the shaft against his left flank under the arm.
  - 0.40–0.65: sword hand chops down on the shaft at about 100, or he twists his torso 30° to wrench it free.
- **Target:** disarm.
- **Defender:** pulls the shaft back 30 and steps back; if it is lost, switches to H5.

### Thraex

**T1 Hook round the scutum to the back of the knee** (Lucian; Carnuntum; gap 110)
- **Start:** G-THR, opponent in G-MUR.
- **Key poses:**
  - 0.00–0.20: front foot steps +30 forward and −20 sideways, toward the murmillo's shield edge.
  - 0.20–0.45: sica hand reaches from (15, −25, 108) to (85, −40, 60), wrist turned down so the point curves inward behind the scutum's edge. Lean 35°, front knee 65°, pelvis 68.
  - 0.45–0.60: draw back toward (60, −30, 55); the inner curve or point catches behind the murmillo's leading knee at 45–50.
  - 0.60–1.00: recover behind the parmula, step back 30.
- **Target:** back of the leading knee or hamstring; alternative, the flank behind the shield at 90–110.
- **Defender (murmillo):** pivots 20–30° on the front foot to keep facing, swings the shield's outer edge back 20–30°, pulls the front leg back 15–20, then counters with M3 over the bent thraex's back.

**T2 Rising thrust under the shield** (Zliten; gap 80, offset 20–30 toward the murmillo's sword side)
- **Start:** a deep crouch out of T4.
- **Key poses:**
  - 0.00–0.20: front knee 70°, pelvis 65; sica hand drops to (30, −20, 60), point up and forward 45°; parmula still high.
  - 0.20–0.45: upward thrust. Hand arcs to (75, −35, 85); the point curves round the outside of the opponent's right thigh to under the buttock at 75–85.
  - 0.45–0.80: withdraw, rise to G-THR.
- **Target:** back of the right thigh or under the buttock.
- **Defender:** steps the right foot back 30 and drops the scutum's bottom 10 toward that side. Usually too late: play a hit reaction with the right leg buckling 15°.

**T3 Over-the-shield draw cut to the shoulder blade** (Acta; gap 100)
- **Start:** G-THR.
- **Key poses:**
  - 0.00–0.25: sica hand to (20, −20, 160), elbow 110°.
  - 0.25–0.50: reach over the rim to (70, −10, 165); the curved tip drops behind the scutum to the left shoulder or upper back at 130–140.
  - 0.50–0.70: draw back 30 (slicing).
  - 0.70–1.00: recover.
- **Target:** shoulder blade or side (a shallow, showy wound).
- **Defender:** raises the shield top 10–15 and shoves it forward 15 into the thraex's arm; ducks his head 10°.

**T4 High parmula cover** (against M3)
- **Start:** G-THR.
- **Key poses:**
  - 0.00–0.20: left shoulder raised to 100°; shield centre to 150 and top to 180; lean +15°, head down; knees +10° deeper.
  - 0.20–0.40: hold for the impact.
  - Chain to T2 at 0.40.
- **Target:** defensive.
- **Defender (the murmillo, now the attacker):** recovers from M3 or follows with M4.

**T5 Advancing double step with a feint** (Artemidorus; Quintilian; gap 160 → 95)
- **Start:** G-THR.
- **Key poses:**
  - 0.00–0.20: step 30 forward.
  - 0.20–0.40: second step of 30, parmula leading. During 0.10–0.30 the sica rises to 150, a high feint.
  - 0.40–0.55: the sica drops into T1 or T3.
- **Target:** feint high, real attack low.
- **Defender:** raises the shield 10 at the feint (a wrong read), then must recover low.

### Hoplomachus

**H1 Low thrust under the scutum** (gap 210)
- **Start:** G-HOP, low guard.
- **Key poses:**
  - 0.00–0.10: rear-foot push.
  - 0.10–0.35: spear hand drives 45–55 forward (elbow 90°→20°), front foot +30; point moves from (115, −10, 95) to (190, −5, 35).
  - 0.35–0.70: retract and step back 30.
- **Target:** leading shin, knee or foot below the shield bottom (43).
- **Defender (murmillo):** drops the shield 10–15 (bottom to 30) and pushes the lower edge forward, or pulls the front foot back 20, then advances 40 during the retraction.

**H2 High thrust over the rim** (gap 200)
- **Start:** G-HOP, high guard.
- **Key poses:**
  - 0.00–0.15: weight forward.
  - 0.15–0.40: spear hand from (0, −25, 150) to (50, −15, 155); point to (175, 0, 148), just over the rim.
  - 0.40–0.70: recover.
- **Target:** visor, neck or left shoulder at 135–150.
- **Defender:** shield up 10 and top tilted forward 10–15° so the point skids off; head drops 5–10.

**H3 Feint high, thrust low** (gap 200)
- **Start:** G-HOP, high guard.
- **Key poses:**
  - 0.00–0.20: H2 begins (point up 15, half step).
  - 0.20–0.30: the point drops about 100 cm.
  - 0.30–0.55: H1 line to 35–45.
  - 0.55–0.90: retract.
- **Target:** leading foot or shin.
- **Defender:** lifts the shield at the feint and drops it late. Allow a 30% hit chance (est.): foot jerks back 15, small limp afterwards.

**H4 Stop-thrust while retreating** (murmillo advancing with M1; gap 170 → 150)
- **Start:** G-HOP.
- **Key poses:**
  - 0.00–0.25: rear foot steps back 40 while thrusting at the advancing shield's top edge and visor at 140–150.
  - 0.25–0.55: retract.
  - 0.55–0.95: circle 30° to either side with two 25 cm steps.
- **Target:** visor or shield rim, to halt the advance.
- **Defender:** stops, shield up 10, then resumes M1.

**H5 Small-shield punch and dagger** (after losing the spear; gap 80)
- **Start:** G-HOP with no spear; sword hand empty or guarding at the chest.
- **Key poses:**
  - 0.00–0.25: shield punched 25 forward at the opponent's sword hand or forearm at 100–115.
  - 0.25–0.55: left hand turns the shield 30° aside and stabs the dagger forward and low from the shield grip to the opponent's right flank at 95–105, with a 20 cm step.
  - 0.55–0.85: recover.
- **Target:** sword arm, then flank.
- **Defender:** M5 boss punch into the small shield, then M2.

### Retiarius

**R1 Net cast** (Junkelmann; Auguet; gap 220–300)
- **Start:** G-RET with net.
- **Key poses:**
  - 0.00–0.40: wind-up. Net hand swings back to (−45, −30, 80); shoulders to L-fwd 60°; knees 30°.
  - 0.40–0.70: underarm swing forward and up to (55, −10, 130). Release at about 0.65 at hand height about 120, 15–25° above level. Shoulders to L-fwd 10°; rear foot +30.
  - 0.70–1.10: net flies 2–3 m and opens to 1.5–2.5 m across over the head, shield and sword arm; lead weights drop around the target.
- **On a hit:** 1.10–1.40, yank the rope (net hand pulls back 40–60) to tighten and unbalance, then go to R3.
- **On a miss:** haul the rope in hand over hand for 1.5–3 s while backing off, or drop it.
- **Target:** head, shield and sword arm.
- **Defender (secutor):** best response is to rush under the cast (S2) during the 0.40–0.70 wind-up. Otherwise shield up (top 160), head tucked; the smooth helmet lets the net slide off. If netted, S5.

**R2 High trident jab at the eye holes** (Ephesus trident skull wounds; gap 220)
- **Start:** G-RET without net (two-handed).
- **Key poses:**
  - 0.00–0.10: weight forward.
  - 0.10–0.30: sliding two-hand push (right hand +50, left hand +30), front foot +25; point from (135, 0, 125) to (200, 0, 142).
  - 0.30–0.55: retract.
  - Repeat up to 3 times at 0.6–0.8 s intervals.
- **Target:** helmet eye holes and face at 138–146.
- **Defender:** shield top up to eye level and tilted forward 10° so the prongs hit the rim; or bats the shaft aside with the shield edge and steps 30 inside the point.

**R3 Low trident jab at the leading knee** (Madrid mosaic; gap 210)
- **Start:** G-RET without net.
- **Key poses:**
  - 0.00–0.30: as R2 but the point goes to (200, +5, 40).
  - 0.30–0.55: retract.
- **Target:** leading knee (the greave covers only the shin) or foot.
- **Defender:** shield bottom down to 25, front knee pulled back 15–20.

**R4 Wearing-down jabs** (Junkelmann 51; Baker 189; secutor advancing)
- **Start:** G-RET without net.
- **Key poses:** 3–5 jabs at the shield face (90–120), each 0.35 s out and back, each paired with a 25 cm backward step and a 10° circle toward the secutor's shield side.
- **Target:** shield and arm; tires the opponent and keeps the distance.
- **Defender:** absorbs, advancing 15–20 per jab; tires (apply 1.5× the fatigue rate during this move).

**R5 Shaft parry and disarm** (Junkelmann 60–61; gap 120 after a secutor rush)
- **Start:** G-RET without net, as S3 arrives.
- **Key poses:**
  - 0.00–0.20: the shaft or prongs sweep 30–40 sideways to meet the sword blade at 100–120.
  - 0.20–0.35: twist 45° to catch the blade between the prongs.
  - 0.35–0.60: push outward to the secutor's right and step back 50.
- **Target:** the sword.
- **Defender:** pulls the sword back 20 and pushes forward with the shield (S4).

**R6 Break and run, then the dagger as last resort** (Juvenal; Zliten)
- **Start:** G-RET, pressed by the secutor.
- **Key poses:**
  - 0.00–0.25: turn 90–150°.
  - 0.25–2.00: run 4–8 m at 3–5 m/s.
  - 2.00–2.40: turn back into G-RET without net.
  - **If the trident is lost:** dagger in the right hand, knees 35°, and an underarm stab to the secutor's right flank at 100–110 past the shield edge (0.30 s), or a grapple. Low success.
- **Target:** distance; flank with the dagger.
- **Defender:** pursues at 2.5 m/s with the shield held high. Slows after 3–4 m (helmet), then stops and returns to G-SEC.

### Secutor

**S1 Pressing shuffle** (Dunkle p. 113)
- **Start:** G-SEC.
- **Key poses:**
  - Each step 0.45 s: front foot +25, then rear foot +25; never cross the feet.
  - Speed about 0.55 m/s; shield steady at top 145.
  - Head yaws ±30–50° to follow the retiarius, because the eye holes are tiny.
- **Target:** cut off the ring and pin the retiarius.
- **Defender:** R4, backing 1:1 and circling toward the secutor's shield side.

**S2 Rush under the trident** (gap 220 → 90)
- **Start:** G-SEC.
- **Key poses:**
  - 0.00–0.15: crouch, pelvis −4.
  - 0.15–0.95: three driving steps of 60–70 each (about 2.5 m/s); shield pushed 15 forward, top to 155, head down.
  - 0.95: arrive at gap 90 and go to S3 or S4.
  - Trigger during R1's wind-up or R2/R3's retraction.
- **Target:** close the distance.
- **Defender:** backpedals 2–3 steps and sidesteps 50–70 to his own left while jabbing (R4); if caught, R5 or R6.

**S3 Thrust from behind the shield** (gap 120)
- **Start:** G-SEC.
- **Key poses:** as M2, with the point ending at (140, 0, 110).
- **Target:** the retiarius's bare belly or right ribs at 100–120; alternative, his leading thigh at 60–75.
- **Defender:** R5 parry, or a 50 cm step back with a 30° turn away.

**S4 Shield bash** (Carnuntum *palus*; gap 80)
- **Start:** G-SEC.
- **Key poses:**
  - 0.00–0.10: chamber.
  - 0.10–0.40: shield +30, pelvis +25, a full-body drive.
  - 0.40–0.70: recover, with an immediate S3 if the retiarius stumbles.
- **Target:** the retiarius's body or the trident shaft, to knock him down or pin the trident.
- **Defender:** knocked back 40–60, possibly to one knee (lead into the appeal sequence), or a sidestep of 40.

**S5 Escape from the net**
- **Start:** netted.
- **Key poses:**
  - 0.00–0.30: shield arm up 20 to lift the mesh, head down.
  - 0.30–1.20: sword hand saws or slashes outward 2–3 times at the net near the shield edge, or steps forward 30 to drag the retiarius by the rope.
  - 1.20+: shrug the shield 15° to shed the net.
- **Target:** freedom; to haul the retiarius closer.
- **Defender:** keeps the rope tight (lean back 15°) and jabs low (R3).

### Provocator

**P1 Shield bind and shove** (gap 80 → 70)
- **Start:** G-PRO, both fighters.
- **Key poses:**
  - 0.00–0.20: shields meet.
  - 0.20–1.50: both brace (rear knee 40°, pelvis 74); alternate 5–10 cm surges every 0.4 s; shields slide 5–10 sideways looking for an opening.
  - Exit by P2 or P5.
- **Target:** balance and an opening.
- **Defender:** mirrors.

**P2 Cross-body thrust to the right flank or armpit** (Coleman via Dunkle; Berlin relief; gap 100)
- **Start:** G-PRO or out of P1.
- **Key poses:**
  - 0.00–0.15: shield shifts +10 in y.
  - 0.15–0.45: lunge 35 forward; sword hand from (5, −25, 110) across the body to (95, +5, 115); point to (140, +15, 115).
  - 0.45–0.80: recover.
- **Target:** right side or armpit at 110–125, below or beside the *cardiophylax*.
- **Defender:** pulls the right foot back 30 to turn the flank away (L-fwd 20°→45°), or swings his shield 15–20 across his body.

**P3 Downward thrust over the rim** (gap 110)
- **Start:** G-PRO.
- **Key poses:**
  - 0.00–0.30: sword hand to (0, −20, 165), point forward and down.
  - 0.30–0.55: thrust to (80, −5, 150); point to (120, 0, 135).
  - 0.55–0.90: recover.
- **Target:** neck base or collarbone at 130–140, above the breastplate.
- **Defender:** shield top up 10–15, head down 10.

**P4 Low thrust to the leading thigh** (gap 120)
- **Start:** G-PRO.
- **Key poses:**
  - 0.00–0.10: shield lifts 5 (a feint).
  - 0.10–0.45: lunge; point to (145, +5, 60–70).
  - 0.45–0.80: recover.
- **Target:** leading thigh above the greave.
- **Defender:** shield bottom down 10–15, front leg back 15.

**P5 Boss punch and disengage** (gap 80 → 150)
- **Start:** out of P1.
- **Key poses:**
  - 0.00–0.35: M5 boss punch.
  - 0.35–1.00: two 30 cm steps back.
  - 1.00–3.00: shield lowered 5–10 (rest); breathing visible.
- **Target:** reset the distance.
- **Defender:** knocked back 15, then mirrors the disengage.

### End-of-bout sequences (all types)

**Appeal for mercy, standing** (*ad digitum*, Dunkle pp. 130–131; Zliten)
- **Loser:**
  - 0.0–0.6: steps back 50–80, lowers his weapon to point at the ground.
  - 0.6–1.2: left arm turns out and down; at 60 cm height the shield is released and falls flat (scutum 0.6–0.8 s, small shield 0.4 s); or he lowers his helmet to the ground instead.
  - 1.2–1.8: left arm rises (shoulder 150–170°, elbow 0–20°), index finger out, other fingers curled; fingertip at about 200–210 cm.
  - Head turns toward the editor's box. Hold 5–20 s with heavy breathing.
- **Winner:** stops at a gap of 150–200, stands nearly upright (knees 10°), sword or trident lowered to hip height with the point down, and faces the editor's box. There is no further attack during the appeal; this is what the referee enforced.

**Appeal from the ground** (a lower-status loss, per Flamma's epitaph)
- Same arm gesture from one knee (other knee about 90°), or sitting with the weight on the right hand.

**Draw** (*stantes missi*)
- Both step apart to 200–250 and appeal at the same moment, as above. Both stand down, then both walk off.

**Death** (optional; Seneca; Ephesus; Borghese)
- **Loser:** kneels on both knees, torso upright or 10° forward, helmet on, head bent forward to expose the neck.
- **Winner:**
  - Stands at the loser's left-front or behind him; left hand rests on the loser's helmet or shoulder.
  - 0.0–0.8: sword raised point-down above the junction of neck and shoulder (hand at about 150).
  - 0.8–1.1: thrusts 30–40 cm straight down.
  - The loser slumps forward over 1.0–1.5 s.

**Wounded state** (Zliten; Tuck; Arles)
- Blood streams from the wound on the thigh or side.
- Less knee bend on the hurt leg (−15°) and steps cut to 60%.
- Shield 10–20 lower; the wounded side turned away.
- Tendency to retreat, keeping the gap 1.5× normal.
