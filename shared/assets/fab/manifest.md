# Fab assets shared between the projects

Quixel Megascans surfaces from Fab, installed at the `4k_ue_high` tier (glTF import) in the Pantheon editor, kept here as
one shared copy (APFS clones) and cloned into each project's `Content/Fab/` at the same content path, so `/Game/Fab/...`
references resolve the same in both projects. Only this file is tracked; the assets are ignored by `shared/.gitignore`.

Licence for every set: Fab Standard Licence, free listing (Personal and Professional, no price, not limited-time).
Seller: Quixel Megascans. Approved by the user on 2026-12-20.

Layout: `Surfaces/<folder>/` is `/Game/Fab/Megascans/Surfaces/<folder>/`; `Support/` is the Fab master material the
instances use, `/Game/Fab/Materials/Standard/M_MS_Srf`, with its dependencies (`/Game/Fab/MaterialFunctions/QMF_*` and
`/Game/Fab/Textures/Standard/T_Default*`), to be cloned to `Content/Fab/` (without the `Support/` prefix).

Cloned into: `pantheon/ue/Pantheon/Content/Fab/` (install target) and `colosseum/ue/Colosseum/Content/Fab/` (2026-12-20; a Colosseum commandlet loaded all 13 instances and 49 textures, parent `M_MS_Srf` for each).

## Rough Wall Plaster

- fabUrl: https://www.fab.com/listings/41391afb-1689-48af-a559-2da5b171e90c
- seller: Quixel Megascans; licence: Fab Standard, free; tier: `4k_ue_high` (fileId `1bf988e922bc4ea797269fc706b5591c`)
- installed: 2026-12-20
- folder: `Rough_Wall_Plaster_ubqnfetaw`
- material instance: `/Game/Fab/Megascans/Surfaces/Rough_Wall_Plaster_ubqnfetaw/High/ubqnfetaw_tier_1/Materials/MI_ubqnfetaw` (parent `/Game/Fab/Materials/Standard/M_MS_Srf`)
- textures: B `T_ubqnfetaw_4K_B` 4096x4096; H `T_ubqnfetaw_4K_H` 4096x4096; N `T_ubqnfetaw_4K_N` 4096x4096; ORM `T_ubqnfetaw_4K_ORM` 4096x4096

## Travertine Marble

- fabUrl: https://www.fab.com/listings/3960dde2-40d3-467d-b972-409d044d10a5
- seller: Quixel Megascans; licence: Fab Standard, free; tier: `4k_ue_high` (fileId `6ff84da95df5432d9fd43ea20e9be987`)
- installed: 2026-12-20
- folder: `Travertine_Marble_wjpkbiev`
- material instance: `/Game/Fab/Megascans/Surfaces/Travertine_Marble_wjpkbiev/High/wjpkbiev_tier_1/Materials/MI_wjpkbiev` (parent `/Game/Fab/Materials/Standard/M_MS_Srf`)
- textures: B `T_wjpkbiev_4K_B` 4096x2048; H `T_wjpkbiev_4K_H` 4096x2048; N `T_wjpkbiev_4K_N` 4096x2048; ORM `T_wjpkbiev_4K_ORM` 4096x2048

## Roman Limestone Wall

- fabUrl: https://www.fab.com/listings/d8e4cf18-01f7-4e5c-bc6a-be51f317905c
- seller: Quixel Megascans; licence: Fab Standard, free; tier: `4k_ue_high` (fileId `df24b8194add4d02b2734e8022f35722`)
- installed: 2026-12-20
- folder: `Roman_Limestone_Wall_thzldg2qx`
- material instance: `/Game/Fab/Megascans/Surfaces/Roman_Limestone_Wall_thzldg2qx/High/thzldg2qx_tier_1/Materials/MI_thzldg2qx` (parent `/Game/Fab/Materials/Standard/M_MS_Srf`)
- textures: B `T_thzldg2qx_4K_B` 4096x4096; H `T_thzldg2qx_4K_H` 4096x4096; N `T_thzldg2qx_4K_N` 4096x4096; ORM `T_thzldg2qx_4K_ORM` 4096x4096

## Roman Brick Wall

- fabUrl: https://www.fab.com/listings/2ef80f4c-e219-479a-9ddb-6470fdb6d6aa
- seller: Quixel Megascans; licence: Fab Standard, free; tier: `4k_ue_high` (fileId `1a5010debe59406b86e4374302246e03`)
- installed: 2026-12-20
- folder: `Roman_Brick_Wall_tetmdb0k`
- material instance: `/Game/Fab/Megascans/Surfaces/Roman_Brick_Wall_tetmdb0k/High/tetmdb0k_tier_1/Materials/MI_tetmdb0k` (parent `/Game/Fab/Materials/Standard/M_MS_Srf`)
- textures: B `T_tetmdb0k_4K_B` 4096x4096; H `T_tetmdb0k_4K_H` 4096x4096; N `T_tetmdb0k_4K_N` 4096x4096; ORM `T_tetmdb0k_4K_ORM` 4096x4096

## Brick Wall Worn

- fabUrl: https://www.fab.com/listings/499d9ba7-f361-491c-b66e-c16c89bac34a
- seller: Quixel Megascans; licence: Fab Standard, free; tier: `4k_ue_high` (fileId `c9a177296f3a448393868cc41371130e`)
- installed: 2026-12-20
- folder: `Brick_Wall_Worn_sexkaitb`
- material instance: `/Game/Fab/Megascans/Surfaces/Brick_Wall_Worn_sexkaitb/High/sexkaitb_tier_1/Materials/MI_sexkaitb` (parent `/Game/Fab/Materials/Standard/M_MS_Srf`)
- textures: B `T_sexkaitb_4K_B` 4096x2048; N `T_sexkaitb_4K_N` 4096x2048; ORM `T_sexkaitb_4K_ORM` 4096x2048; no H map in this set

## Ziarat White Marble

- fabUrl: https://www.fab.com/listings/3a50ef74-5bf8-442a-ad74-37e31c53683c
- seller: Quixel Megascans; licence: Fab Standard, free; tier: `4k_ue_high` (fileId `e73d207023e14e66adef180b0210dfea`)
- installed: 2026-12-20
- folder: `Ziarat_White_Marble_tgzkdehv`
- material instance: `/Game/Fab/Megascans/Surfaces/Ziarat_White_Marble_tgzkdehv/High/tgzkdehv_tier_1/Materials/MI_tgzkdehv` (parent `/Game/Fab/Materials/Standard/M_MS_Srf`)
- textures: B `T_tgzkdehv_4K_B` 4096x4096; N `T_tgzkdehv_4K_N` 4096x4096; ORM `T_tgzkdehv_4K_ORM` 4096x4096; no H map in this set

## Roman Polished Marble Floor

- fabUrl: https://www.fab.com/listings/deb43b2d-7d33-4a00-a772-618d0384137f
- seller: Quixel Megascans; licence: Fab Standard, free; tier: `4k_ue_high` (fileId `015866d8d3584a4a8a7dea378a1e3356`)
- installed: 2026-12-20
- folder: `Roman_Polished_Marble_Floor_te3mahon`
- material instance: `/Game/Fab/Megascans/Surfaces/Roman_Polished_Marble_Floor_te3mahon/High/te3mahon_tier_1/Materials/MI_te3mahon` (parent `/Game/Fab/Materials/Standard/M_MS_Srf`)
- textures: B `T_te3mahon_4K_B` 4096x4096; H `T_te3mahon_4K_H` 4096x4096; N `T_te3mahon_4K_N` 4096x4096; ORM `T_te3mahon_4K_ORM` 4096x4096

## Wooden Planks

- fabUrl: https://www.fab.com/listings/a518be43-97f4-44e1-9276-8c398490abf0
- seller: Quixel Megascans; licence: Fab Standard, free; tier: `4k_ue_high` (fileId `82b80a69ad98432e9ebf7ab3d045305d`)
- installed: 2026-12-20
- folder: `Wooden_Planks_ubxldfwbw`
- material instance: `/Game/Fab/Megascans/Surfaces/Wooden_Planks_ubxldfwbw/High/ubxldfwbw_tier_1/Materials/MI_ubxldfwbw` (parent `/Game/Fab/Materials/Standard/M_MS_Srf`)
- textures: B `T_ubxldfwbw_4K_B` 4096x4096; H `T_ubxldfwbw_4K_H` 4096x4096; N `T_ubxldfwbw_4K_N` 4096x4096; ORM `T_ubxldfwbw_4K_ORM` 4096x4096

## Grey Marble Floor

- fabUrl: https://www.fab.com/listings/4f37c62e-3a3f-4799-994d-5c4795a13afb
- seller: Quixel Megascans; licence: Fab Standard, free; tier: `4k_ue_high` (fileId `4727d58270f84dc08b536176140221b9`)
- installed: 2026-12-20
- folder: `Grey_Marble_Floor_tfxkehvg`
- material instance: `/Game/Fab/Megascans/Surfaces/Grey_Marble_Floor_tfxkehvg/High/tfxkehvg_tier_1/Materials/MI_tfxkehvg` (parent `/Game/Fab/Materials/Standard/M_MS_Srf`)
- textures: B `T_tfxkehvg_4K_B` 4096x4096; H `T_tfxkehvg_4K_H` 4096x4096; N `T_tfxkehvg_4K_N` 4096x4096; ORM `T_tfxkehvg_4K_ORM` 4096x4096

## Cobblestone

- fabUrl: https://www.fab.com/listings/c156689a-7686-4a90-9433-a18267a136bd
- seller: Quixel Megascans; licence: Fab Standard, free; tier: `4k_ue_high` (fileId `087eed94fff346d8befdf6ca60c61e10`)
- installed: 2026-12-20
- folder: `Cobblestone_thjldijbw`
- material instance: `/Game/Fab/Megascans/Surfaces/Cobblestone_thjldijbw/High/thjldijbw_tier_1/Materials/MI_thjldijbw` (parent `/Game/Fab/Materials/Standard/M_MS_Srf`)
- textures: B `T_thjldijbw_4K_B` 4096x4096; H `T_thjldijbw_4K_H` 4096x4096; N `T_thjldijbw_4K_N` 4096x4096; ORM `T_thjldijbw_4K_ORM` 4096x4096

## Red Roof Tiles

- fabUrl: https://www.fab.com/listings/9303c8fc-27ac-4681-ba19-8538254c09ec
- seller: Quixel Megascans; licence: Fab Standard, free; tier: `4k_ue_high` (fileId `26c9dcb38dcb4c25aa434a8221ddbe9a`)
- installed: 2026-12-20
- folder: `Red_Roof_Tiles_tfqnfggs`
- material instance: `/Game/Fab/Megascans/Surfaces/Red_Roof_Tiles_tfqnfggs/High/tfqnfggs_tier_1/Materials/MI_tfqnfggs` (parent `/Game/Fab/Materials/Standard/M_MS_Srf`)
- textures: B `T_tfqnfggs_4K_B` 4096x2048; N `T_tfqnfggs_4K_N` 4096x2048; ORM `T_tfqnfggs_4K_ORM` 4096x2048; no H map in this set

## Stone Wall

- fabUrl: https://www.fab.com/listings/590fa9e2-eb48-4131-8d4d-4eea87d496ac
- seller: Quixel Megascans; licence: Fab Standard, free; tier: `4k_ue_high` (fileId `eeab0ea3525245319db0cb6f153aec58`)
- installed: 2026-12-20
- folder: `Stone_Wall_teqlebdg`
- material instance: `/Game/Fab/Megascans/Surfaces/Stone_Wall_teqlebdg/High/teqlebdg_tier_1/Materials/MI_teqlebdg` (parent `/Game/Fab/Materials/Standard/M_MS_Srf`)
- textures: B `T_teqlebdg_4K_B` 4096x4096; H `T_teqlebdg_4K_H` 4096x4096; N `T_teqlebdg_4K_N` 4096x4096; ORM `T_teqlebdg_4K_ORM` 4096x4096

## Stucco Wall

- fabUrl: https://www.fab.com/listings/4daf54ce-26f6-42fa-aa20-1674fb7be8ba
- seller: Quixel Megascans; licence: Fab Standard, free; tier: `4k_ue_high` (fileId `20684dffbabf4c2790e609f877132c11`)
- installed: before 2026-12-20 (earlier session)
- folder: `Stucco_Wall_ugxodcls`
- material instance: `/Game/Fab/Megascans/Surfaces/Stucco_Wall_ugxodcls/High/ugxodcls_tier_1/Materials/MI_ugxodcls` (parent `/Game/Fab/Materials/Standard/M_MS_Srf`)
- textures: B `T_ugxodcls_4K_B` 4096x4096; H `T_ugxodcls_4K_H` 4096x4096; N `T_ugxodcls_4K_N` 4096x4096; ORM `T_ugxodcls_4K_ORM` 4096x4096

## Flagstone Floor (vhogcgc): the Pantheon's streets

- fabUrl: https://www.fab.com/listings/0eaa27af-6f3f-41d9-a939-a3b2c27a4b50
- seller: Quixel Megascans; licence: Fab Standard, free; tier: `4k_ue_high` (fileId `9585b81a30854c7084403901baee9fa9`)
- installed: 2026-12-20 (chosen by the user from the road paving samples, "Flagstone B"; Pantheon project and this
  shared copy; not cloned to the Colosseum)
- folder: `Flagstone_Floor_vhogcgc`
- material instance: `/Game/Fab/Megascans/Surfaces/Flagstone_Floor_vhogcgc/High/vhogcgc_tier_1/Materials/MI_vhogcgc` (parent `/Game/Fab/Materials/Standard/M_MS_Srf`)
- textures: B `T_vhogcgc_4K_B` 4096x4096; H `T_vhogcgc_4K_H` 4096x4096; N `T_vhogcgc_4K_N` 4096x4096; ORM `T_vhogcgc_4K_ORM` 4096x4096; scan 2x2 m
- used by: `/Game/Materials/MI_Road_Flagstone` (parent `M_Paving`, `material_lib.build_paving_master`; 300 cm tile),
  made by `pantheon/ue/scripts/build_scene.py` `pave_roads` on the `Ground` plane
- the 2K sample of this set (`Medium/vhogcgc_tier_2`) is still in the Pantheon project for
  `/Game/Samples/Paving/MI_Paving_FlagstoneB`; it is not part of this shared copy

## Road paving samples (2026-12-20): decided

Four sets were installed at `2k_ue_mid` in the Pantheon project for the paving comparison
(`pantheon/renders/materials/paving/`). The user chose Flagstone Floor vhogcgc (above, now at 4K). The other three were
removed from the Pantheon project on 2026-12-20, with their sample instances in `/Game/Samples/Paving/` (nothing else
referenced them): Flagstone Floor vl1iaf0lw (https://www.fab.com/listings/c63d811e-3d13-4319-92fc-9d055b1ce989),
Stone Pavement ud4iagfew and Cobblestone Road thxqebsaw. Cobblestone (thjldijbw, above) predates the samples and stays.
