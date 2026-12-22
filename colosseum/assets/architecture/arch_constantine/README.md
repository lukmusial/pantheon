# Arch of Constantine relief height maps

Eight-bit greyscale height maps (white is high) at 1.5 cm a pixel, read by `blender/arch_constantine.py`
and displaced into true relief geometry. They are not scans: each was made from a photograph by
perspective-correcting the panel, then estimating height from local detail (where the figures stand)
and local brightness (how they are modelled), with smooth shapes such as shields and horses filled in.
They give the right composition and relief at a distance and only an impression of it up close.

Because they are derived from the photographs below, each map carries the licence of its source;
the CC BY-SA ones are shared under the same licence.

| Maps | Source photograph | Author | Licence |
|---|---|---|---|
| aur_n1, aur_n2 | [ArcoCostRilMAurN1-2.jpg](https://commons.wikimedia.org/wiki/File:ArcoCostRilMAurN1-2.jpg) | MM (Wikimedia Commons) | CC BY-SA 4.0 |
| aur_n3, aur_n4 | [ArcoCostRilMAurN3-4.jpg](https://commons.wikimedia.org/wiki/File:ArcoCostRilMAurN3-4.jpg) | MM | CC BY-SA 4.0 |
| aur_s1, aur_s2 | [ArcoCostRilMAurS1-2.jpg](https://commons.wikimedia.org/wiki/File:ArcoCostRilMAurS1-2.jpg) | MM | CC BY-SA 4.0 |
| aur_s3, aur_s4 | [ArcoCostRilMAurS3-4.jpg](https://commons.wikimedia.org/wiki/File:ArcoCostRilMAurS3-4.jpg) | MM | CC BY-SA 4.0 |
| ton_n1, ton_n2, fri_ne | [ArcoCostTondiAdrN1-2.jpg](https://commons.wikimedia.org/wiki/File:ArcoCostTondiAdrN1-2.jpg) | MM | CC BY-SA 4.0 |
| ton_n3, ton_n4, fri_nw | [ArcoCostTondiAdrN3-4.jpg](https://commons.wikimedia.org/wiki/File:ArcoCostTondiAdrN3-4.jpg) | MM | CC BY-SA 4.0 |
| ton_s1, ton_s2, fri_sw | [ArcoCostTondiAdrS1-2.jpg](https://commons.wikimedia.org/wiki/File:ArcoCostTondiAdrS1-2.jpg) | MM | CC BY-SA 4.0 |
| ton_s3, ton_s4, fri_se | [ArcoCostTondiAdrS3-4.jpg](https://commons.wikimedia.org/wiki/File:ArcoCostTondiAdrS3-4.jpg) | MM | CC BY-SA 4.0 |
| ton_east, fri_east | [RomaArcoCostantinoTondoEst.jpg](https://commons.wikimedia.org/wiki/File:RomaArcoCostantinoTondoEst.jpg) | MM | Public domain |
| ton_west, fri_west | [Arco di costantino, tondi di costantino 02.JPG](https://commons.wikimedia.org/wiki/File:Arco_di_costantino,_tondi_di_costantino_02.JPG) | Sailko | CC BY 2.5 |
| spa_* (spandrels; the north face reuses them) | [Arch of Constantine (Rome) - South side, from Via triumphalis.jpg](https://commons.wikimedia.org/wiki/File:Arch_of_Constantine_(Rome)_-_South_side,_from_Via_triumphalis.jpg) | NikonZ7II | CC BY-SA 4.0 |
| tra_west | [Arch of Constantine, Trajanic frieze panel Attic West, Rome (8130481114).jpg](https://commons.wikimedia.org/wiki/File:Arch_of_Constantine,_Trajanic_frieze_panel_Attic_West,_Rome_(8130481114).jpg) | Carole Raddato | CC BY-SA 2.0 |
| tra_east | [Fregio di Traiano 04.JPG](https://commons.wikimedia.org/wiki/File:Fregio_di_Traiano_04.JPG) | Sailko | CC BY 2.5 |
| tra_pw | [RomaArcoCostantinoGrFregioTraianForniceLatoW.jpg](https://commons.wikimedia.org/wiki/File:RomaArcoCostantinoGrFregioTraianForniceLatoW.jpg) | MM | Public domain |
| tra_pe | [Fregio di Traiano 02.JPG](https://commons.wikimedia.org/wiki/File:Fregio_di_Traiano_02.JPG) | Sailko | CC BY 2.5 |
| ped_vic_a, ped_vic_b, ped_sol_a, ped_sol_b | [Arco di costantino, plinti 08](https://commons.wikimedia.org/wiki/File:Arco_di_costantino,_plinti_08.JPG), [09](https://commons.wikimedia.org/wiki/File:Arco_di_costantino,_plinti_09.JPG), [11](https://commons.wikimedia.org/wiki/File:Arco_di_costantino,_plinti_11.JPG) | Sailko | CC BY 2.5 |

## Scanned captives and a scanned tondo (2026-12-21)

Made by `blender/arch_constantine_scans.py` from raw scans kept in `shared/assets/statues/raw/<record>/model.glb`
(not in git); placed by `blender/arch_constantine_dacians.py`. `dacians/dacians.json` lists every file with its
triangles and source.

| Files | Scan | Author | Licence |
|---|---|---|---|
| dacians/Dacian_ludovisi_left.fbx, dacians/Dacian_ludovisi_leftHead.fbx | [Dacian On the Left](https://sketchfab.com/3d-models/dacian-on-the-left-8ef08ba64d0e47cf8713c9a32d158ca0) (mirror: [Zenodo 10379781](https://zenodo.org/records/10379781)) | kemcclin | CC BY 4.0 |
| dacians/Dacian_ludovisi_right.fbx, dacians/Dacian_ludovisi_rightHead.fbx | [Dacian on the Right](https://sketchfab.com/3d-models/dacian-on-the-right-b614f5b7823042979c5d1d2e30691fff) (mirror: [Zenodo 10241280](https://zenodo.org/records/10241280)) | kemcclin | CC BY 4.0 |
| ton_n3_cast.png | [Moulage de l'un des tondi d'Hadrien](https://sketchfab.com/3d-models/moulage-de-lun-des-tondi-dhadrien-e6ba3288948f4ee1b3b2dbfb70420e36) (mirror: [Zenodo 10308378](https://zenodo.org/records/10308378)) | Université Paris 1 Panthéon-Sorbonne; model by Constance Thirouard and Emma Legrand | CC BY 4.0 |

ton_n3_cast.png also takes the photo map ton_n3.png (CC BY-SA 4.0, above) where the cast does not show the carving:
along its cut edge and in the ground strip under the figures.

**The figures.** The two scans are the captive Dacians of the Casino dell'Aurora in Rome, statues of the same
Trajanic type as the eight on the arch. Each is scaled to 2.93 m with its own low base (the height the generated
figure was fitted to on the photograph of the south face), cut to 60,000 triangles, its holes filled (the open back
and underside, where the statue stood against a wall), and split in two: the head and the crossed hands, which on the
arch are Pietro Bracci's white marble restorations of 1732, and the pavonazzetto body. All eight plinths get one of the
two, plain or mirrored, turned by 2 to 4 degrees (`SLOTS` in arch_constantine_dacians.py): each face shows both
scans both ways round, symmetric about the arch's middle.

Compared with the photographs of the eight on the arch (MM, Wikimedia Commons, ArcoCostDaceN1-N4, S1-S4, CC BY-SA 4.0):
- Matches: the standing pose with the hands crossed in front at the waist, the cloak (sagum) pinned on the right
  shoulder and falling behind, the belted tunic to the knees, the baggy trousers, the long beard and hair, the low
  base, the height on the plinth.
- Differs: headgear. On the arch three or four figures wear the soft Dacian cap (pileus) — clearly N2, S2 and S3,
  possibly N3 — and the rest are bareheaded; both scans are bareheaded, so the capped ones are not shown. N1 holds his
  right hand to his chest instead of crossing both hands. The arch's heads and hands are 18th-century restorations;
  the scans' heads are those of the Ludovisi statues. No caps were added to the scans. The mirrored copies wear the
  cloak pinned on the left shoulder, which the photographs do not show on the arch.
- Alternative for the capped figures: Scan the World's "Statue of a Dacian" (Naples, wearing the pileus; Zenodo
  21646435, CC BY-NC-SA 4.0 on Zenodo, not confirmed on the original MyMiniFactory page). If the user approves it:
  add a "naples" entry to SCANS in arch_constantine_scans.py (record 21646435; its neck and hand fractions read off a
  check picture), run the script with `naples`, and point the capped slots to it in `SLOTS` (if the photographs are
  numbered left to right as seen: S2 = k 2, S3 = k 4, N2 = k 5); adaptations of it would be shared under CC BY-NC-SA.

**The tondo.** The cast's scan was made into a height map along the disc's axis (4 mm a pixel), the field behind the
figures flattened (the cast is slightly tilted and bowed), and the map turned, scaled and shifted to line up with
the photo map. The cast's own relief is 0.19 m deep; it is drawn on a 12 mm grid. The cast is a low-resolution
scan (93,000 triangles), so the figures are soft, but their shapes and depth are real.
