# kit_more: retiarius, secutor, hoplomachus, provocator

> **In this project:** `kit/` holds every piece, the first pair's (murmillo, thraex) and these four types', with the
> smooth `...2` remakes beside the pieces they replace. `ue/build.sh gladiators` imports them to
> `/Game/Runtime/Gladiators/Kit` and the body `Gladiator_FullBody.fbx` (a MetaHuman body exported as a plain skeletal
> mesh) to `/Game/Runtime/Gladiators`. `AGhostGladiator::Dress` picks each type's pieces and prefers a `...2` remake.
> The paths below (`blender/kit`, `out/`, `/Game/Kit`) are those of the test project the kit was made in.


This folder holds the kit for four more gladiator types, built for the MetaHuman body `blender/Gladiator_FullBody.fbx` in its reference pose.

- **Script:** `bl_kit_more.py`. Run it with `blender -b --factory-startup -P bl_kit_more.py`. A full run takes about 3 s.
  - Add `-- noprev` to build and export only.
  - Add `-- pieces` to also render a check image of each piece to `logs/`.
- **Output:** 33 FBX files in `out/`: 19 new pieces, plus 14 smooth, bevelled remakes (`...2`) of the flat murmillo/thraex kit in `blender/kit`. The old files are untouched. The triangle and size log is `logs/bl_kit_more.json`.
- **Previews:** one image per panel in `prev/`. The contact sheet is `sheet.jpg`, with six rows: retiarius, secutor, hoplomachus, provocator, then murmillo and thraex in the remade kit. Each row shows the kit laid out, the kit worn on a posed body from two sides, and the helmet close up (for the retiarius, the spread net).
- **Colours in the previews:** new pieces are blue; the `...2` remakes are lighter blue. Every piece shown comes from `out/`.

## Conventions (the same as `scripts/bl_kit.py`)

I checked these by importing the FBX files again next to the old kit. Every piece comes back with an identity transform and in the same space.

- **Units and axes:** Blender metres. The body's left is +X, forward is −Y, up is +Z. Unreal mesh space is (x, −y, z) × 100, and the FBX round trip maps it.
- **Worn pieces** are modelled in body mesh space around the reference pose, with the origin at the mesh origin. Attach them with `AGhostGladiator::AddKit(Mesh, Bone)`, which applies `RefCS[Bone].Inverse()`. To use a plain bone attachment instead, attach to the bone and set the relative transform to `RefCS[Bone].Inverse()`. Scale is 1, as in the old kit; the figure's 1/K comes from `ComponentToWorld`.
- **Weapons** have their main grip at the origin and the business end along +X (Unreal +X). Blade edges and prongs spread along Blender Y (Unreal Y). +Z is up. `SetWeapon` puts the origin at the right fist, with X along the figure's blade direction.
- **Shields** have the middle of the face at the origin, the face pointing +X, and the top at +Z (`SetShield`).
- **Export:** one `SM_<Name>.fbx` per piece, with the same export call as `bl_kit.py` (selection only, mesh only, `mesh_smooth_type="FACE"`, no leaf bones).
  - **Difference from bl_kit.py:** faces are smooth, and edges sharper than 38–50° are split, so hard edges survive any normal import. Metal edges have 1–2 segment bevels or rolled-rim tubes where light catches.
- **Not included:** UVs, material slots (one default slot), collision and LODs. This matches the old kit; the ghost materials need none of them.

## Pieces

Bone positions are the reference-pose bone heads in Unreal component space, in cm. The worn-piece offset is always `RefCS[bone]^-1`, rotation included.

| File | Tris | Attach | Local offset / rotation | Scale | Notes |
|---|---|---|---|---|---|
| `SM_Galerus` | 3868 | `upperarm_l` (18.4, −3.2, 137.1) | `RefCS^-1` (mesh space) | 1 | Plate 25 cm front to back and about 39 cm along its curve. It rises 13.5 cm above the shoulder and flares outwards. It has a rolled top edge, three ribs, and a strap round the upper arm at 27 % of the bone. It is on `upperarm_l` because it was fixed to the top of the manica, so it rises with the arm. |
| `SM_ManicaUpperL` | 3452 | `upperarm_l` | `RefCS^-1` | 1 | Cut from the body skin and padded, with 7 bands. It mirrors the old right-arm `SM_ManicaUpper`. |
| `SM_ManicaLowerL` | 3440 | `lowerarm_l` (35.0, −2.4, 115.4) | `RefCS^-1` | 1 | 8 bands, wrist to elbow. |
| `SM_BeltWide` | 6900 | `pelvis` (0, 2.1, 95.7) | `RefCS^-1` | 1 | Broad belt (balteus), 11 cm, with raised edges. Below it, a subligaculum whose leg openings rise to the hips, and a front fold hanging to just below the crotch. Used by the retiarius, secutor and provocator. |
| `SM_Trident` | 1604 | weapon: right fist | origin = rear (right) hand grip | 1 | 1.83 m overall: butt at X −12 cm, tip at +171 cm. Three barbed prongs 21.6 cm long, 5 cm apart. Ridged grip wraps at X 0 (rear hand) and **X +60 cm (forward, left hand)**. Two-handed grip: right fist at the origin, left fist at +60 cm on the same X axis. With the net, it is held in the left hand at the +60 cm grip with the prongs down (see gaps). |
| `SM_Pugio` | 928 | weapon: fist (retiarius left; hoplomachus left, the shield hand) | origin = grip centre | 1 | Blade 22 cm long, waisted, with a midrib, 5.2 cm wide at the shoulders. Broad guard, grip swelling in the middle, disc pommel. Overall from X −5.8 to +27.1 cm. |
| `SM_NetFolded` | 4968 | weapon frame at the right fist | origin = fist; gathered neck along X | 1 | **Net state 1: held.** The gathered neck runs through the fist along X (±5 cm). The bundle hangs 46 cm down (−Z) and a little back (−X), with the 14 lead weights bunched at the bottom. It is a rigid mesh, so it hangs correctly only while the hand frame's Z stays up. |
| `SM_NetSpread` | 6128 | none (thrown) | origin = centre of the rim's circle; crown +Z; flight +X | 1 to 1.3 | **Net state 2: thrown.** A bell 2.12 m across and 0.72 m deep (a 3 m net opening; scale it up to 1.3 for full spread). It has 36 radial and 11 ring cords (about 18 cm mesh), a perimeter rope and 24 lead weights. The rim is scalloped between the weights. The rope's ends trail 0.7 m back towards −X; a cable to the wrist is not modelled. To throw, swap `SM_NetFolded` for this mesh at release, then scale it from about 0.3 to 1 over the 0.3–0.5 s flight (fighting.md R1). |
| `SM_SecutorHelmet` | 6642 | `head` (0, −0.1, 156.1) | `RefCS^-1` | 1 | Smooth egg enclosing the head, at least 2.2 cm clear of the skin. Two round eye holes 3 cm across on this face's eye sockets (x ±3.5 cm, z 162.7), with rolled rims. Low fin crest from brow to nape, at most 4 cm high. The neck flange flares at the back. The face piece's edge is marked at the temples. |
| `SM_HoplomachusHelmet` | 8192 | `head` | `RefCS^-1` | 1 | Bowl with a brim 3.4 cm wide at the front and 6.4 cm at the back, sloping down, with a rolled edge. The visor's upper half is a grille 112° wide from the brow to below the eyes; the lower half is a plate in two halves meeting down the middle. An arched crest holder carries a horsehair comb that falls behind, and there is a feather in a holder on each side. |
| `SM_Parma` | 4616 | shield (`SetShield`) | origin = middle of the face | 1 | Round, 44 cm across, domed 7 cm, bronze 5 mm. Rolled rim, two raised rings, a small central boss. Behind: an arm band at the middle and a hand grip 15 cm towards Unreal +Y (the holder's right). The pugio is held in this hand. |
| `SM_Hasta` | 954 | weapon: right fist | origin = right-hand grip, 65 cm from the butt | 1 | 1.97 m overall: butt spike at X −65 cm, tip at +132 cm. Shaft 2.6 cm thick. Socketed leaf head 25 cm long with a midrib. Grip wrap at the origin. |
| `SM_ProvocatorHelmet` | 7648 | `head` | `RefCS^-1` | 1 | Close bowl with no brim and no crest. Deep neck guard sloping down and out at the back, with a ridge at its root. A visor over the whole face with two round eye openings 5.1 cm across, covered by grilles and with rolled rims. The visor's edge runs across the brow and down in front of the ears. There is a feather holder and a feather on each side. |
| `SM_Cardiophylax` | 4388 | `spine_05` (0, 0.2, 129.4) | `RefCS^-1` | 1 | Rectangular plate 20.5 × 15 cm on the upper chest, 1.2 cm off the skin, stiffened so it bridges the breastbone. Rolled rim, an inner border and 4 studs. Straps run over the shoulders, cross on the back, and meet a band round the ribs at z 121.5. The plate and straps are one rigid piece on `spine_05`, so strong bends of the lower spine slide the band over the skin. |
| `SM_ProvocatorScutum` | 4672 | shield (`SetShield`) | origin = middle of the face | 1 | 62 × 92 cm, curved 9 cm across, corners rounded at 5 cm radius, bound edge. Central boss 13 cm across with a ring, and a spine. The grip is behind the boss at X −5 cm. |

### Hoplomachus greaves (new)

The record says "high greaves reaching to mid-thigh" (Wikipedia: Hoplomachus, after Junkelmann) but does not say how they were made. A rigid one-piece greave over a bending knee would cut into the thigh, so each leg gets two parts that overlap over the knee.

| File | Tris | Attach | Local offset / rotation | Scale | Notes |
|---|---|---|---|---|---|
| `SM_HoplGreaveL` / `R` | 3644 each | `calf_l` / `calf_r` (±10.8, 1.0, 48.5) | `RefCS^-1` | 1 | Shin greave from the ankle to about 7 cm above the knee, open at the back. Raised knee boss and three ridges. Its top stands 1 cm further out so it clears the legging's lower edge. |
| `SM_HoplGreaveThighL` / `R` | 2388 each | `thigh_l` / `thigh_r` (±8.7, 1.9, 92.9) | `RefCS^-1` | 1 | Thigh guard from the knee to mid-thigh (48 % of the thigh bone), over the front and sides, 2.7 cm off the skin so it sits over `SM_LeggingL2`/`R2`. |

### Remakes of the murmillo/thraex kit (`...2`)

These are re-modelled from `scripts/bl_kit.py`'s shapes and parameters; that script and `blender/kit` were not edited. The changes are:
- Smooth faces with hard edges split.
- 1 mm bevels on shell rims.
- Body-cut edges relaxed so they run clean.
- Each piece decimated to about 8k triangles or fewer.
- Rolled edges on the helmet brims and lower shells.
- Finger-ridged grips and lathed pommels and guards on the swords, and a midribbed blade section.
- Shields: corners rounded at 1.5 cm, a ring round the boss, a grip behind.

Attachment is as in `GhostTestMode.cpp`.

| File | Tris | Attach (as the old piece) |
|---|---|---|
| `SM_ManicaUpper2` | 4326 | `upperarm_r` |
| `SM_ManicaLower2` | 3776 | `lowerarm_r` |
| `SM_GreaveLowL2` | 2596 | `calf_l` |
| `SM_GreaveHighL2` / `SM_GreaveHighR2` | 3500 each | `calf_l` / `calf_r` |
| `SM_LeggingL2` / `SM_LeggingR2` | 5090 each | `thigh_l` / `thigh_r` |
| `SM_Belt2` | 8050 | `pelvis` |
| `SM_MurmilloHelmet2` | 7976 | `head` |
| `SM_ThraexHelmet2` | 7838 | `head` |
| `SM_Gladius2` | 918 | weapon (`SetWeapon(.., false)`) |
| `SM_SicaThraex2` | 990 | weapon (`SetWeapon(.., true)`) |
| `SM_Scutum2` | 4672 | shield |
| `SM_Parmula2` | 4612 | shield (added so the thraex kit is complete) |

### The kits

| Type | Worn | Weapon | Shield |
|---|---|---|---|
| **Retiarius** | `SM_Galerus`, `SM_ManicaUpperL`, `SM_ManicaLowerL`, `SM_BeltWide` | `SM_Trident` (two-handed), `SM_Pugio`; `SM_NetFolded` → `SM_NetSpread` | none |
| **Secutor** | `SM_SecutorHelmet`, `SM_ManicaUpper2`, `SM_ManicaLower2`, `SM_GreaveLowL2`, `SM_BeltWide` | `SM_Gladius2` | `SM_Scutum2` (the murmillo's, Dunkle p. 112) |
| **Hoplomachus** | `SM_HoplomachusHelmet`, `SM_ManicaUpper2`, `SM_ManicaLower2`, `SM_HoplGreaveL`/`R`, `SM_HoplGreaveThighL`/`R`, `SM_LeggingL2`/`R2`, `SM_Belt2` | `SM_Hasta` (right); `SM_Pugio` (left, the shield hand) | `SM_Parma` |
| **Provocator** | `SM_ProvocatorHelmet`, `SM_Cardiophylax`, `SM_ManicaUpper2`, `SM_ManicaLower2`, `SM_GreaveHighL2` (just above the knee, as the record says), `SM_BeltWide` | `SM_Gladius2` | `SM_ProvocatorScutum` |
| Murmillo | `SM_MurmilloHelmet2`, `SM_ManicaUpper2`, `SM_ManicaLower2`, `SM_GreaveLowL2`, `SM_Belt2` | `SM_Gladius2` | `SM_Scutum2` |
| Thraex | `SM_ThraexHelmet2`, `SM_ManicaUpper2`, `SM_ManicaLower2`, `SM_GreaveHighL2`/`R2`, `SM_LeggingL2`/`R2`, `SM_Belt2` | `SM_SicaThraex2` | `SM_Parmula2` |

## Source notes (1st–2nd century AD)

These rest on `/Users/lukasz/dev/colosseum/reference/fighting.md` and on these sources:
- Dunkle, *Gladiators: Violence and Spectacle in Ancient Rome* (2008)
- Junkelmann, *Das Spiel mit dem Tod* (2000), cited through [Wikipedia: Retiarius](https://en.wikipedia.org/wiki/Retiarius) and the [list of gladiator types](https://en.wikipedia.org/wiki/List_of_Roman_gladiator_types)
- *Encyclopaedia Romana* (penelope.uchicago.edu)

Measurements marked (est.) are mine.

- **Retiarius.** The type appears in the 1st century AD; the Villa dei Quintili mosaic dates to about AD 130.
  - **Galerus:** a bronze guard attached to the top of the manica, projecting 12–13 cm beyond the shoulder and flared outwards (Junkelmann 59; Zoll 118). Three Pompeii examples are 30–35 cm long, about as wide, and weigh 1.1–1.2 kg (Jacobelli 13–14).
  - **Manica:** on the left arm (Junkelmann 59).
  - **Net:** round, about 3 m across, wide mesh, lead weights on the edge (Junkelmann 59). A rope runs round the perimeter with its ends tied to the wrist (Wisdom 31–32).
  - **Trident:** about a man's height (Auguet 57). Its prongs are 21.6 cm long, as on the bronze trident from Ephesus harbour, and 5 cm apart, as the Ephesus wounds are (Follain). That find is 2nd–3rd century; it is used here only for the dimensions.
  - **Dagger:** a long, straight-bladed pugio (Junkelmann 60).
  - **Belt and loincloth:** a subligaculum held by a wide belt (Junkelmann 59).
- **Secutor.** The type originated about AD 50 (Wikipedia: Secutor).
  - **Helmet:** smooth and rounded so a net or prongs cannot catch, with two small eye holes and a plain fin-like crest (Dunkle pp. 112–113; [Encyclopaedia Romana](https://penelope.uchicago.edu/encyclopaedia_romana/gladiators/secutorhelmet.html), with the Arles bronze figurine and a Herculaneum helmet whose face piece lifts from the eye piece). The 3 cm eye-hole size is an estimate (fighting.md).
  - **Arms and armour:** manica on the right arm, greave on the left leg, a curved rectangular scutum as the murmillo's, a gladius, and a balteus over the subligaculum (Dunkle p. 112; Wikipedia).
- **Hoplomachus.**
  - **Helmet:** the brimmed, grille-visored Pompeii type: 15 helmets from the gladiators' barracks, in sheet bronze about 1.5 mm thick, now in Naples ([Encyclopaedia Romana](https://penelope.uchicago.edu/encyclopaedia_romana/gladiators/galea.html)). The hoplomachus' version has a plume and side feathers but no griffin (fighting.md). A Pompeii thraex-type helmet in the Louvre has feather holders on each side.
  - **Shield:** small, round, strongly convex and bronze, about 1.8 kg (Dunkle p. 127); 44 cm across (40–50 cm, est.).
  - **Spear and dagger:** a light thrusting spear (de.wikipedia; 1.8–2.0 m, est.), and a dagger held in the shield hand ([Encyclopaedia Romana](https://penelope.uchicago.edu/~grout/encyclopaedia_Romana/gladiators/hoplomachus.html)).
  - **Legs and arm:** quilted leggings with two high greaves, and a manica on the right arm (Wikipedia: Hoplomachus).
- **Provocator.**
  - **Helmet:** a visored helmet with no brim or crest, deep at the neck, with a feather on each side (Dunkle p. 101; [Encyclopaedia Romana](https://penelope.uchicago.edu/encyclopaedia_romana/gladiators/provocator.html), from the Berlin relief). A 1st-century provocator helmet is in the Naples museum. The round eye openings with grilles follow the Pompeii provocator helmets as described in secondary sources; I could not confirm them in a catalogue.
  - **Breastplate:** the cardiophylax is rectangular in the earlier, 1st-century form (Junkelmann pp. 37, 57–59). The crescent form is later, as on the 3rd-century Berlin relief. The size (20.5 × 15 cm) is an estimate.
  - **Other kit:** greave on the left leg reaching just above the knee, manica on the right arm, straight gladius, broad belt. The scutum is concave and rectangular, smaller than the murmillo's (62 × 92 cm, est.). The 3rd-century reinforcing ribs are left out.

## Known gaps

- **Left-hand weapons and the two-handed trident** need code. `GhostGladiator` has one weapon slot, in the right fist. To show these you would need:
  - A left-fist slot, using `Arm[0]` and `FistLocalPos[0]`.
  - IK for the second hand to the trident's +60 cm grip.
  - A swap of `SM_NetFolded` for `SM_NetSpread` at release.
- **The net is rigid,** with no cloth or rope simulation. The folded net hangs correctly only while the fist is roughly upright. The spread net's rope is a 0.7 m stub.
- **Hoplomachus greaves come in two parts** (shin and thigh) so the knee can bend. The sources give their reach, not whether the real greaves were one piece. When the knee bends hard, the two parts separate at the overlap.
- **Unreal still loads the old flat pieces.** `GhostTestMode.cpp` loads the old `/Game/Kit` names. Using the `...2` remakes means importing `out/` and changing those names; I did neither.
- **The posed previews are approximate.** Only the arms are posed (two-bone IK, open hands) and the torso stays square. Weapons sit at the finger-root centre, as `GhostGladiator` places them.
- **Helmets fit this MetaHuman only.** Clearances and eye positions were measured on this head and face; another head needs a re-run.
- **Fitted pieces follow one bone each.** The cardiophylax straps and the belt are rigid on a single bone, so extreme poses will show skin through the straps or the straps through the skin.
- **Estimates:** the trident's overall length (1.83 m), the prong plane, the scutum and breastplate sizes, the eye-hole and eye-opening sizes, and the net's mesh size are estimates, not measurements of finds.
