# Sources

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

## Left out on purpose
Two complete models made from Google Earth pictures (Sketchfab "rjgarnicap", Zenodo 10345265): the uploader's
licence probably does not cover Google's images.
