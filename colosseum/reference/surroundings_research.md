# Colosseum surroundings: research notes (c. 130 AD and today)

Compiled 2026-12-15. Facts only, no modelling. Every figure carries its source URL. Anything I could not source is marked **estimate**.

`surroundings.json` is the source now, corrected by hand since (areas, roads, trees and six of the thirteen landmarks). The script that
first wrote it from these notes (`tools/make_surroundings.py`) was removed on 2026-12-24: running it would have undone the
corrections. Edit the JSON.

## Coordinate frame and method

- Origin: 41.89021 N, 12.49223 E. x = east (m), y = north (m). Conversion: 1e-5 deg lat = 1.112 m, 1e-5 deg lon = 0.829 m.
- Bearings are degrees clockwise from true north. "Axis 110°" means the line runs 110°/290°.
- Positions marked "OSM" are my own measurements. I downloaded OpenStreetMap data for the bbox 12.4870–12.4975 E, 41.8870–41.8935 N on 2026-12-15 (https://api.openstreetmap.org/api/0.6/map?bbox=12.4870,41.8870,12.4975,41.8935, data © OpenStreetMap contributors, ODbL). For each polygon I took the area centroid and the principal axes of the outline. OSM outlines are traced from aerial imagery, so expect a few metres of error.
- The OSM Colosseum outline (https://www.openstreetmap.org/relation/1834818) puts the building's true centre about 9 m east of the stated origin (best estimate (+9, −2), uncertain by ±5 m; OSM measurement). The south outer ring is missing, so the outline is not a full ellipse. All coordinates below use the stated origin, not the corrected centre.

## 0. Colosseum major axis (coordinator's request)

| Quantity | Value | Source |
|---|---|---|
| Bearing of the major axis towards its eastern end | **≈ 109° (ESE), range 107–111°** | OSM measurement of https://www.openstreetmap.org/relation/1834818. Fitting principal axes to the outline gives 107.1°. An ellipse fit gives 109.0° on the whole outline and 110.7° on the intact northern outer wall only. The farthest pair of outline vertices (41.8905833 N 12.4913001 E and 41.8899595 N 12.4934278 E, 189.5 m apart) gives 111.5°. |
| Major × minor axis | 188 × 156 m | https://the-colosseum.net/wp/?p=67 (quoted in search results). OSM measures the major axis at 189 m. |

I found no published survey that gives the azimuth in degrees. Literature describes it only in words, and the words conflict (WSW–ESE vs NW–SE). Treat 109° ± 3° as a measurement, not a published figure.

## Summary table of positions

| Item | Centre (x, y) m | Dist / bearing from origin | Orientation | Main dimensions | Period |
|---|---|---|---|---|---|
| Meta Sudans (footprint) | (−129, −15) OSM | 130 m / 263° | circular | pool Ø 16 m in the past, footprint Ø 25 m today, central body Ø 7 m, h 17 m | both (ruin marked today) |
| Colossus base | (−103, +73) OSM | 126 m / 306° | footprint axis ≈ 110° (OSM) | 16.5 × 13.8 m footprint (OSM); pedestal h 11 m | 130 AD statue; today foundations |
| Temple of Venus and Roma (temple centre) | (−205, +68) **estimate** from OSM | 216 m / 288° | axis ≈ 110° (OSM colonnades) | platform 145 × 100 m; temple 110 × 53 m | both |
| Arch of Constantine | (−130, −50) OSM | 139 m / 249° | long axis 103°; faces 13° and 193°; passage runs 13°/193° | 25.9 w × 21 h × 7.4 d m | today only (315 AD) |
| Arch of Titus | (−302, +51) OSM | 307 m / 280° | long axis 23°; passage runs 113°/293° along the Via Sacra | 13.5 w × 15.4 h × 4.75 d m | both (c. 81 AD) |
| Ludus Magnus (excavated part) | (+229, −9) OSM | 229 m / 92° | long axis 110° (OSM) | arena 63 × 42 m; excavated area 88 × 42 m (OSM) | both |
| Santa Francesca Romana | (−286, +107) OSM | 305 m / 291° | axis 111° (OSM) | 41 × 21 m footprint (OSM) | today |
| Metro B Colosseo (station node) | (−76, +118) OSM | 140 m / 327° | — | — | today |
| Metro C Colosseo–Fori Imperiali (stop) | (−161, +167) OSM | 232 m / 316° | — | box ≈ 32 m deep | today (2025) |

## 1. Meta Sudans

- **Position**: OSM ruin polygon "Meta sudans", https://www.openstreetmap.org/relation/1835448. Area centroid (−128.7, −15.1), i.e. 41.890075 N, 12.490677 E. The outline is circular, 24.7 m across. A grass area round it (excavation zone, https://www.openstreetmap.org/relation/1765421) measures 78 × 47 m, centred at (−121, −3). The fountain stands 35 m north of the Arch of Constantine's centre (OSM). Wikipedia gives 41.8900812 N, 12.4906909 E, which converts to (−128, −14) (https://en.wikipedia.org/wiki/Meta_Sudans).
- **Date**: Flavian. Built between 89 and 96 according to https://en.wikipedia.org/wiki/Meta_Sudans (the date is flagged as disputed there). A coin of Titus dated 80 AD already shows it (https://it.wikipedia.org/wiki/Meta_Sudans). It replaced an earlier Julio-Claudian fountain destroyed in the fire of 64 (same source). Standing c. 130 AD: yes.
- **Shape**: a marble-clad base cylinder, perhaps with niches, under a conical upper part topped by a flower or sphere (https://cultura.gov.it/luogo/parco-archeologico-del-colosseo-meta-sudans). Italian Wikipedia has the crowning piece as a bronze ball pierced with holes, out of which the water came (https://it.wikipedia.org/wiki/Meta_Sudans).
- **Water**: it "sweated": the water came out at the top and ran down the outside into the basin; no jet is recorded (https://en.wikipedia.org/wiki/Meta_Sudans; the pierced ball: https://it.wikipedia.org/wiki/Meta_Sudans).
- **Dimensions**:
  - Height: "17, o forse anche 18, metri" (https://it.wikipedia.org/wiki/Meta_Sudans). Up to 17 m in https://en.wikipedia.org/wiki/Meta_Sudans.
  - Circular basin Ø 25 m. Inside it, the masonry core has an outer shell of Ø 18 m around a central body Ø 7 m at the base, which carried a lead pipe of c. 90 cm (Molari, citing Panella 1996, https://amsacta.unibo.it/7948/1/molari-7948.pdf, pp. 5-6). The same paper also gives the core as "circa 18-20 metri di diametro alla base" (p. 3). Molari's paper argues that the monument was a water tower 45-50 m high, which nobody else holds; of his figures only the 7 m of the central body is used here, because the photographs below and the usual summaries ("17 metres high and 7 metres across") agree with it. The 18 m shell is not used.
  - English Wikipedia gives a basin 16 m wide and 1.4 m deep (https://en.wikipedia.org/wiki/Meta_Sudans). The 25 m above and the mapped footprint (24.7 m) are what can be seen today, and the Ministry's page says a concentric perimeter was added in the 4th century (see Today). **Inference, not stated in any source read**: the two widths are two phases, the Flavian pool of about 130 AD 16 m across and 1.4 m deep, the 25 m ring its enlargement in the 4th century. The model follows this: 16 m in the past, the 25 m footprint in the ruin.
  - **Not recorded** in anything read: how the height splits between drum and cone, the drum's width, the number and size of the niches, any statues in them, the mouldings, the parapet, the colour. All of these are **estimates** in the model.
- **Later history**: the concrete core still stood over 9 m high into the 20th century (https://en.wikipedia.org/wiki/Meta_Sudans). It was demolished in 1936 for the Via dei Trionfi works, when it was a ruin about 4 m high (https://it.wikipedia.org/wiki/Meta_Sudans). The cultura.gov.it page instead links the demolition drawings to 1933 (https://cultura.gov.it/luogo/parco-archeologico-del-colosseo-meta-sudans). Panella (Sapienza) excavated the site in 1986–2003 (https://it.wikipedia.org/wiki/Meta_Sudans).
- **Today**: only the foundations of the circular basin are visible, plus a concentric perimeter added in the 4th century (https://cultura.gov.it/luogo/parco-archeologico-del-colosseo-meta-sudans). The monument "è ricordata solo con un'impronta rasoterra" (a ground-level footprint) after the recent excavations (https://amsacta.unibo.it/7948/1/molari-7948.pdf, p. 2). The area has been pedestrian since the 1997–98 works (https://en.wikipedia.org/wiki/Meta_Sudans).
- **Pictures looked at** (2026-12-16; downloaded copies kept outside the repository, their sources' licences not recorded, so none is in `reference/images/`):
  - Two photographs of the stripped core as it stood in the 1860s, one of 1860 and one of 1865 (Altobelli and Molins): a truncated cone of brick-faced concrete rising in four or five slightly offset tiers, a vertical slot down one side (the shaft of the supply pipe), and the low circular kerb of the basin in the ground round it.
  - Piranesi's view of 1756: the ruin taller and overgrown, the shaft labelled "Vacuo del tubo".
  - A sestertius of Titus, 80–81: left of the amphitheatre a slender tapering cone with a finial, on a base.
  - A modern reconstruction picture on Wikimedia (author not known), used for the general arrangement only: a low drum with niches between pilasters and a cornice, a tall cone in banded courses, a finial, a wide shallow basin with a low rim in a paved ring. Its statues were not copied.
- **Measured on those pictures** (by hand, on the photographs' left edge, the core's base taken as the recorded 7 m): the stump stood about 8.5 m high (the "over 9 m" above is the same order); its tiers are each about 1.9 m high and set back some 15–20 cm; its radius falls from 3.5 m at the ground to about 2.3 m at the top, a batter of about 8° a side with the set-backs. On the coin the base is about a fifth of the whole height and the cone 2.7 times as high as it is wide at its foot; the die is some 2 mm high there, so the slenderness is the engraver's.
- **As modelled** (`blender/meta_sudans.py`, data in `reference/surroundings.json`; heights above the valley's paving): 17.0 m to the top of the finial's seat, 18.1 m to the top of the ball. Pool 16.0 m across inside a marble parapet 0.50 m high, water 0.26 m above the paving, the floor 1.4 m below the water. A drum 8.8 m across standing in the pool on a plinth, with an Attic foot, eight round-headed niches (1.5 m wide, 2.0 m high, 0.6 m deep, empty; a sill, imposts and an archivolt of two faces) between Tuscan pilasters, and a cornice whose top is 4.70 m up and whose drip edge is 9.8 m across. Above it a straight cone, 7.0 m across at its foot and 1.0 m under the seat, in 18 courses of 0.64 m, set back 4 cm after every third, so its bands are 1.93 m high like the stump's tiers. A gilded bronze ball 1.0 m across with 36 small round spouts in four rows, the water spilling from them over the ball and the seat. Recorded: the 17 m, the 7 m, the 16 m and 1.4 m of the pool, niches as a possibility, the ball. Estimates: everything else, including the 8.8 m and 4.70 m of the drum, the eight niches and their dressing, the Tuscan order of the pilasters, the spouts' number and the ball's size.
- **How the model sits on the photographs**: the stump of the 1860s fits inside it everywhere, with 0.3 m of cladding to spare at the stump's top and 0.6 m at the cone's foot. The stump's batter (8°) is less than the cone's taper (14.5° a side), so the cladding would have been thinner higher up; a taller drum, such as the Wikimedia picture's (about 5.5 m), would fit the stump more evenly (0.44 m at the stump's top instead of 0.30). Weighed and not done (2026-12-16): on the coin the base is 22% of the whole height (12 of 55 px); the model's is 26% with the drum at 4.70 m and would be 30% at 5.5 m, further from the coin.

## 2. Colossus of Nero / Sol

- **Position after Hadrian's move**: the OSM polygon "Base del Colosso di Nerone" (https://www.openstreetmap.org/way/709011412) has centroid (−102.6, +73.3), i.e. 41.890869 N, 12.490992 E, and a footprint of 16.5 × 13.8 m with long axis ≈ 110° (OSM measurement). Ancient description of the spot: "between the northeast stair [of the Venus and Roma platform] and the Amphitheater" (https://www.open.edu/openlearn/history-the-arts/hadrians-rome/content-section-5.6). The Wikipedia coordinate (41.89111 N, 12.49139 E) converts to (−70, +100) and is a rough point, not the base (https://en.wikipedia.org/wiki/Colossus_of_Nero).
- **Move**: about 128, by the architect Decriannus with 24 elephants, to clear the site for the Temple of Venus and Roma (https://en.wikipedia.org/wiki/Colossus_of_Nero). The Chronicon Paschale dates the removal to 130, which scholars adjust to about 128 (https://www.open.edu/openlearn/history-the-arts/hadrians-rome/content-section-5.6). Italian Wikipedia says about 127 (https://it.wikipedia.org/wiki/Colosso_di_Nerone). So in 130 AD the statue stands on the new base.
- **Statue height**:
  - Pliny: 110 Roman feet = 33.5 m. Suetonius: 120 ft = 36.6 m. Chronograph of 354: 102 ft = 31.1 m (https://it.wikipedia.org/wiki/Colosso_di_Nerone).
  - English Wikipedia: 30 m, Pliny's 106.5 RF = 30.3 m, "other sources claim up to 37 m" (https://en.wikipedia.org/wiki/Colossus_of_Nero).
  - Albertson's estimate: c. 31.5 m (https://www.roger-pearse.com/weblog/2015/04/04/photos-of-the-base-of-the-colossus-of-nero-and-mussolinis-alterations-to-the-colosseum-area).
- **Pedestal**: 11 m high (https://it.wikipedia.org/wiki/Colosso_di_Nerone). It was brick-faced masonry, once marble-clad (https://en.wikipedia.org/wiki/Colossus_of_Nero). I found no published plan dimensions, so use the OSM footprint of 16.5 × 13.8 m.
- **Pose**: right arm stretched forward, in later times resting on a rudder. Left arm bent, holding a globe. On the head, a crown of seven rays, each 6 m long (https://it.wikipedia.org/wiki/Colosso_di_Nerone). Vespasian added the radiate crown and made it Sol (https://en.wikipedia.org/wiki/Colossus_of_Nero). Hadrian altered it to represent Sol (https://www.open.edu/openlearn/history-the-arts/hadrians-rome/content-section-5.6). Which way the statue faced: **estimate** (not found).
- **Later history**: the pedestal remains were removed in 1936 on Mussolini's orders. The foundations were excavated in 1986 and can be seen (https://en.wikipedia.org/wiki/Colossus_of_Nero).
- **Today**: inside the footprint, OSM maps a fenced plot of about 9 × 8 m (https://www.openstreetmap.org/way/719486338) holding three trees, at (−105, 75), (−103, 73) and (−100, 72). Two more trees stand just east, at (−91, 67) and (−87, 65) (OSM tree nodes 6754330447–6754330451). So the spot is a small planted, fenced square, which matches your "square of trees". I found no written source describing it beyond OSM.

## 3. Temple of Venus and Roma

- **Position and orientation**:
  - OSM site polygon (https://www.openstreetmap.org/relation/1841091): centroid (−202, +66), outline 165 × 123 m. That outline covers the whole platform area, not the temple alone.
  - Temple axis ≈ 110°, parallel to the Via Sacra. I measured it from the OSM row of 8 re-erected columns of the south colonnade, running from (−211, 30) to (−180, 19), which gives 109.5°, and from the north arcade line, which gives 110.8°.
  - Temple centre ≈ (−205, +68): **estimate**, from the midline between those two rows.
- **Platform**: about 145 × 100 m, running from the summa Sacra Via almost to the Colosseum. Its eastern edge stood almost 8 m above the platea near the amphitheatre; its western edge only 2.50 m above the Sacra Via (https://www.open.edu/openlearn/history-the-arts/hadrians-rome/content-section-5.6). Wikipedia also gives 145 × 100 m (https://en.wikipedia.org/wiki/Temple_of_Venus_and_Roma).
- **Temple**:
  - 110 × 53 m and 31 m high counting the statues, with 10 columns on the short sides and 22 on the long sides, each 1.8 m wide (https://en.wikipedia.org/wiki/Temple_of_Venus_and_Roma).
  - Decastyle and pseudodipteral, with 20 columns on each long side (this conflicts with Wikipedia's 22), on a crepis of seven steps. Two nearly square cellae of about 25.70 m a side stand back to back. Walls up to 2.30 m thick. Central nave about 17.2 m wide. The temple sits about 19 m from either long side of the platform (https://www.open.edu/openlearn/history-the-arts/hadrians-rome/content-section-5.6).
  - Venus's cella faces east towards the Colosseum and Roma's faces west over the Forum (https://en.wikipedia.org/wiki/Temple_of_Venus_and_Roma).
- **Porticoes**:
  - North portico: 5.90 m deep, one row of grey granite columns, 13.00 m from the temple.
  - South portico: 7.60 m wide, two rows of columns, 11.00 m from the temple.
  - Portico column bases about 1.18 m across, with a five-bay pavilion in the middle of each portico.
  - Source: https://www.open.edu/openlearn/history-the-arts/hadrians-rome/content-section-5.6
- **Dates**:
  - Begun 121, inaugurated 135, finished 141 (https://en.wikipedia.org/wiki/Temple_of_Venus_and_Roma).
  - The Park gives inauguration in 136 or 137 and completion in 141 (https://colosseo.it/en/marvels/temple-of-venus-and-roma/).
  - OpenLearn: precinct probably consecrated in 121, construction probably begun 125–126 (earliest brick stamps 123), decastyle temple first on coins after 132, finished in every detail only under Antoninus Pius (coins 141–143) (https://www.open.edu/openlearn/history-the-arts/hadrians-rome/content-section-5.6).
- **State c. 130 AD**: **estimate**. Platform built and Colossus moved by about 128. Temple under construction, with cella walls and colonnades probably rising but unfinished, roof probably not yet on. No source states the exact state in 130.
- **Later history**: after the fire of 307, Maxentius rebuilt the temple with a coffered vault and doubled walls (https://en.wikipedia.org/wiki/Temple_of_Venus_and_Roma).
- **Today**:
  - Most of the remains are built into Santa Francesca Romana. Wikipedia says the cella of Roma became the church's bell tower after the 1612 rebuild (https://en.wikipedia.org/wiki/Temple_of_Venus_and_Roma).
  - The Park instead says only the apse remains of the Venus cella (the one facing the Colosseum), while an oratory was built in the Roma cella in the 8th century. That oratory became Santa Maria Nova, and from the 15th century Santa Francesca Romana (https://colosseo.it/en/marvels/temple-of-venus-and-roma/). The two sources disagree on which cella is which; check on site photos.
  - Porphyry columns were re-erected and the floor restored in 1932–35 under Bartoli. Latest restoration ran Sep 2020 – Jul 2021 (https://colosseo.it/en/marvels/temple-of-venus-and-roma/).
  - Grey granite columns mark the platform perimeter facing the Colosseum (https://colosseo.it/en/?p=5510).
  - Santa Francesca Romana: footprint centred at (−286, +107), 41 × 21 m, axis 111° (OSM, https://www.openstreetmap.org/relation/1841087). Bell tower: Romanesque, 12th or 13th century (sources conflict). Façade 1615 by Carlo Lambardi (https://en.wikipedia.org/wiki/Santa_Francesca_Romana,_Rome). Bell tower height: not found.
  - Planting: OSM maps a row of 13 Italian cypresses (Cupressus sempervirens) along the south edge of the platform, from (−187, 2) to (−248, 25), bearing ≈ 110° (OSM tree nodes 1499012851–1499013000). It also maps a grid of small 2 × 2 m features across the platform, tagged ruins. Whether these are hedge blocks marking column positions is **estimate** (not confirmed).

## 4. Arch of Constantine (present only)

- **Position**: (−129.6, −49.8), i.e. 41.889762 N, 12.490667 E. OSM footprint 25.4 × 6.9 m, long axis 103° (https://www.openstreetmap.org/way/23590989). Wikipedia gives 41.88972 N, 12.49083 E, which converts to (−116, −54) (https://en.wikipedia.org/wiki/Arch_of_Constantine).
- **Dimensions**: 21 m high, 25.9 m wide, 7.4 m deep. Central archway 11.5 m high × 6.5 m wide. Side archways 7.4 × 3.4 m. Dedicated 315 (https://en.wikipedia.org/wiki/Arch_of_Constantine).
- **Orientation**: it spans the Via Triumphalis between the Colosseum and the Palatine. The north face looks towards the Colosseum, the south face towards Via di San Gregorio (https://en.wikipedia.org/wiki/Arch_of_Constantine). Facades face ≈ 13° (NNE) and 193° (SSW). The passage runs 13°/193°, in line with Via di San Gregorio's axis of 12° (OSM).

## 5. Arch of Titus, Via Sacra, Ludus Magnus, Ludus Matutinus

- **Arch of Titus**:
  - Position (−302.2, +51.4), i.e. 41.890672 N, 12.488584 E. OSM footprint 14.4 × 6.8 m, long axis 23° (https://www.openstreetmap.org/way/23913953).
  - 15.4 m high, 13.5 m wide, 4.75 m deep. Archway 8.3 m high × 5.36 m wide. Built c. 81 AD. Restored by Valadier in 1821 (https://en.wikipedia.org/wiki/Arch_of_Titus).
  - Facades face ≈ 113° (towards the Colosseum) and 293° (towards the Forum), from the OSM footprint.
- **Via Sacra**: the OSM segments between the Arch of Titus and the Colosseum run at a bearing of 110–111° (ways 1543173033, 27350506, 1236900617/18). Coming from the Forum it climbs to the summa Sacra Via at the Arch of Titus, then runs ESE down along the south edge of the Venus and Roma platform to the Meta Sudans. OSM traces it from (−302, 51) to about (−158, −3). The route past the platform is OSM; the gradient is **estimate**.
- **Ludus Magnus**:
  - Position of the excavated area: centroid (+228.6, −8.5), i.e. 41.890133 N, 12.494987 E. OSM outline 88 × 42 m, long axis 110° (https://www.openstreetmap.org/relation/1894844). It lies directly east of the Colosseum (https://en.wikipedia.org/wiki/Ludus_Magnus).
  - Only the northern half is exposed: dug up in 1937 and laid out in 1957–61 (https://it.wikipedia.org/wiki/Ludus_Magnus). The full complex's centre therefore lies south of the OSM centroid, roughly (+225, −25): **estimate**.
  - Arena: elliptical, about 63 × 42 m (https://en.wikipedia.org/wiki/Ludus_Magnus). It is a 1:2.5 scale copy of the Colosseum arena (https://it.wikipedia.org/wiki/Ludus_Magnus).
  - Seating about 3,000 (https://en.wikipedia.org/wiki/Ludus_Magnus); other authors say 1,200 (https://it.wikipedia.org/wiki/Ludus_Magnus).
  - The Marble Plan shows the whole as a rectangular court of about 60 × 90 m (quoted in search results from https://ancientromelive.org/ludus-magnus/; not checked against Richardson). Cells lined the porticoes (14 found, each about 20 m², per https://it.wikipedia.org/wiki/Ludus_Magnus).
  - Founded by Domitian, rebuilt by Trajan with the floor raised about 1.4–1.5 m (https://en.wikipedia.org/wiki/Ludus_Magnus). An underground passage to the Colosseum, found in 1939, was begun by Domitian and finished by Trajan and Hadrian (https://it.wikipedia.org/wiki/Ludus_Magnus). So in 130 AD the complex is in its Trajanic form.
  - The arena's axis probably parallels the 110° outline: **estimate**.
- **Ludus Matutinus**: possibly between the Temple of Divus Claudius on the Caelian and the vicus Capitis Africae. Elliptical cavea foundations were seen in 1938 (https://it.wikipedia.org/wiki/Ludus_Magnus). That puts it roughly 300–400 m S to SSE of the Colosseum: **estimate**.
- **Ludus Dacicus**: north of the Ludus Magnus, beyond the Via Labicana, between it and the Baths of Trajan, per the Marble Plan (https://it.wikipedia.org/wiki/Ludus_Magnus).
- **Ludus Gallicus**: location uncertain (https://it.wikipedia.org/wiki/Ludus_Magnus).

## 6. Terrain

| Feature | Height (m a.s.l.) | Direction / distance from origin | Source |
|---|---|---|---|
| Colosseum Flavian ground level ("quota d'imposta") | ≈ +23 | at origin | Park press release 2026, https://colosseo.it/sito/wp-content/uploads/2026/03/Comunicato-Stampa_ambulacri-Colosseo.pdf |
| Modern ground, south side of Colosseum | 0.2–1.0 m above the Flavian level (later deposits of 20 cm to 1 m over 3,000 m² removed 2021–24; new travertine paving at the ancient level 2024–26 marks the two missing outer ambulacra) | south sector | same PDF |
| Valley level before the Colosseum | Nero raised it by 4 m after 64 AD | — | https://www.dima.uniroma1.it/dima/sites/default/files/allegati_notizie/Colosseum_valley.pdf |
| Venus and Roma platform, east edge | ≈ 8 m above the platea, so ≈ +31: **estimate** derived from the +23 above | 216 m / 288° (W–WNW) | https://www.open.edu/openlearn/history-the-arts/hadrians-rome/content-section-5.6 |
| Summa Sacra Via (Velia saddle) at the Arch of Titus | ≈ 28 (a 1908 grave near the arch lay at ~28 m a.s.l.); platform west edge 2.5 m above it | 307 m / 280° | https://en.wikipedia.org/wiki/Velian_Hill ; OpenLearn above |
| Velia (ridge between Palatine and Oppian) | "alta circa 40 metri" (datum unclear); largely cut away in the 1930s for Via dei Fori Imperiali | W–NW, 200–350 m | https://it.wikipedia.org/wiki/Velia_(colle) |
| Palatine | 51 | summit (Domus Augustana) 417 m / 244° (WSW); NE edge (Vigna Barberini) 295 m / 257° | https://it.wikipedia.org/wiki/Palatino ; positions OSM relations 1805347, 1836975 |
| Caelian | "quasi 50 m" inside Villa Celimontana | S to SSE. The slope starts right behind Via Celio Vibenna. SS Giovanni e Paolo area about 330 m / 185°; Villa Celimontana about 515 m / 151° | https://it.wikipedia.org/wiki/Celio ; positions **estimate** |
| Oppian (Esquiline spur) | ≈ 51–55 in the park: **estimate** (EU-DEM 25 m, surface model). Esquiline highest point 65 m (unverified mirror) | NE to ENE. Park core and Baths of Trajan about 400 m / 60–75° | EU-DEM via https://api.opentopodata.org/v1/eudem25m ; https://wikiwand.com/de/Esquilin ; OSM https://www.openstreetmap.org/way/23578480 |

Other terrain notes:

- **DEM spot checks**: the DEM is a surface model and reads high in built-up areas. It gave 29.9 m at the Meta Sudans and 29.7 m at the Arch of Constantine, where the published ground is about +23 to +24. So treat DEM figures as about +5 m high in the piazza: **estimate** (https://api.opentopodata.org/v1/eudem25m).
- **Colle Oppio park**: about 11 ha. Opened in 1871; present layout 1928–36 by De Vico and Muñoz (https://it.wikipedia.org/wiki/Oppio_(colle)). OSM fence outline https://www.openstreetmap.org/way/23578480, north-east of the Colosseum; a central avenue runs down to the Colosseum (https://en.wikipedia.org/wiki/Oppian_Hill). OSM tags 17 trees as Pinus pinea in this extract, but they lie west and north-west (around the Forum and Via dei Fori Imperiali), not in the park. Umbrella pines in the park itself: not confirmed in OSM, **estimate**.

## 7. Modern layout

| Road / feature | Direction (axis) | Position (OSM) | Width / lanes | Source |
|---|---|---|---|---|
| Via dei Fori Imperiali | 127°/307°: leaves the Colosseum towards Piazza Venezia at ≈ 307° (NW) | carriageways from about (−105, 119) to (−560, 340) | 2 + 2–4 lanes on parallel carriageways ~10–15 m apart (OSM). Overall width ≈ 30 m: **estimate** (an unverified web snippet says 900 m long, 30 m wide). Built 1924–32, opened 1932 as Via dell'Impero; the April vs October 1932 dates conflict between sources | OSM ways 229538793, 142064426, 1410563621; https://en.wikipedia.org/wiki/Via_dei_Fori_Imperiali ; https://ddd.uab.cat/pub/expbib/2014/119052/august/dellimpero.html |
| Via di San Gregorio | 12°/192°, running S from the Arch of Constantine to the Circus Maximus | x ≈ −150 to −210, y ≈ −190 to −590 | one-way pair, 2–3 lanes each, centrelines ~8 m apart (OSM). Total ≈ 25 m: **estimate** | OSM ways 22979044, 103775333, 180216929 |
| Via Celio Vibenna | ≈ 75–78°, curving along the south side of the piazza | from (−180, −125) to (+110, −100) | 3 lanes one-way (OSM). ≈ 12 m: **estimate** | OSM ways 11353963, 215801331 |
| Via Labicana | 104°, running E | from (+170, +20) to beyond (+480, −40), just north of the Ludus Magnus | 1 lane one-way plus a 2-lane bus/tram service carriageway (OSM). ≈ 20 m: **estimate** | OSM ways 833516931, 26172984, 201008858 |
| Via di San Giovanni in Laterano | 113° | starts at (+171, −10), runs ESE south of the Ludus Magnus | 1 lane, cobbles | OSM way 1236922730 |
| Via Nicola Salvi | ≈ 100–120°, climbing NE round the north side | (−65, 139) to (+112, 95) | 2 lanes | OSM ways 22885654, 235322572 |
| Piazza del Colosseo (pedestrian) | — | multipolygon 234 × 192 m round the building | sett paving | https://www.openstreetmap.org/relation/124410 |
| Metro B "Colosseo" | — | station node (−76, 118); entrances (−65, 157) and (−57, 128) | opened 10 Feb 1955. Main entrance at street level facing the Colosseum; second entrance up in the park at Largo Gaetana Agnesi | OSM nodes 11599863852, 1709283551, 13261731541; https://en.wikipedia.org/wiki/Colosseo_(Rome_Metro) |
| Metro C "Colosseo – Fori Imperiali" | — | stop (−161, 167); entrances (−218, 156), (−189, 187) | opened 16 Dec 2025; box about 32 m deep, 4 levels | OSM node 623250473; https://www.railwaygazette.com/metro/roma-line-c-extended-to-colosseo-under-archaeological-top-down-approach/70156.article ; https://turismoroma.it/en/node/167059 |

**Where the modern ground is higher than the piazza** (positions from OSM `barrier=retaining_wall` and step counts; heights are **estimate**, at about 0.16 m per step):

- **North-west, Largo Gaetana Agnesi terrace** (the Oppian's west end, above the Metro B entrance): retaining walls at (−29, 128), (−72, 133) running 100°, (6, 167) running 156°, and (−114, 143) running 108°. Rise ≈ 5–10 m: **estimate**.
- **North-east, towards Via Nicola Salvi and the Colle Oppio**: wall at (117, 38) running 126°, 65 m long. Steps at (137, 62) have 19 steps, so ≈ 3 m. Steps at (126, 99) have 12 steps, ≈ 2 m.
- **West, the Venus and Roma platform**: wall at (−134, 100) running 112°; wall along Via dei Fori Imperiali at (−188, 121) running 110°, 79 m long. Steps at (−129, 84) have 20 steps (≈ 3.2 m) plus a 13-step flight. The ancient east edge is 8 m above the platea (OpenLearn, above).
- **South, the Caelian slope along Via Celio Vibenna**: walls at (−71, −137) running 67°, 147 m long; (25, −194) running 68°, 166 m long; (68, −142) running 86°; (−126, −94) running 23°, 103 m long, towards Via di San Gregorio.
- **Around the Colosseum itself**: a ring of walls at about (1, 8), roughly 131 × 99 m, that is the ring of the building and its outer pavement. The excavated Meta Sudans and Colossus areas are fenced at roughly the ancient level.

## 8. Free 3D models (licences read from the Sketchfab API on 2026-12-15; nothing downloaded)

The licence and face count come from `https://api.sketchfab.com/v3/models/<uid>`, the same data the model page shows.

| Use | Model (URL) | Licence | Faces | Downloadable | Notes |
|---|---|---|---|---|---|
| Arch of Constantine | https://sketchfab.com/3d-models/357e497b4bc64e189793ee3b5f32db45 ("Arco di Costantino", FZangaro) | Page licence field says CC BY, but the description says "credits to FUNES, non commercial use, CC BY-NC 4.0" | 78,604 | yes | Best downloadable candidate. FUNES builds its models from photos the public contributes (https://funes.world/), not Google data. Treat it as **CC BY-NC 4.0**, credit FUNES. |
| Arch of Constantine (reject) | https://sketchfab.com/3d-models/b85c22e09904495c809e770d4362ac52 ("Arch of Constantine", tarit.bs) | CC BY | 13,808 | yes | **Rejected**: tagged `googleearth` and `scan`, so it is captured from Google Earth imagery. Google's terms do not allow redistributing that data, so the CC BY label cannot be relied on. |
| Arch of Constantine (view only) | https://sketchfab.com/3d-models/a0b49ab3f4f64b32bcea6ee2e12c6d82 (virtualpast3D) | no download | 501,380 | no | — |
| Arch of Constantine (view only) | https://sketchfab.com/3d-models/ae8471e2f6b94e8591f006c8cfa04c27 (rabasf) | no download | 4,318,564 | no | — |
| Arch of Constantine (view only) | https://sketchfab.com/3d-models/a88c7d2ebcc64d8d8bdc7d7f65cabb1f (lorenzodesario) | no download | 127,793 | no | — |
| Arch of Constantine detail | https://sketchfab.com/3d-models/b9fade95a4db4679a26df90684d6e391 (Corinthian capital, giorgia.mingotto) | CC BY | 2,942,244 | yes | One capital only |
| Arch of Titus detail | https://sketchfab.com/3d-models/312c9363a0184f87801f61efb9cf8a15 (Corinthian capital, giorgia.mingotto) | CC BY | 4,078,467 | yes | One capital only; no downloadable whole-arch model found |
| Temple of Venus and Roma | none found | — | — | — | Sketchfab searches for "temple of venus and roma", "tempio di venere e roma", "venus and rome" and "santa francesca romana" returned no model of this temple |
| Umbrella pine | https://sketchfab.com/3d-models/0de584cdb07a408c8e411d892cb2c9a7 ("Umbrella Pine", rhcreations) | CC BY | 13,208 | yes | Uses alpha cards; good mid-distance asset |
| Umbrella pine | https://sketchfab.com/3d-models/b263487bab864018a92b609882ce7989 ("Umbrella pine", alwoke78) | CC BY | 73,764 | yes | Stylized hand-painted look |
| Stone pine (scan) | https://sketchfab.com/3d-models/3ca8be5b8d684e5e85739fd668abb254 ("Stone Pine", airsicklowlander) | CC BY | 762,279 | yes | iPhone photogrammetry; needs decimation |
| Pinus pinea (view only) | https://sketchfab.com/3d-models/11da6924bac94aabb63195f58e78f2cd (Gobotree series) | Standard (paid store) | 2.26 M | no | Not free |
| Italian cypress | https://sketchfab.com/3d-models/46abe3eb9112443baacc443d85a49e98 ("198 yr Cupressus Sempervirens", Scanlife) | CC BY | 111,280 | yes | Photogrammetry of a real Cupressus sempervirens |
| Italian cypress | https://sketchfab.com/3d-models/877cf2f6e001422c8233edb9c45162dc ("Cypress", scadl) | CC BY | 31,702 | yes | Game asset; a 4,406-face version is at https://sketchfab.com/3d-models/bdb2ae463ed644f0be9d51371ddf63c5 |
| Italian cypress | https://sketchfab.com/3d-models/50efbd3872d844169783e746ebf42dac ("Italian Cipres", ReyGuitta) | CC BY | 428,780 | yes | Stylized, about 6 m tall |
| Cypress, low poly | https://sketchfab.com/3d-models/2c596282c551468ea6c6a129405e6b68 (nenjo) | CC BY | 1,594 | yes | Toon style |
| Plane tree | https://sketchfab.com/3d-models/4b2e67ffce3c4b9cbd438a9c709eb635 ("Platanus acerifolia", javherre) | CC BY | 1,422,920 | yes | Full tree, heavy |
| Plane tree (scan) | https://sketchfab.com/3d-models/bc45a6509d35468f88e075a33045f3ee ("Mossy Big Plane Tree", Scanlife) | CC BY | 826,316 | yes | Photogrammetry; probably trunk and branches only, check foliage |
| Roman insulae, low detail | https://sketchfab.com/3d-models/6562e2ffeb3c4bd8ae5b714c6600db20 ; https://sketchfab.com/3d-models/8660ef9da4ad40f49f5ad40ee98905c1 ; https://sketchfab.com/3d-models/2d2eb795459947aea9f3c7e2c54329b3 ; https://sketchfab.com/3d-models/dd99bc7dca564b5cb6ccc717c89a4b9d ("Low Poly Roman Insula 1–4", alexferrart3D) | CC BY | 3,618 / 2,628 / 1,557 / 1,286 | yes | Marked WIP; matching set |
| Roman insula, low detail | https://sketchfab.com/3d-models/f1c6e1a346604ff6897dff1ce0d4d629 ("Roman_Insula", GiancaiG) | CC BY | 4,814 | yes | Beginner model |
| Roman house / villa | https://sketchfab.com/3d-models/475fbafbed4843fa8bd003c65ef2cccc ("Low Poly Ancient Roman Villa", alexferrart3D) | CC BY | 30,304 | yes | Domus type |
| Roman building, generic | https://sketchfab.com/3d-models/1e13c44376a043e1b4dd4f1e31b66128 ("Casual Roman Building", Kelni) | CC BY | 30,153 | yes | Vertex-coloured, no textures |

- **Poly Haven** (CC0): no stone pine, cypress or plane tree in its model list (https://api.polyhaven.com/assets?t=models). The closest are pine_tree_01 (17.4 M faces) and fir_tree_01, both northern conifers.
- **Fab**: the "Arch of Constantine – Rome Low-Poly Model" is paid (£116.73) and its licence is not stated (https://www.fab.com/listings/10f480ae-b2a6-425e-9214-bee0b6a5f164).

## Platforms on the hillsides (added 2026-12-17)

The Baths of Trajan and the Temple of Divus Claudius stood on level platforms built out over their hills' slopes,
with substructure walls towards the valley: the baths over the Oppian's southern slope and the buried rooms of the
Domus Aurea, the Claudium on the Caelian's edge, with its arcaded substructures on the west and Nero's nymphaeum
wall on the east. In the model each has a "terrace" in `reference/surroundings.json`: a top level (Baths 28.5 m,
the hill's plateau here; Claudium 29.3 m, 3 m above it), the ground cut down to it where the hill rises higher
(a bank of slope 0.8), and walls of brick (Baths) or travertine (Claudium) down to the ground wherever it falls
away, with buttresses and blind arches. **Estimates:** the levels in the model's heights, the walls' height on
the downhill side (up to about 30 m at the Baths' south corner, where this model's Oppian reaches the valley
floor; the real ground there stood higher), the buttresses' and arches' spacing and size. Before this the two
stood on the ground at their centres and their downhill walls hung up to 24 m (Baths) and 6 m (Claudium) above
the slope.
