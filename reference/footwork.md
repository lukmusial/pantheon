<!-- Research for gladiator footwork and contact (procedural animation), 2026-12-15. Estimates are marked (est.). Companion to fighting.md. -->

# Footwork, body mechanics and contact for procedural gladiator animation

## How to read this report

[fighting.md](fighting.md) covers equipment, guards, per-type moves and bout rhythm. This file covers **how the feet and pelvis move** underneath those moves, plus contact, shoves, falls and getting up. Gladiator sources give no footwork measurements, so every number here comes from boxing, fencing, kendo, historical European fencing (HEMA) or balance research, scaled to the 170 cm rig.

- **"(est.)"** marks my own animation estimate, not a source value. Where I saw a figure only in a search-result summary, and not in the paper itself, I say "(search summary)".
- **Rig constants (est.).** Leg length L = 88 cm (standing hip-joint height, from fighting.md). Shoulder width S = 40 cm (biacromial, est.). Foot length is 26 cm and foot width 10 cm (est.).
- **Frame.** Same as fighting.md: +x points toward the opponent and +y to the fighter's left. "Lead" means the front foot. For a right-hander with a shield the lead is the **left** foot.

---

## 1. Stance

### What the sources say

| Source | Feet | Weight | Knees and heels |
|---|---|---|---|
| **USA Boxing**, *Grassroots Training Manual* v.01 (2014), p. 33 ([PDF](https://www.ncbaboxing.org/_files/ugd/22b546_9157f9cf4cce442481d5906947bb271b.pdf)) | "Stands sideways, close to a 45 degree angle"; "feet shoulder-width apart" | "Distribute the bodyweight equally onto both feet" | "Bend your knees slightly down and inward"; "slightly raise the heel of the rear foot". Listed faults: "flat footed movement", "movement on heels" |
| **Boxing Canada**, *Club Coach* manual (2016), §2.3, pp. 28–29 ([PDF](https://www.fqbo.qc.ca/modules/publications/Club%20Coach%20manual%20-%202016,%20June%2015.pdf)) | Shoulder width ("too wide a stance will inhibit movement ability"); "feet are offset at approx 45°" to the opponent | "Evenly distributed… (centered)" | "Rear knee flexed at a greater angle than the front knee"; rear heel raised |
| **Cheraghi et al. 2014**, 8 elite amateurs, 3D video at 250 Hz ([Ann Appl Sport Sci 2(2):39–50](https://aassjournal.com/article-1-136-en.pdf)) | Front foot to target 0.50 m (0.39–0.65) at the punch | — | Rear-side knee angle at the ready 164° ± 4 (16° of flexion); ankle 73° |
| **Dinu & Louis 2020**, 15 elite and 8 junior boxers, inertial suits ([Front Sports Act Living, PMC7739747](https://pmc.ncbi.nlm.nih.gov/articles/PMC7739747)) | — | Ground-reaction force split **lead/rear at impact**: cross 61/39, hook 59/41, uppercut 50/50 (elite) | Knee angle at impact 143–146° (about 35° of flexion); the paper does not say which leg |
| **Fencing (modern)** ([Academy of Historical Fencing](https://swordfight.uk/?p=1223); glossaries, search summary) | Front foot points at the opponent; rear foot at about 90°; feet about shoulder width apart, or 1–2 foot lengths heel to heel | Rear-weighted or centred | Rear sole flat |
| **Kendo** ([Kadono, Kendo Jidai](https://kendojidai.com/2026/03/30/intensive-ashi-sabaki-training-kadono-masato/)) | Right foot forward; left toes level with the right heel; about one fist (≈10 cm) apart sideways (technical guide, search summary) | On the left (rear) foot | Left heel raised 3–4 in (7–10 cm; search summary); "if the heel of the left foot touches the floor… you are more likely to become fixed" |
| **I.33 sword and buckler** (Pleasant, [ARMA](https://thearma.org/essays/I33-guards-footwork.html)) | Rear foot "45 degrees forward or 135 degrees to the rear" (closed and open stances); the left leg usually leads (Hunt, same site) | Shifted between the legs to control thrust distance | "The images of I.33 do not suggest that a fighter should stand on the balls of his feet." The guards "must be held with constant motion" |

### Converting to fractions (est.)

- **Shoulder-width stances.** Boxing's "shoulder width" with a 45° stagger gives a heel-to-heel distance of about 45–50 cm, which is 0.5–0.55 L or 1.1–1.25 S (est.).
- **Gladiator stances.** The fighting.md stances of 50–70 cm along the line are 0.57–0.8 L, closer to the fencing en garde. A scutum fighter needs the longer base because he takes and gives shield shoves (section 6).
- **Lateral offset** (feet apart across the line of attack). Use 15–25 cm (0.4–0.6 S). Below about 10 cm the stance becomes a tightrope and lateral pushes topple him (section 6). Kendo's 10 cm works only because kendo has no body contact.

### Heavy versus light (est., built on the sources above)

- **Heavy shield** (murmillo, secutor, provocator):
  - Longer, lower and front-loaded: 55% on the front foot, matching Dinu & Louis's lead-loaded cross. This lets the shield lean into contact.
  - Front foot flat. Rear heel 1–3 cm up.
  - Rear foot turned out 45°, as in I.33's closed stance, which braces against frontal shoves.
- **Light** (retiarius):
  - Boxing-like: centred or slightly rear-loaded (45% front), both heels light (1–3 cm), knees 20–25°.
  - Rear foot 45–70°. Ready to retreat first.
- **Medium** (thraex, hoplomachus): between the two.
  - The thraex sits deepest of all types (fighting.md: pelvis at 76 cm).
  - The hoplomachus is more upright, to keep spear range.

---

## 2. Footwork vocabulary

**General rules.**
- Every source agrees on the same core rule: the foot nearer the direction of travel moves first, and the other follows the same distance. The stance is restored after every step.
- Feet never cross. Boxing Canada lists "crossing the legs, which throws the boxer off balance" as a common error (p. 36).

### 2.1 Step-drag (step-slide) advance and retreat

- **Advance** (USA Boxing p. 35):
  1. "Lift lead foot very slightly."
  2. "Push body forward with rear foot."
  3. "After toes of the lead foot touches the floor, slide rear foot forward."
  4. Keep the stance width.
- **Retreat** is the mirror: lift the rear foot slightly, push with the lead foot, and once the rear forefoot lands, slide the lead foot back.
- **Boxing Canada (p. 29):**
  - "The foot movements should be short, one foot being in contact with the floor at all times."
  - On the retreat, "the rear foot takes a slightly longer sliding pace back."
- **Kendo okuri-ashi:** weight on the left foot, "advance by moving the right foot forward," and the left foot slides up. The named faults are a hopping left foot, a left toe turned out, and a grounded left heel (Kadono).
- **Values (est.):**
  - Lead step 20–35 cm (0.25–0.4 L); retreat rear step 10% longer.
  - Lead-foot swing 180–250 ms; follower 150–220 ms; total 0.35–0.5 s per step.
  - The fighting.md secutor shuffle (0.45 s, 25 + 25 cm) sits in this range.
- **Measured anchors:**
  - A fencing retreat loads the front big toe for 205 ± 43 ms per contact (Trautmann et al. 2011, via [Chen et al. 2017 review](https://pmc.ncbi.nlm.nih.gov/articles/PMC5302478)).
  - A reactive catch step swings in 168–179 ms (section 6). Treat that as the fastest any combat step's swing should be.

### 2.2 Lateral steps and circling

- **Order (USA Boxing p. 36).** The foot on the side of travel moves first, pushed off by the other foot, and the other "follows".
  - Orthodox (left lead), moving left: the lead foot goes first.
  - Orthodox, moving right: the rear foot goes first.
- **Circling (Boxing Canada p. 29).** Each lateral step ends with a small rotation: "the right foot rotates slightly counter clockwise and the left foot is slid back into boxing stance."
- **Values (est.):**
  - 15–30 cm per step (0.4–0.75 S), with 10–20° of facing change per step.
  - Never let the lateral offset fall below 10 cm or rise above 40 cm.
- **For gladiators:** circling toward the opponent's shield side (away from his sword) is the thraex's and retiarius's standard (fighting.md §2).

### 2.3 Pivot on the lead foot

- **Source (Boxing Canada §3.4, p. 42):** the pivot is "performed with the front foot, either in a clockwise or anti-clockwise direction". The boxer "transfers his or her weight to the ball of the front foot" and "rotates in a half circle, thus cutting down the ring space". The half circle is the cumulative total.
- **Values (est.):**
  - The rear foot sweeps an arc around the lead ball at stance-length radius.
  - 30–60° per pivot, in 250–400 ms.
  - The lead heel lifts 1–2 cm and the lead foot yaws by the same angle about the ball.
  - Use it to re-face a circling opponent without stepping in.

### 2.4 Pendulum, shuffle and bounce

- **Sources.**
  - Boxing Canada names "dynamic (pendulum movements)" as part of a maintained stance, and its drills include "bounding in place on the toes" (p. 28).
  - Dunn et al. 2017 coded elite amateur bouts ([PLoS One 12:e0188675](https://pmc.ncbi.nlm.nih.gov/articles/PMC5747423)). Bouncing means feet moving in a synchronised pattern; stepping means feet moving alternately.
    - Round 1: 57.3 s bouncing and 64.0 s stepping out of about 180 s.
    - Rounds 2–3: bouncing fell to 45.3 s and 44.2 s.
    - Winners bounced more (66.9 s against 49.0 s in round 1).
- **Pendulum (est.):** both feet leave together and land 10–20 cm forward or back in 150–250 ms, and the fighter rocks straight back out. It is used to feint an entry or step in and out of measure.
- **Bounce (est.):** no source gives a frequency in Hz. Use 2.0–2.5 Hz with 1–3 cm of vertical pelvis travel and 0–1 cm of foot clearance (heels only, toes stay down).
  - Retiarius: bounce about 50% of non-exchange time.
  - Medium shield types: 20%.
  - Heavy shield types: 0–5%. A 20 kg kit makes bouncing implausible; they "breathe" the knees 1 cm instead.
- **Fatigue:** reduce bouncing over the bout, as Dunn's boxers did. This ties into the fighting.md fatigue curve.

### 2.5 Lunge, recovery, advance-lunge, balestra

- **Lunge length:**
  - Elite 1.17 ± 0.17 m against novice 1.02 ± 0.10 m (Gholipour 2008).
  - Elite 1.40 ± 0.15 m against medium-level 1.13 ± 0.13 m (Gutiérrez-Dávila 2013).
  - As a fraction of leg length: **1.12 ± 0.07 L** (expert) against 0.83 ± 0.15 L (Mulloy 2015).
  - All three via the [Chen 2017 review](https://pmc.ncbi.nlm.nih.gov/articles/PMC5302478). In bouts, 1.0–1.5 m (search summary).
- **Timing:**
  - A practice lunge, lead-foot lift to landing, took 400 ms (search summary).
  - Elite total response of 808 ± 53 ms, including a 333 ms reaction (Williams & Walmsley 2000, via Chen), leaves about 475 ms of movement.
  - Elite flight phase 36 ± 37 ms, against −2 ms (no flight) at medium level.
  - Hand–foot gap: the hand leads by 70 ± 50 ms (elite) or 130 ms (novice) (Gholipour, via Chen). The FIE technique text says "the movements commence with the extension of the arm" ([FIE](https://static.fie.org/uploads/24/124021-LUNGE%20PERFORMANCE%20AND%20ITS%20DETERMINANTS.pdf)).
- **Legs:**
  - Front leg "thrown forward with the toe pointing smartly upward so that the heel is about **5 cm** off the floor". It ends "with the thigh and lower leg at right angles"; the rear leg "straightens and simultaneously springs" with "the sole… firmly on the floor" (FIE).
  - Measured maximum knee flexion: **front 82–87°, rear 49–51°**. Rear knee extension peaks at 241–250°/s and rear ankle plantarflexion at 317–369°/s (13 fencers; [Wang et al. 2024, Front Bioeng Biotechnol 12:1276025](https://pmc.ncbi.nlm.nih.gov/articles/PMC10900521/)).
- **Velocities:**
  - Body centre peak 1.7–1.9 m/s; front foot 4.1–4.6 m/s (Chen).
  - Lunge 2.5–2.7 m/s, step-lunge 2.7–3.0, step back then step-lunge 3.6–3.9 ([Ntai et al. 2021, Int J Exerc Sci](https://pmc.ncbi.nlm.nih.gov/articles/PMC8439689)).
- **Contact:**
  - **Heel-first.** The front heel takes peak pressure (552 ± 114 kPa) and stays loaded for 705 ± 167 ms (Trautmann 2011, via Chen).
  - The front leg brakes eccentrically ([Giroux et al., ISB 2013](https://media.isbweb.org/images/conferences/isb-congresses/2013/oral/sb-performance.01.pdf)).
- **Advance-lunge.** Giroux et al. found two propulsion phases (the step, then the lunge), with a phase between them that some fencers use to brake and others to push, then a braking landing. Do not pause between the step and the lunge.
- **Balestra (jump-lunge).** No numbers found. A flèche spends 0.12 s in the air at high level against 0.07 s at normal level (Egyptian kinematic study, search summary).
  - Est.: a 15–25 cm hop, 4–8 cm high, both feet landing together within 30 ms, airborne 100–150 ms, and the lunge launched on landing.
- **Recovery.** No source gave a time.
  - Est.: back to guard in 1.0–1.3× the lunge time, by pushing off the front heel and flexing the rear knee.
  - Alternatively recover forward by bringing the rear foot up, used when the opponent retreats.
- **Gladiator scaling (est.):**
  - Fencers carry 0.5 kg; a scutum fighter carries 15–20 kg.
  - Keep the lunge at 0.45–0.55 L for heavy types (fighting.md M2 uses +45 cm), up to 0.8 L for medium and 1.0 L for the retiarius.
  - No flight phase except for the retiarius.

### 2.6 Switch step

- No source gave numbers.
- **Est.:** the lead foot draws back and the rear foot steps forward almost together, in 200–300 ms; or a small hop that reverses the stance in place.
- **For gladiators:** forbidden to shield types while armed (the shield would end up on the trailing side). Allowed for the retiarius, who may switch to throw the net or to lead with the trident (see 2.7).

### 2.7 Passing, triangle and gathering steps (HEMA)

- **Passing step:**
  - The rear foot passes the front and becomes the new lead, like walking. In I.33 a pass carries the fighter between guards ("a passing step with either leg will result in a transition into the Fourth Guard"; Pleasant, ARMA).
  - Fiore's *mezza volta* is the passing step; his *volta stabile* turns the hips "on the balls of the feet without stepping" (glossary via [Windsor](https://guywindsor.net/2024/03/fiore-dei-liberi-footwork-revisited/), search summary).
  - Modern sabre schools pass only for "specific actions such as disarms" ([Academy of Historical Fencing](https://swordfight.uk/?p=1223)).
- **Gathering step:**
  - The rear foot comes up to the front, then the front foot steps out (reverse it to go back; HEMA class notes, search summary).
  - Silver used "a gathering step" to come into range, then instantly "flying out" again ([Wikipedia: George Silver](https://en.wikipedia.org/wiki/George_Silver)).
- **Triangle step (Meyer):** a step forward and offline, after which the rear foot recovers behind the lead. The feet trace a triangle, taking the body off the line of a frontal attack ([Scholar Victoria](https://scholarvictoria.com/2016/02/25/back-to-basics-1-footwork-in-meyer), search summary).
- **Values (est.):**
  - Pass 50–70 cm (0.6–0.8 L) in 350–450 ms.
  - Gather: rear foot up 20–30 cm in 150–200 ms, then the lead out 30–50 cm.
  - Triangle: 30–40 cm forward and 20–30 cm sideways, with the rear foot recovering behind.
- **Gladiator use (est.):**
  - Shield types pass only into close contact (a body slam or a grapple) or to turn the body behind a shield that is already bound.
  - The gathering step is their main way to close quickly with the shield kept forward.
  - The hoplomachus and retiarius may pass freely: spear and trident fighting is two-handed and changes lead.

### 2.8 Micro-adjustments

- **Sources.** I.33 guards are "held with constant motion" (Pleasant). Kendo "seme" (pressure) is built from millimetre-scale creeping of the rear foot (qualitative).
- **Est.:**
  - Every 0.8–2.0 s at rest, one foot creeps 3–8 cm or yaws 5–10°, without lifting (a slide).
  - Weight shifts 5–10% front to back at 0.3–0.5 Hz.
  - These read as "alive" and cost nothing in distance.

---

## 3. Timing and contact

- **Swing-foot clearance.**
  - Walking minimum toe clearance is about 1–2 cm (treadmill study, [J NeuroEng Rehabil 2015](https://link.springer.com/10.1186/s12984-015-0052-2), search summary).
  - Combat sources say "lift… very slightly" (USA Boxing). In kendo "the right foot should never come very high off the ground" ([Nanseikan](https://shugo-nanseikan.blogspot.com/2009/02/ashi-sabaki-footwork.html)). Suri-ashi slides.
  - The lunge heel reaches 5 cm (FIE).
  - **Est.:** step-drag 1–2 cm (toe), sliding follower 0–0.5 cm, lunge front heel 4–6 cm, retiarius running steps 6–10 cm.
- **Double support.**
  - Walking stance is about 60% of the cycle, with two 10% double-support periods ([Rancho conventions](https://ouhsc.edu/bserdac/dthompso/web/gait/terms.htm)).
  - Combat step-drag keeps "one foot… in contact with the floor at all times" (Boxing Canada).
  - **Est.:** both feet down for 50–65% of each step cycle and one foot down for the rest. No flight phase except in the bounce, the balestra, the elite lunge (36 ms) and running.
- **Contact type:**
  - **Step-drag and lateral steps: ball or toe first** (USA Boxing: "after toes of the lead foot touches"; Boxing Canada: stepping heel-then-ball "is incorrect").
  - **Lunge: heel first** (Trautmann; FIE).
  - **Kendo strike step (fumikomi): whole foot flat** (Nanseikan).
  - **I.33: flat feet**, by Pleasant's reading of the images.
  - Est. for gladiators: heavy types land the lead foot flat or ball-first; the lunge lands heel-first; the follower slides on the ball.
- **Cadence (est.):**
  - Continuous step-drag at 1.8–2.5 steps/s (the secutor shuffle is 2.2 Hz).
  - Pressing pace 0.5–0.7 m/s (fighting.md).
  - Circling at 1.5–2 steps/s.
  - Bounce at 2.0–2.5 Hz (no source).

---

## 4. Body mechanics

### 4.1 Pelvis and centre-of-mass path

- **Walking versus fighting.**
  - The walking centre of mass rises and falls with each step: about 4–5 cm peak to peak at normal speed, a commonly cited gait value that I did not verify from a primary source here.
  - Keeping it level is expensive. A level-path, bent-knee gait needs "more than 3 times higher" knee-extensor torque and "a more than doubling of… metabolic energy expenditure" ([Kuo & Donelan 2010, Phys Ther](https://pmc.ncbi.nlm.nih.gov/articles/PMC2816028)).
  - That is the physiology behind fighting.md's fatigue curve (pelvis rising 3–5 cm over a bout).
- **Experts bob less.** In the kendo strike step, experts "displayed less vertical waist movement" than other skill levels (Research Journal of Budo, [J-STAGE](https://www.jstage.jst.go.jp/article/budo/47/2/47_85/_article/-char/en), search summary).
- **The pelvis leads the step.** In the rear-hand punch the hip marker (ASIS) moves 27.8 ± 6 cm forward and the back-to-front weight shift comes from ankle and knee extension (Cheraghi 2014).
- **Est.:**
  - Pelvis vertical bob 1–2 cm per step for heavy types, 2–4 cm for the retiarius.
  - The bob's low point comes at the lead foot's contact.
  - The pelvis starts moving 50–100 ms before the lead foot lifts (it leads the step) and stops 50 ms after the follower lands.
  - Use smooth ease-in/ease-out curves; no linear ramps.

### 4.2 Weight transfer before a step (unweighting)

- In reactive steps the body shifts weight onto the stance leg before the foot lifts: step onset 113–119 ms, foot-off 306–350 ms (Saumur 2020, section 6). About 190–230 ms of that is the weight shift.
- Boxing Canada's pivot begins by "transfers… weight to the ball of the front foot". USA Boxing's step begins "push… with rear foot".
- **Est.:**
  - Before any voluntary step, move the centre of mass 3–6 cm toward the stance foot in 80–150 ms.
  - Unload the moving foot to under 20% of body weight before it lifts.
  - Planted feet never slide. A foot moves only when unweighted.

### 4.3 The kinetic chain into a strike

- **Measured sequence**, rear-hand punch, times before impact (Cheraghi 2014, Tables 1–4):
  - Rear knee starts dipping (eccentric) at **−416 ms**.
  - The elbow's short pre-stretch flexion starts at −228 ms.
  - The knee starts extending at **−173 ms**.
  - Hip-joint angular velocity peaks at −148 ms.
  - The elbow starts extending at −105 ms.
  - The knee peaks at −95 ms and the ankle at −71 ms.
  - The fist moves 65.5 cm in **310 ms** (212–404), reaching 7.8 m/s; the shoulder reaches 3.1 m/s and the hip 1.6 m/s.
- **Contribution by skill level.** Filimonov et al. 1985 (search summary only): masters' punch force came 38% from leg drive, 37% from trunk rotation and 24% from the arm; lower-class amateurs 17% legs, 46% trunk, 38% arm.
- **Elite boxers punch less with the shoulder.** Their shoulder contribution in the cross was 16% against 29% for juniors, and their trunk contribution 7% against 16% (Dinu & Louis 2020).
- **Rotation angles.** No source I could read gives axial pelvis or trunk rotation in degrees (gap).
- **Est. for a gladius thrust or over-the-rim cut:**
  - Pelvis yaw 25–40° and shoulder-line yaw 40–60°.
  - Peaks in order: pelvis, trunk, shoulder, elbow, about 30–50 ms apart.
  - Rear heel rises 2–4 cm and the rear foot turns in 15–30° on its ball as the hips turn.
  - Lead knee flexes 5–15° more at impact to brake.
  - The front leg takes 60% of the load at impact (the Dinu & Louis cross value).
- **HEMA rule:** the hand moves before the foot. Silver: "whatsoever is done with the hand before the foot or feet is true fight" (Hillyard transcription, search summary). This is consistent with fencing's 70 ms hand lead.

### 4.4 The lunge's rear-leg drive

- The rear leg dips first: early rear-knee flexion followed by extension raises peak velocity (2023 study of skilled fencers, search summary).
- Then it extends:
  - Rear knee extension velocity 241–250°/s and ankle 317–369°/s (Wang 2024).
  - Expert ankle extension velocity 564 ± 132°/s against 273°/s for non-elite fencers (Mulloy 2015, via Chen).
  - Rear knee extensors are 25–35% more active than the front in propulsion (Guilhem 2014, via Chen).
- The rear sole stays down (FIE). **Est. for gladiators:** the rear heel may lift 1–3 cm at full extension under a scutum load, and the rear toes must not slide.

---

## 5. Distance management

- **Measure.**
  - Fencing lunges in bouts cover 1.0–1.5 m (search summary). A lab lunge target was set at 1.4 × height from the front heel (Wang 2024).
  - The kendo head strike starts from 2.30 m ([Murase et al. 2017, IJSHS 15:36–45](https://www.jstage.jst.go.jp/article/ijshs/15/0/15_201611/_article/-char/en)).
  - A boxer's cross lands with the front foot 0.50 m from the target (Cheraghi).
  - fighting.md gives per-pair gaps: rest, exchange and close.
  - **Est.:** define three bands per pair from the attacker's reach R (weapon tip distance with a lunge):
    - **Out of distance:** gap > R + one step.
    - **Striking distance:** R − 20 cm to R.
    - **Close:** gap < 0.6 R.
- **Tempo of actions.**
  - Saber: actions 2.5 ± 0.6 s, breaks 16.5 ± 2.7 s.
  - Foil actions 5.2 s; épée 12.7 s.
  - Work-to-rest ratios 1:1 to 1:3 (Aquili 2013; Wylde 2013; both via Chen).
  - Elite women's foil: high-intensity movements average 0.7 s (Wylde).
  - Boxing clinches total 11–20 s per round (Dunn 2017).
  - These support fighting.md's 1.5–4 s exchanges separated by 4–10 s of manoeuvring.
- **Deciding when to move (est., from the coaching sources' logic):**
  - **Step in** (gathering step or advance-lunge) when the opponent is retreating, is mid-step (his moving foot unweighted), is mid-recovery, or has his weapon out of line. Never start an entry from a crossed or narrowed stance.
  - **Break** (retreat 1–2 steps of 30–40 cm) after every exchange of 1–4 actions, or when the opponent's lead foot crosses into the "close" band without being hit.
  - **Circle** toward the opponent's shield side when the gap is at striking distance and neither attacks for over 1.5 s.
  - **Hold distance:** match the opponent's step within 150–250 ms. The follower mirrors his lead.
  - **Silver's pattern:** close with a gathering step, strike, and "fly out" at once ([Wikipedia](https://en.wikipedia.org/wiki/George_Silver)). Suits the thraex.

---

## 6. Contact and wrestling

### 6.1 Ancient evidence

- **P.Oxy. III 466** (2nd century AD; Poliakoff 1987 translation via [Wiktenauer](https://wiktenauer.com/wiki/P.Oxy._III_466)). It is a coach's list of commands, each ending *plexon* ("fight it out" / "mix it up"):
  - "You stand up to his side, attack with your foot."
  - "You sweep and knock his foot out."
  - "With your right arm take a headlock."
  - "You get under his hold. You step through."
  - "You underhook with your right arm… attack the side with your left foot. You push away with your left hand."
  - "Throw your foot forward. You take a hold around his body."
  - "Force his head back… bracing your foot."
  - For animation this means: side positioning, foot sweeps, underhooks, headlocks and step-through throws. All standing, all at the hip-to-hip distance.
- **Roman shield work:**
  - Polybius (18.30): each legionary "occupies a space of three feet" (≈ 0.9 m), "as he has to cover his person with his long shield, turning to meet each expected blow" ([LacusCurtius](https://penelope.uchicago.edu/Thayer/E/Roman/Texts/Polybius/18*.html)).
  - Tacitus (*Agricola* 36): Batavian auxiliaries closed in and struck with their shield bosses to disfigure the Britons' faces; the Latin is damaged at this point ([Dickinson commentary](https://dcc.dickinson.edu/tr/tacitus-agricola/36)).
  - The Carnuntum *palus* for "body slams with the shield" and Junkelmann's lower-edge strikes are in fighting.md.
- **Medieval sword and buckler and longsword:**
  - I.33's *schiltslac* (shield-blow) is a forceful punch into the opponent's weapons from a bind, displacing them and stunning him (Pleasant, [ARMA](https://thearma.org/essays/falling-under-sword-and-shield.html), search summary). Most I.33 counters aim at a bind followed by a shield-strike.
  - *Durchlaufen* (running through) is a Liechtenauer longsword term, not an I.33 one. Ringeck's gloss: seize the raised sword arm, "pass all the way under his raised right arm so that you reach his back", take his right leg and throw him over yourself ([Ringeck, ARMA](https://www.thearma.org/Manuals/Ringeck.htm)).
- **Falls in the art.** The Zliten mosaic and the Borghese mosaic show the fallen and the dead (fighting.md §4). Tuck's third phase of fights is grappling with shields dropped.
  - Vase and relief studies with measurable poses: not researched in depth here (gap).

### 6.2 Shove and loss of balance

- **The condition for stability** ([Hof, Gazendam & Sinke 2005, J Biomech 38:1–8](https://braceworks.ca/wp-content/uploads/2016/05/hof-condition-for-dynamic-stability.pdf)):
  - The extrapolated centre of mass is XcoM = x + v/ω₀, where ω₀ = √(g/l) and l is the pendulum length.
  - The margin of stability is the distance from XcoM to the edge of the base of support. When it goes negative, a step is required.
  - Rig (est.): l ≈ 0.90 m in a crouch, so ω₀ ≈ 3.3 s⁻¹. Each 1 m/s of centre-of-mass velocity moves the XcoM 30 cm.
- **Balance edges for the stances in section 1 (est.):**
  - Sagittal edge (toward the rear heel or the front toes): half the stance length plus 5 cm, so 30–36 cm.
  - Lateral edge: half the lateral offset plus 5 cm, so 12–15 cm.
  - **A gladiator is 2.5 times easier to topple sideways than front to back.** This is why stance width matters.
- **Measured limits:**
  - Young women recovered from a forward lean of up to **30.7°** with a single step (PubMed 10026662, search summary).
  - Six young adults managed 30–33° with about 80 ms reaction ([ISB 2005 abstract](https://media.isbweb.org/images/conf/2005/abstracts/0401.pdf), search summary).
  - Waist pulls: young adults stepped in 40% of trials and older adults in 69%. The threshold falls as pull velocity rises (Mille et al. 2003, J Neurophysiol 90:666, search summary).
  - Experiments found no impulse threshold in N·s (gap); section 6.6 derives one.

### 6.3 Recovery steps

- **Timing.** Lean-and-release at 10–14% of body weight, 19 young adults ([Saumur 2020, bioRxiv](https://www.biorxiv.org/content/10.1101/2020.05.10.068957.full.pdf)):
  - Step onset 113–119 ms.
  - Foot-off 306–350 ms (faster for larger perturbations).
  - Swing 168–179 ms.
  - Restabilised after 1.74–2.14 s.
- **Strategy.**
  - Young adults typically answer a lateral loss of balance with a single sidestep. Older adults take several, starting with a crossover ([PMC6501204](https://pmc.ncbi.nlm.nih.gov/articles/PMC6501204), search summary).
  - Successful recoveries from larger perturbations used shorter step times and longer steps (Manitoba thesis, search summary).
- **Step length:** no number found (gap). **Est.:** 0.4–0.9 L (35–80 cm), scaled with the XcoM overshoot.

### 6.4 Trips, sweeps and the clinch

- **Sweep:** P.Oxy. 466's "sweep and knock his foot out". Removing a foot halves the base of support while the centre of mass keeps its velocity.
  - Est.: a sweep succeeds if it hits the foot within 150 ms of that foot taking weight, or while it is unweighted, mid-step.
  - The victim either catches with the other foot within 350 ms or falls.
- **The netted secutor (est.):** a net over the shield arm plus a yank on the rope gives a lateral pull on the shoulder, his weakest direction (6.2).
- **Clinch:**
  - Boxing clinches total 11.1, 17.1 and 19.8 s per round, increasing with fatigue (Dunn 2017).
  - **Est. posture:**
    - Chests 0–20 cm apart, heads beside each other.
    - One underhook and one overhook (as in P.Oxy. 466).
    - Feet staggered and wider: 0.8 L along the line, 0.5 S across.
    - Knees 30–40°, hips back.
    - Each bout of clinching lasts 1–4 s.
  - **Shield types (est.):** the shield and boss press shield-to-shield or shield-to-chest, with the sword arm working over or around the rim (fighting.md P1).

### 6.5 Falls and getting up

- **Falls** (Hsiao & Robinovitch 1998, *J Biomech* 31:1–9, search summary):
  - About **700 ms** from loss of balance to ground impact. A review gives 715–1200 ms (search summary).
  - Protective movements begin about 300 ms after the onset.
  - The wrist lands an average **38 ms** from the pelvis.
  - Lateral falls bring trunk rotation, which keeps the hip off the floor.
- **Judo breakfalls.** Both novices and experienced judoka flex the neck and trunk to keep the head off the mat (Koshida et al., [ISBS](https://ojs.ub.uni-konstanz.de/cpa/article/view/5732), search summary). No millisecond timings found (gap).
- **Getting up.**
  - Median rise time is **3.7 s** for younger and 5.7 s for older adults ([EPFL model study](https://infoscience.epfl.ch/record/219346), search summary).
  - Mean 4.1 ± 1.1 s for adults aged 50–90 (search summary).
- **Fall sequence (est.):**
  1. Stumble steps, if any.
  2. Knees flex to 60–90°.
  3. Pelvis drops and hits the ground.
  4. Back or side lands as the trunk rolls.
  5. Arm or shield edge lands within ±40 ms of the pelvis.
  6. Helmet stays off the ground (neck flexion).
- **Get-up sequence (est.):** roll to the side or front, hand (or shield rim) and knee down, half-kneel with the lead foot planted, then stand.

### 6.6 Contact parameters (all est. unless sourced)

**Assumptions.** Masses including kit (fighting.md loads): heavy 88 kg, medium 85 kg, light 78 kg. Impulse thresholds are J = m × v, with v from the XcoM model in 6.2.

| Parameter | Heavy shield | Medium shield | Light (retiarius) |
|---|---|---|---|
| Feet-in-place limit, frontal push (velocity / impulse) | 1.2 m/s / 105 N·s | 1.1 m/s / 95 N·s | 1.0 m/s / 77 N·s |
| Feet-in-place limit, lateral push | 0.50 m/s / 44 N·s | 0.46 m/s / 39 N·s | 0.40 m/s / 31 N·s |
| Stumble (recovery step required) | Above 60% of the limit | Above 60% | Above 50% (steps willingly) |
| Fall | Above 2.5× the limit, or a blocked, netted or swept step | Above 2.5× | Above 3× (better recovery) |
| Bracing bonus (rear knee 40°, weight back) | Frontal limit ×1.4 | ×1.25 | ×1.1 |
| Recovery steps | 1 (≤1.5× limit), 2–3 above | 1–2 | 1–3, longer |
| Recovery step: onset / foot-off / swing (sourced) | 115 / 330 / 175 ms, +20% for kit | +10% | As sourced |
| Recovery step length | 35–60 cm | 40–70 | 45–80 |
| Restabilisation (sourced 1.7–2.1 s) | 2.0–2.5 s | 1.8–2.2 | 1.5–2.0 |
| Fall: balance loss to pelvis impact (sourced ≈700 ms) | 650–750 ms (heavier, less arm control) | 700–800 | 750–900 (more protective movement) |
| Fall: pelvis to back or side contact | 150–250 ms | 150–250 | 150–250 |
| Fall: hand or shield to pelvis offset (sourced 38 ms) | ±40 ms | ±40 | ±40 |
| Lie still before rising | 0.5–2 s | 0.5–2 | 0.3–1 |
| Get-up (sourced 3.7 s young median) | 4.5–6.0 s (shield-hampered) | 4.0–5.0 | 2.5–3.5 |
| Clinch bout length | 1–4 s; up to 1.5 s for a shield bind | 1–3 s | 0.5–2 s (escapes) |
| Shield push: chamber / drive / recover | 0.10 / 0.25–0.40 / 0.30 s | 0.10 / 0.25 / 0.25 s | — |
| Shield push: distance and force | 25–30 cm shield + 20–25 cm pelvis, 300–600 N (about 90–200 N·s) | 20–25 cm, 200–400 N | — |
| Victim of a shield push (reaction) | Gives 10–20 cm | Gives 15–25 cm, one step | Gives 40–60 cm, 1–2 steps or a fall (fighting.md S4) |

---

## 7. Parameters for the code

**Conventions.** L = 88 cm. Times are for a fresh fighter; apply the fighting.md fatigue factor. "Lead" means the left foot for right-handers.

| Parameter | Heavy shield (murmillo, secutor, provocator) | Medium shield (thraex, hoplomachus) | Light (retiarius) |
|---|---|---|---|
| Stance length along line, heel to heel | 60–65 cm (0.70 L) | 55–70 cm (0.62–0.8 L) | 50–60 cm (0.6 L) |
| Lateral offset | 20–25 cm | 18–22 cm | 15–20 cm |
| Foot yaw to line: front / rear | 0–15° / 45° | 0–20° / 45–60° | 0–20° / 45–70° |
| Knee flexion: front / rear | 35° / 30° | Thraex 40/35°; hoplomachus 30/25° | 20–25° |
| Pelvis height drop from standing (88 cm) | 10 cm (secutor 12) | 12 cm (thraex), 8 cm (hoplomachus) | 4 cm |
| Weight on front foot at rest | 55% | 50% | 45% |
| Heels | Front flat; rear 1–3 cm up | Rear 2–4 cm up | Both 1–3 cm up |
| Step-drag lead step | 20–30 cm | 25–35 cm | 30–45 cm |
| Lead swing / follower time | 220–280 / 180–250 ms | 180–240 / 150–200 ms | 150–200 / 120–170 ms |
| Lateral step | 15–25 cm | 20–30 cm | 25–40 cm |
| Swing arc height (toe) | 1–2 cm | 1.5–3 cm | 2–4 cm (running 6–10) |
| Pelvis bob per step | 1.0–1.5 cm | 1.5–2.5 cm | 2–4 cm |
| Bounce share of idle time | 0–5% | 20% | 50% at 2–2.5 Hz |
| Max foot yaw per step | 20° | 30° | 45° |
| Pivot on lead ball | 30–45° in 350 ms | 45–60° in 300 ms | 60–90° in 300 ms |
| Lunge length (lead-foot travel) | 40–50 cm (0.45–0.55 L) | 50–70 cm (0.55–0.8 L) | 60–90 cm (0.7–1.0 L) |
| Lunge time (lead lift to landing) | 350–450 ms | 300–400 ms | 280–380 ms |
| Lunge front knee at landing | 60–70° | 70–85° | 80–90° |
| Lunge rear knee | 30° → 10–15° | 35° → 10° | 25° → 5° |
| Hand lead over foot | 50–80 ms | 50–80 ms | 70 ms |
| Recovery to guard | 450–600 ms | 380–500 ms | 300–450 ms |
| Advance-lunge (gather or step, then lunge) | 0.70–0.85 s, no pause | 0.60–0.75 s | 0.55–0.70 s; balestra allowed |
| Passing step | Only to close contact or a bind | Hoplomachus allowed; thraex rarely | Allowed (50–70 cm, 350–450 ms) |
| Switch step | Forbidden | Forbidden | Allowed |
| Weight shift before lift | 120–150 ms | 100–130 ms | 80–110 ms |
| Micro-adjust interval | 1.5–2.0 s | 1.0–1.5 s | 0.8–1.2 s |

All values in this table are estimates except where section 1–6 sources are cited.

**Rules the planner must enforce**

1. **Lead foot.** Shield-side foot forward: left for right-handers, right for a *scaeva*. Shield types never end a move with the sword-side foot forward unless they are in a bind or a body slam. The retiarius leads with the *galerus* side (left) by default and may switch.
2. **Order of feet.** The foot nearest the direction of travel moves first: lead foot first going forward, rear foot first going back, and the side-of-travel foot first going sideways. Passing steps are the only exception.
3. **No crossing.** In the fighter's frame the feet keep their order. Lateral offset ≥ 10 cm, and the lead foot's x minus the rear foot's x ≥ 30 cm, except during a pass. If the swing foot's path would cross the other foot's line, reject the step.
4. **Separation limits.** Along the line, 30 cm ≤ heel-to-heel ≤ 0.8 L at rest and ≤ 1.0 L (heavy) or 1.3 L (light) at full lunge. Laterally, 10–40 cm. After any step the stance must return to within ±15% of the archetype's rest values within 2 steps.
5. **Planted feet never slide.**
   - A foot carrying more than 20% of body weight is locked in position. It may only yaw about its ball during pivots, hip turns or the rear-foot turn-in of a thrust.
   - The follower in a step-drag slides only after it has been unweighted.
   - Foot IK targets are fixed in world space during stance.
6. **Weight before motion.** The centre of mass moves toward the stance foot before any lift (4.2). The pelvis leads the step by 50–100 ms.
7. **Contact type.** Step-drag lands ball-first; the lunge lands heel-first; the kendo-style strike step lands flat. The arc height comes from the table.
8. **Balance check every frame.** Compute XcoM. If it leaves the base of support, trigger a recovery step (section 6), not a scripted move.
9. **One action per step.** Do not start a new step while the follower foot is still in swing. Maximum of 3 steps per second.

---

## 8. Gaps: no number found

- **Shoulder width.** Boxing stance width as a measured fraction of leg length or shoulder width: only "shoulder width".
- **Fencing stance.** No measured stance width or foot angles.
- **Rotation angles.** No pelvis or trunk axial rotation in degrees during a punch or thrust.
- **Step durations.**
  - No advance or retreat step durations for boxing or fencing; only the 205 ms retreat contact.
  - No lunge recovery time.
- **Unmeasured steps.** No step lengths or timings for the balestra, switch step, pendulum step, or passing, gathering and triangle steps.
- **Bounce.** No frequency in Hz.
- **Centre-of-mass height.** No vertical COM or pelvis bob during combat footwork. The walking value of 4–5 cm is unverified here.
- **Contact and falls.**
  - No push-impulse thresholds in N·s.
  - No recovery-step lengths.
  - No judo breakfall durations.
- **Vase and relief evidence.** No measurable poses from Greek and Roman wrestling art (not researched in depth).
- **Not read in full.** Kendo and Lenetsky's punch-phase durations exist in papers I could not read: Murase 2017 (PDF unreadable), and Lenetsky et al. 2020 (JSCR 34:1040, abstract only).
