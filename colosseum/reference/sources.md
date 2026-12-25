# Sources

The assets shared with the Pantheon (the statue scans, the ambientCG stone, metal and plaster sets, the JangaFX fire)
are recorded in [`shared/reference/sources.md`](../../shared/reference/sources.md), the statues one by one in
[`shared/assets/statues/manifest.md`](../../shared/assets/statues/manifest.md). This file lists the Colosseum's own.

## Texts and measurements
- Platner & Ashby, *A Topographical Dictionary of Ancient Rome* (1929), "Amphitheatrum Flavium", LacusCurtius.
- Rosin & Trucco, *The Amphitheatre Construction Problem*: figure 7 holds the survey points of the seven ring walls.
- colosseo.it (Parco archeologico del Colosseo): history, number of statues, buttresses.
- the-colosseum.net, "numbers". Its position of the Stern buttress contradicts the aerial photos.
- Wikipedia, "Colosseum": cross-checks only.

dimensions.md says for every size which of these it comes from, or that it is an estimate.

## Pictures (Wikimedia Commons; images/, not committed; licences in images/list.tsv)
- Elevation, section and half plan with a scale: *Iconographic Encyclopedia of Science, Literature and Art*, plate 415
  (public domain). Basis of the attic, the orders and the section.
- Aerials: "Rom Colosseum Sept 2021" 1 to 7 (CC BY-SA 4.0). Basis of ruin_map.json.
- West front: "02 Colosseum Exterior" (CC BY 4.0).
- "Le colisée (représentation historique)" (CC BY-SA 3.0): a modern reconstruction, used for ideas only.

Photos are looked at, not built into the app.

## Entrance numbers over the ground-floor arches (blender/arch_numbers.py), researched 2026-12-15
- Platner & Ashby 1929 (above): 80 arches below; the four at the ends of the two axes were the main entrances and
  unnumbered; the other 76 numbered (CIL VI 1796 = 32263), "the numbers being cut on the façade just beneath the
  architrave"; the standing part of the outer wall holds "the arches numbered XXIII to LIV".
- C. Colagrossi, *L'anfiteatro Flavio nei suoi venti secoli di storia* (Florence 1913), public domain, Project
  Gutenberg 68663 (https://www.gutenberg.org/ebooks/68663), the chapter on the building:
  - the numbers are "incisi al di sopra degli archivolti" and are copied from CIL VI 32263 as they are cut:
    XXIII XXIIII XXV *xxvi* XXVII XXVIII XXVIIII XXX ... XXXVIII, unnumbered arch, XXXVIIII XL XLI ... XLVII ....
    XLVIIII ... L LI LII LIII LIIII. So 4 and 9 are written IIII and VIIII, but 40 is XL. *xxvi* is printed in
    lower-case italics and XLVIII is missing: taken as lost or unread when CIL was compiled, and left off the ruin.
    Not checked against the CIL volume itself or a recent photo of those two arches.
  - "Il numero I trovavasi a destra di chi guarda l'Anfiteatro dalla parte del Celio; il numero LXXVI a sinistra":
    I is right of the south entrance seen from the Caelian, so the numbers rise counter-clockwise seen from above
    (south, east, north, west); the arch without a number on the north side lies "fra i numeri XXXVIII e XXXVIIII".
    The model: bays 61-79 = I-XVIIII, east entrance (bay 0), bays 1-19 = XX-XXXVIII, north entrance (bay 20),
    bays 21-39 = XXXVIIII-LVII, west entrance (bay 40), bays 41-59 = LVIII-LXXVI, south entrance (bay 60);
    XXIII-LIIII are bays 4-36, XXIII at the east (Stern) end. grid.arch_number(), checked in arch_numbers.check().
- Red paint and size: traces of red found on the numerals of the north side's first order during the restoration
  of 2013-2015 (ANSA, 21 January 2015, "Colosseum had red-painted numbers"); letters 34 cm high, cut about 2 cm deep
  (essenceofrome.com, "Colosseum: the numbers engraved on the arches were red"; no primary report found).
- Photo "Colosseum-Entrance LII.jpg", Wikimedia Commons, CC BY-SA 3.0: LII cut in the wall between the archivolt's
  crown and the architrave's underside, its top close to the underside; narrow incised strokes, no clear serifs.
  Measured on it against the archivolt (0.48 m wide in the model), the letters are about 0.8 of that strip's height,
  0.40-0.45 m; the model takes the published 34 cm. Stroke about 2.5-3 cm wide.
- Photo "04 2022 Roma (Colosseo- Arcate esterne) FO228645", Paolo Villa, Wikimedia Commons, CC BY-SA 4.0: arcades
  from street level, for the look of the weathered strip over the arches (no number legible in it).
- Letter forms: Roman square capitals reduced to what a cut numeral needs: thick and thin strokes (V and X thick
  falling stroke, thin rising one), short serifs in the past state; the photos show plainer, weathered cuts.

## Textures
The first ten of these are shared with the Pantheon and kept in `shared/assets/textures/`.
ambientCG, CC0: Travertine009, Marble006/012/014/021, Granite002A/004A, Plaster001, Metal008/048C, Ground054,
Ground103, Planks039, Bricks097, Rock062, Fabric061, Grass004, Asphalt031, RoofingTiles006 (the last three for the surroundings,
fetched 2026-12-15), PavingStones070, PavingStones138.

For the surroundings' ground, streets and trees (blender/surroundings.py, blender/trees.py), also ambientCG, CC0, fetched
2026-12-15 at 2K (https://ambientcg.com/view?id=<name>):
- grass, earth and gravel of the ground: Grass002, Grass003, Ground037, Gravel040
- streets: Asphalt026C (carriageway; Asphalt031 for the repairs), PavingStones127 (sampietrini, fan-laid setts)
- bark: Bark014 (umbrella pine), Bark011 (plane, the mottled bark), Bark001 (holm oak and the rest)
- leaves for the foliage atlas: LeafSet019 (cypress sprays), LeafSet022 (holm oak, laurel), LeafSet010 (plane),
  LeafSet013 (oleander), LeafSet024 (young trees)

Made by the build, no outside source: assets/textures/Foliage/FoliageAtlas.png (blender/trees.py: the leaf sets
above cut into sprigs, the pine's needles drawn), assets/textures/Ground/GroundMap_Past.png and GroundMap_Ruin.png
(blender/surroundings.py: paths, verges, shade and dryness drawn from reference/surroundings.json).

For the games-day garlands (blender/festive.py), ambientCG, CC0 (https://docs.ambientcg.com/license/), fetched
2026-12-15 at 2K-JPG from https://ambientcg.com/get?file=<name>_2K-JPG.zip (Color, NormalDX, Opacity, Roughness kept):
- LeafSet003 (https://ambientcg.com/view?id=LeafSet003): lance-shaped leaves, used as bay laurel
- LeafSet016 (https://ambientcg.com/view?id=LeafSet016): oak
- LeafSet017 (https://ambientcg.com/view?id=LeafSet017): ivy
with LeafSet022 and LeafSet013 from above. tools/garland_atlas.py cuts them into sprigs and draws the rest itself
(grapes, rose, the skins of apple and pomegranate, myrtle-like blossom, acorns, ivy berries): it writes
assets/textures/Festive/GarlandAtlas.png and GarlandData.png.

For the game's sky since 2026-12-19, the photographed sky (cloud option "b", the default, ue/scripts/clouds_options.py),
Poly Haven, licence CC0 1.0 Universal, public domain (https://polyhaven.com/license), fetched 2026-12-18:
"Kloofendal 48d Partly Cloudy (Pure Sky)" by Greg Zaal (photo) and Jarod Guest (sky edits),
https://polyhaven.com/a/kloofendal_48d_partly_cloudy_puresky, the 16k Radiance HDR from
https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/16k%2B/kloofendal_48d_partly_cloudy_puresky_16k.hdr (262 MB).
Its upper half, normalised, the sun clamped and a cloud mask in alpha, is
assets/textures/Sky_Kloofendal48/sky_k48_upper_16k.exr (made with Blender by tools/sky_convert.py).

## Temple of Venus and Roma today (blender/temple_venus_roma.py), compared 2026-12-16
Photos from Wikimedia Commons, looked at, not built in (renders beside them: the photo-matched bench views ph_*):
- "Rome - Temple of Venus and Roma, coffered apse" (SRP1998, CC BY 4.0); "Coffered apse of the Temple of Venus
  and Roma, Rome" (CC0): the lozenge coffers, deep, white, the half-dome's lower part bare concrete.
- "Tempio di Venere, dal Colosseo" (Carlo Pelagalli, panoramio, CC BY-SA 3.0); "Temple of Venus and Roma (June
  2015)" (MainlyTwelve, CC BY-SA 4.0); "Rome Temple of Venus and Rome 2020 P01" (Fallaner, CC BY-SA 4.0): the
  open apse faces east, to the Colosseum; brick faces with rows of putlog holes, patches of lost facing, scars.
- "RomaTempioVenere&RomaDaPalatino" (CC BY-SA 3.0), "Colonne Tempio Venere Colosseo Roma 09feb08" (CC BY-SA
  3.0), "Roma-colosseodaltempiodivenere01" (CC BY 2.0): grey granite shafts at several heights on white bases,
  drums lying in the grass, the clipped hedges, the lawn.
- "RomaTempioVenere SantaFrancescaRomana" (Herager, CC BY 3.0): Roma's cella, porphyry columns before niches.
The brick facing (assets/textures/Latericium_4K) is drawn by tools/latericium_texture.py; brick and joint sizes
are estimates from these photos.

## Road junctions round the piazza (blender/surroundings.py Mouth), compared 2026-12-16
OpenStreetMap, the extract of 2026-12-15 already used for the positions (bbox 12.4870-12.4975 E, 41.8870-41.8935 N,
© OpenStreetMap contributors, ODbL; reference/surroundings_research.md), read again for how the streets meet:
- Piazza del Colosseo and the ground west of the building are pedestrian ways tagged surface=sett; Via dei Fori
  Imperiali (asphalt, 3 lanes) runs into them from the north-west; Via Sacra is a pedestrian way of setts.
- The roadway of Piazza del Colosseo east of the building (secondary, asphalt) carries Via Celio Vibenna on
  north to Via Labicana; Via di San Giovanni in Laterano (cobblestone) joins it from the east. The model's Via
  Celio Vibenna now does the same (it stopped 45 m short of Via Labicana, in an elbow with San Giovanni).
- Via Nicola Salvi (secondary, asphalt, 2 lanes) comes down to Via Labicana about 40 m east of the piazza, and a
  pedestrian stretch of it comes down to Via dei Fori Imperiali some 50 m north-west of the piazza's edge: the
  model's two junctions were moved to about those places.
Kerb radii (6 m and more), the crossings and stop lines, and how far the asphalt runs into the setts are
estimates, not measured. No photographs were consulted for this.

## Meta Sudans (blender/meta_sudans.py, ue/scripts/fountain.py), compared 2026-12-16
Texts (what each gives: reference/surroundings_research.md, "1. Meta Sudans"):
- https://en.wikipedia.org/wiki/Meta_Sudans: up to 17 m high; a pool 16 m wide and 1.4 m deep; the water "sweated"
  out at the top and ran down; the core over 9 m high into the 20th century.
- https://it.wikipedia.org/wiki/Meta_Sudans: 17, perhaps 18 m; a bronze ball pierced with holes on top; the coin.
- https://cultura.gov.it/luogo/parco-archeologico-del-colosseo-meta-sudans (Ministry of Culture): a marble-clad base
  cylinder, perhaps with niches, under a cone with a flower or a sphere; a concentric perimeter of the 4th century.
- Molari, citing Panella 1996, https://amsacta.unibo.it/7948/1/molari-7948.pdf: the central body 7 m across at
  its base, a lead pipe of about 90 cm. His own thesis (a water tower 45-50 m high) and his 18 m shell are not used.
Pictures, looked at beside the renders (renders/meta_sudans/evidence.jpg), not built in and not kept in the
repository, because their sources' licences were not recorded:
- two photographs of the stripped core, 1860 and 1865 (Altobelli and Molins): the tiers, the pipe's shaft, the kerb;
- Piranesi's view of 1756, the shaft labelled "Vacuo del tubo";
- a sestertius of Titus, 80-81: the slender cone with its finial on a base, left of the amphitheatre;
- a modern reconstruction picture on Wikimedia, author not known: the general arrangement only, no statues taken.
Nothing in the model is copied from a picture: the drum's size, the eight niches, the mouldings, the parapet and
the finial's size are estimates, and the two widths of the pool as two phases (16 m about 130 AD, 25 m from the
4th century) is an inference. The water's noise picture (assets/textures/Fountain/FountainFlow.png) is drawn by
tools/fountain_texture.py; the marble is the arches' (ambientCG Marble021, CC0).
Its sound (assets/sound/fountain.wav) is one effect generated with ElevenLabs on 2026-12-16 (prompt in
tools/elevenlabs_sound.py; reference/sound.md).

## The gladiators as living men (reference/gladiator_kit.md), researched 2026-12-16
Texts (what each gives, and what is attested as against reconstructed or estimated: reference/gladiator_kit.md):
- M. Junkelmann, "Familia Gladiatoria", in Köhne and Ewigleben (eds), *Gladiators and Caesars* (2000), read as the
  scanned text at https://archive.org/details/bub_gb_5pzs975hnpoC (page numbers may be one out): the Pompeii finds,
  the kit of each type, manica, leg wraps, belt, shields, net, breastplate.
- https://pompeiiinpictures.com/pompeiiinpictures/R8/8%2007%2016%20p7.htm: Naples inventory numbers of the barracks'
  helmets and greaves and what is embossed on them.
- https://penelope.uchicago.edu/encyclopaedia_romana/gladiators/galerus.html, .../ocrea.html, .../provocator.html,
  .../hoplomachus.html (Encyclopaedia Romana).
- https://www.collezionegalleriaborghese.it/en/opere/floor-mosaic-with-gladiators-and-hunters-3 (Galleria Borghese's
  catalogue): the only colours we have in words (loincloths, belts, one shield); 3rd to 4th century.
- Kanz and Grossschmidt, *Forensic Science International* 160 (2006) 207-216; Lösch and others, *PLoS ONE* 2014,
  https://pmc.ncbi.nlm.nih.gov/articles/PMC4198250: the Ephesus gladiators' age, height and diet.
No picture of a find, mosaic or fresco was downloaded, copied or traced. Every texture of the kit and the body
(assets/gladiators/textures) is computed by tools/gladiator_textures.py; the embossed and painted designs are our
own drawings after the descriptions.
What the skin is made of:
- The face: assets/emperor/textures/T_GuardA_Head_BC.png and T_Head_N/R.png, the project's own bake of the head scan
  by Lee Perry-Smith (Infinite-Realities), CC BY 3.0, made for Hadrian and the guards; credit: "Head scan by Lee
  Perry-Smith, www.ir-ltd.net, CC BY 3.0". T_Glad_Head_BC/R/M are derived from it.
- The body mesh, the eyes', teeth's and lashes' materials, the strand hair material, and (used in place, not copied
  into the repository) the body's colour variation, normal and pore detail: Epic's MetaHuman content
  (MetaHumanCharacter plugin and its Optional library, installed with the engine), under the Unreal Engine licence;
  usable in Unreal projects only.

## The audience's figures (2026-12-16)
The first figures, replaced the same evening by those of the next section (their scripts were removed on 2026-12-24). Nothing
was downloaded for them; they were made from what the emperor's party and the gladiators already use:
- bodies, the seated toga and tunic: assets/emperor/hadrian/SK_Hadrian.fbx and assets/gladiators/Gladiator_FullBody.fbx
  (Epic's MetaHuman content, Unreal Engine licence, usable in Unreal projects only);
- heads: mixes of the three faces of Hadrian and the two guards, with their colour textures (the bake of Lee
  Perry-Smith's head scan, CC BY 3.0, credited as above);
- hair, beards and brows: the same characters' grooms (assets/emperor, Alembic), thickened into a surface;
- all other dress (tunics, cloaks, stola, palla, the standing figures' wrap) is cut and dropped here by cloth
  simulation.
What they wear and where they sit, with the ancient and modern sources: reference/audience.md.

## The audience's figures on MakeHuman (2026-12-16, evening)
They replace the figures above. Made by `blender/crowd_mh_cast.py` (base figures) and `blender/crowd_mh.py`
(pose, dress, export) from MakeHuman assets; the files kept are in assets/crowd/mh/src, with every asset's author,
licence and source in assets/crowd/mh/LICENSES.md. In short:
- base mesh, face and body targets, game-engine rig, skins, eyes, brows, lashes, five hair styles (short01, short02,
  short04, afro01, braid01): MakeHuman system assets, CC0 (makehumancommunity.org; used through MPFB 2.0.18, whose
  code is GPL and is not part of the project);
- hair: culturalibre_hair_02 (culturalibre, CC0, makehumancommunity.org/node/2892) and rehmanpolanski_hair_bun_brown
  (RehmanPolanski, CC0, node/2477);
- beards: culturalibre_faun_beard (culturalibre, CC0, node/2356), grinsegold_beard_sigmund_wip (grinsegold, CC0,
  node/877), and two under CC BY 4.0 that must be credited: "Full beard" by grinsegold (node/188) and "Scruffy beard 1"
  by Elvaerwyn (node/2611), from the MakeHuman community asset repository;
- all dress (tunic with its clavi, stola, palla, paenula, hood, the toga) is made here and settled by cloth
  simulation; nothing else was downloaded.
Some community files carry a stale "AGPL3" template line in their headers; the repository and its pack metadata give
the licences above.

## The front rows' faces and the velarium's crew (tools/crowd_heads.py, blender/sailors.py), 2026-12-22
- The near spectators' heads at full detail (Fig<NN>_H) are painted from the same MakeHuman skins, eyes, brows,
  lashes and hair as their figures (CC0, above), at about their sources' own size. The skin's fine relief
  (skin_detail.png: pores and the furrows between small plateaus of skin) is made here; nothing new was downloaded.
- The velarium's crew: sailors of the fleet at Misenum, from the audience's MakeHuman bodies, made here.
  - Historia Augusta, Commodus 15.6 (tr. D. Magie, Loeb 1921, on LacusCurtius:
    penelope.uchicago.edu/Thayer/E/Roman/Texts/Historia_Augusta/Commodus*.html): Commodus once ordered the people in
    the amphitheatre to be killed by "the marines who spread the awnings" (milites classiarii qui vela ducebant).
  - Platner & Ashby, A Topographical Dictionary of Ancient Rome (1929), "Amphitheatrum Flavium" (LacusCurtius): the
    corbels, three between each pair of pilasters of the attic, with sockets for the masts that rose through holes in
    the cornice and carried the velaria; the cippi round the pavement, holed on the inner side (once taken for the
    awning's anchors; not proven).
  - Castra Misenatium: the fleet's barracks in Rome near the amphitheatre, in the regionary catalogues (Pleiades
    place 423025, "Castra Misenatium"; the Wikipedia pages Classis Misenensis and Velarium give the same reading).
  - Suetonius, Vespasian 8.3: the marines who marched between Ostia or Puteoli and Rome asked for shoe money;
    Vespasian ordered them to go unshod, "and ever since they do": so the crew is barefoot.
  - NOVA, "Colosseum: Q&A" (pbs.org/wgbh/nova/colosseum/qanda/, interviews with N. Goldman and R. Roberts): the masts in
    the corbels' sockets, lines run through rings and blocks as on ships, the canvas' weight (about 24 tons) an
    estimate; no number for the crew.
  - Our estimates (no ancient source gives them): how many hauled (groups of 3-6 here), the lines led down the attic's
    inner face to the colonnade's roof through a block at its foot, the short belted tunic of sailors and labourers in
    Roman art, undyed or faded blue wool (Vegetius 4.37's blue is for scouting ships only), no cap. The often quoted
    "about a thousand men" has no ancient source.
  - How they haul (2026-12-23): the Historia Augusta's men "drew" the awnings (vela ducebant), and the NOVA interviews
    describe the lines run through blocks as on ships, so the crew works as a ship's crew hauls a line through a
    block. Each man reaches forward along the line, grips it, leans back with his whole body, steps back, and lets go
    to reach again, with the group in time to one man's call. The belayer at the bitt takes in the slack and the
    coiler lays it down. Our estimates: a pull of 2.9-3.6 s, each group with its own, the men a little out of step;
    the rope slides through the blocks at about 14 cm/s while they haul.

## How spectators and visitors moved (blender/access.py, reference/circulation.md), researched 2026-12-21
- D. L. Bomgardner, *The Story of the Roman Amphitheatre*, 2nd ed. (Routledge 2021), chapter 1, pp. 14-17, after
  J.-C. Golvin, *L'amphithéâtre romain* (1988): the podium reached from the innermost ground-floor corridor by twelve
  stairways in two groups of six about the east and west entrances; the lower first maenianum from the middle
  ground-floor corridor by sixteen stairways through vomitoria, every fourth or fifth bay, symmetric about both axes;
  the top of the first maenianum by 36 stairways to the first floor and 20 short ones from its inner corridor; the
  second maenianum by 20 stairways to an intermediate gallery and 16 to the second-floor gallery, then 16 vomitoria;
  the summa cavea from a covered gallery by 16 T-shaped stairways; the attic gallery by 16 stairways, the top
  gallery by 24, wooden seating in 80 sections. Read in the publisher's preview (a PDF, parsed locally).
- Platner & Ashby 1929 (above), "Amphitheatrum Flavium": the substructures entered by subterranean passages on the
  lines of both axes; a cryptoporticus near the south entrance towards the Caelian (attributed to Commodus); the
  wooden seats at the top approached from above by a vaulted corridor; standing room on the roof.
- J. H. Parker, *The Archaeology of Rome*, part VII, *The Flavian Amphitheatre* (1876), Project Gutenberg, in
  reference/papers/parker.txt: two newel stairs (cochleae) "from the substructures or cavea to the level of the
  arena, one on either side, at the south-east end of the great central passage"; "modern iron steps" for people to
  go down to the bottom of the building.
- colosseo.it, "Barriers and balustrades" (via a search summary; the site timed out): white marble barriers and
  balustrades found in Rosa's excavations of 1874-75, used as parapets and handrails. Basis of the stair parapets.
- Turismo Roma (2021): a 170 m walkway along the hypogeum's tunnels across the arena; (27 October 2025) the
  Passage of Commodus at the south end of the minor axis opened to visitors, with a stair over six 19th-century
  steps. Tour reports (thegeographicalcure.com, arte.it): visits to the underground start on the arena floor's
  modern stage and walk the central corridor and the outer rim.
- Temple of Venus and Roma today: History Hit ("Temple of Venus and Rome"): the platform open daily as part of the
  Forum-Palatine entrance; Encyclopaedia Romana (penelope.uchicago.edu): Roma's cella in the convent of Santa
  Francesca Romana (the Antiquarium Forense), Venus's cella a garden closed to the public. colosseo.it and the
  ministry's notice on the temple's route timed out and were not read.

## Arch of Constantine: scanned captives and a scanned tondo (blender/arch_constantine_scans.py), 2026-12-21
Built in (files in assets/architecture/arch_constantine, README there; raw scans in shared/assets/statues/raw/<record>):
- "Dacian On the Left" and "Dacian on the Right", kemcclin, CC BY 4.0: photogrammetry of the two captive Dacians at
  the Casino dell'Aurora (Villa Boncompagni Ludovisi), Rome. https://sketchfab.com/3d-models/dacian-on-the-left-8ef08ba64d0e47cf8713c9a32d158ca0,
  https://sketchfab.com/3d-models/dacian-on-the-right-b614f5b7823042979c5d1d2e30691fff; downloaded from the Objaverse
  mirrors https://zenodo.org/records/10379781 and https://zenodo.org/records/10241280 (same licence, author and
  triangle count, 4,500,226 and 4,198,757, checked against the Sketchfab pages on 2026-12-21). Used for the four
  bareheaded figures at the ends of the attic (S1, S4, N1, N4), plain and mirrored, cut to 60,000 triangles each.
- "Statue of a Dacian", Scan the World, CC BY-NC-SA 4.0: a captive Dacian wearing the pileus (Naples, Museo
  Archeologico Nazionale). https://zenodo.org/records/21646435 (Zenodo's copy, duplicate 20243261, 738,652 triangles;
  licence CC BY-NC-SA 4.0 in the record's metadata; raw copy in shared/assets/statues/raw/21646435), original page
  https://www.myminifactory.com/object/3d-print-85697 (MyMiniFactory object 85697, which refuses automated reading,
  so the licence there was not machine-checked). The user approved its use on 2026-12-22.
  Used for the four capped figures beside the inscription (S2, S3, N2, N3), plain and mirrored, cut to 60,000
  triangles. The adapted files (dacians/Dacian_naples.fbx, dacians/Dacian_naplesHead.fbx) and the arch exports
  containing them are shared under the same licence, CC BY-NC-SA 4.0.
- "Moulage de l'un des tondi d'Hadrien", Université Paris 1 Panthéon-Sorbonne (Sketchfab "Sorbonne-university-Paris1";
  model by Constance Thirouard and Emma Legrand), CC BY 4.0: the plaster cast of tondo n3 at the Institut d'art et
  d'archéologie, Paris. https://sketchfab.com/3d-models/moulage-de-lun-des-tondi-dhadrien-e6ba3288948f4ee1b3b2dbfb70420e36,
  mirror https://zenodo.org/records/10308378 (same licence and author). Made into the height map ton_n3_cast.png.
- Photographs of the eight figures on the arch, looked at, not built in: "ArcoCostDaceN1" to "N4" and "S1" to "S4"
  (MM, Wikimedia Commons, CC BY-SA 4.0), Commons category "Arch of Constantine - Dacian prisoners".

Looked at, not used:
- "Decebal - The last king of Dacia" (andreidrmb, CC BY 4.0, 296,796 triangles, Zenodo 10365989): a bust from the
  Braccio Nuovo, head only. Scan the World heads of Dacians at the Hermitage (Zenodo 21679022, 21244084): heads only.
- Behind a sign-in or not downloadable on Sketchfab: "Capitoline Museum Courtyard" (artfletch, CC BY, 1.5 M, 2026;
  the two captive barbarian kings beside Roma); "Statua di Dace" (poleis, not downloadable); "Head of Dace ~ Vatican
  Museums" (valerpaolux, not downloadable); "Corinthian Capital Arch of Constantine" (giorgia.mingotto, CC BY,
  2.9 M, sign-in); whole-arch models "Arco de Constantino" (rabasf, 4.3 M), "Arch of Constantine" (ADrealtime,
  845 k), "Arco de Constantino, Roma" (virtualpast3D, 501 k), all not downloadable and of unknown origin;
  "Arco di Costantino" (FZangaro, CC BY, 79 k) and "Arch of Constantine" (tarit.bs, CC BY, 14 k): low detail.
- No free scans were found of the Aurelian panels, the Trajanic frieze, the other tondi, the Constantinian frieze
  or the pedestal reliefs (Sketchfab, Zenodo including the Scan the World and Objaverse mirrors, SMK's 3D files on
  Wikimedia Commons). SMK's own API did not answer on 2026-12-21.

## The imperial box's guards and the editor's box (blender/box_figures.py, ue/scripts/emperor.py), 2026-12-22
- The praetorians' kit: an iron helmet with cheek pieces and a crest, a mail shirt (lorica hamata) over a red tunic, a
  belt, a skirt of strips and a sagum (cloak) pinned at the shoulder, after the Praetorians' relief in the Louvre
  (early 2nd century; Commons "Praetorians relief Louvre") and Trajan's Column's guardsmen. The colours (red
  wool, undyed mail, iron) are our estimate; the reliefs are uncoloured now.
- Hadrian's beard: short, full and curly, the moustache joined to it, after his portraits (British Museum bust
  1805,0703.95, Commons photographs; Historia Augusta, Hadrian 26.1: he wore a full beard to hide scars on his face).
  Mid-dark brown with about a fifth grey for a man of 54 in 130 AD: our estimate. Grooms from MetaHuman Creator's library
  (Epic's MetaHuman licence; plugin content, not in git), picked by the user from in-game samples: Beard_M_Curly with
  Mustache_S_Full, and Hair_S_Coil for the short tight curls brushed forward of the busts; the thin strand lashes
  (Eyelashes_S_Thin) on every figure. The guards' beards are shorter ones of the same family (Beard_S_Curly, a stubble
  for the third guard) and the editor wears Hadrian's fashion: beards spread among the elite with him (estimate).
- The editor (giver of the games) in box 20, the box facing the emperor's: the guest chair, the purple-bordered toga
  praetexta of a magistrate over a tunic with the broad stripe (latus clavus) of a senator. Which magistrate gave which
  games in 130 is not known; the figure is a type, not a person (estimate). The white tunic shows at the toga's
  neck, its two broad stripes running down from the shoulders; their purple is a bright Tyrian red-violet so they read
  as purple in the box's shade (the shade an estimate); the toga's border the same purple. He sits with his hands on the chair's arms (estimate),
  his palms 3 mm over the arm rails and his fingers loosely curled round their front ends; he sits 14 cm further forward on the chair
  than first built, so his calves clear its front. His tunic, to the ankles, and
  his toga over it are cut round the seated figure and simulated whole (Blender's cloth solver, colliding with his
  skin, shoes and chair, the toga also with the tunic; seated_drape.py), kept as meshes.
- The Vestal Virgin beside him: Suetonius, Augustus 44.3 (the Vestals given a place of their own in the theatre,
  facing the praetor's tribunal); Tacitus, Annals 4.16 (Livia given a seat among the Vestals in the theatre). Her dress after the
  Vestal statues of the Atrium Vestae and R. van Deman, "The value of the Vestal statues as originals" (AJA 12, 1908):
  the suffibulum, a white veil over the head pinned under the chin (Festus, De verborum significatu, s.v.
  suffibulum), the infula of red and white wool round the head and its vittae (ribbons) at the sides, a white stola
  and palla. The cut of the veil and the seat (a marble block with a red cushion) are our estimates. The veil's drape
  is a cloth simulation (Blender's solver, settled under gravity on her head, shoulders, stola and palla, pinned at the
  fillet, along the face's opening to the chin and on the shoulders), kept as the mesh; its lower edge sewn to the
  palla in the simulation, so the two lie as one dress. It falls past the shoulders onto the palla, and the infula shows at its front edge over the forehead, as on the Atrium Vestae heads.
  Her hair: the seni crines, the "six locks" worn by the Vestals and by brides on their wedding day (Festus, De verborum
  significatu, s.v. senis crinibus: "senis crinibus nubentes ornantur, quod [h]is ornatus vetustissimus fuit; quidam quod
  eo Vestales virgines ornentur"). The Vestal portrait heads (the statues of the Atrium Vestae, now in the Museo
  Nazionale Romano and the Forum's Antiquarium) show the hair parted in the middle and waved back over the temples from
  under the infula, the braids themselves hidden under the veil. So she shows a band of parted, waved hair between the
  infula and the brow and over the temples, going back under the veil behind the ears; the braids are not modelled
  (they would not show). The strands are our own (box_figures.py `vestal_hair`), kept 1.5 mm inside the veil and the
  fillet; their colour is her brows' (estimate). Her hands rest in her lap (estimate), palms down on the palla
  along the slope of the thighs, the fingers together and nearly straight (the hands of seated female portrait statues
  of the Agrippina and Livia types; photographs of relaxed hands), the palla settled round them by cloth simulation.
  Her stola and palla are simulated whole on her as the editor's clothes are.
- Fingers of both seated box figures: the MetaHuman presets' own relaxed hand (calm_hands.py), bent alike from finger to
  finger; only the knuckles bend a little further to what the hand lies on (the ranges an estimate from photographs of
  hands at rest).
- A third guard stands at the box's rail: the same kit as the emperor's guards (estimate: no source says who guarded
  the editor's box).
- Faces and bodies of the new figures: MetaHuman presets (Lorenzo, Vivian, Victor; Epic's MetaHuman licence, not in git),
  their textures exported at 4096 px from MetaHuman Creator; meshes and textures stay in assets/emperor (git-ignored).
- Hadrian's skin: the hand-drawn wrinkle lines in his face's colour and normal maps read as scars at 1 m. box_figures.py
  `wrinkles` fills them from the surrounding skin (originals kept in textures/src), and his normal map is now Lorenzo's
  4096 px MetaHuman scan (same UV layout). Age shows through the grey in the hair and beard instead (estimate; HA Hadrian
  26.1 gives the beard, not the colour).

## Left out on purpose
Two complete models made from Google Earth pictures (Sketchfab "rjgarnicap", Zenodo 10345265): the uploader's
licence probably does not cover Google's images.

## The hidden tile mosaics (walk-through, 2026-12-19)
The twenty pixel creatures (shared/blender/invaders.py, placed by reference/invaders.json) are drawn for this
project. They copy no real artist's mosaics and use no outside assets. The chime that marks a find is made in code
(AMonumentsInvaders).
