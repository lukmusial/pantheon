# Licences of the MakeHuman audience assets

The near audience figures (blender/crowd_mh_cast.py, blender/crowd_mh.py) are built from MakeHuman assets. The
copies kept in `src/` are the files the cast uses, unchanged. `cast/` holds the base figures made from them
(MakeHuman base mesh with targets applied, rig and parts fitted): derived works under the same terms as their
parts.

## Tools

- MPFB 2.0.18, MakeHuman's add-on for Blender (GPL 3 for its code). Used only to build `cast/` and run from a
  scratch Blender profile; not part of the project and not shipped (add-on-mpfb-v2.0.18.zip from the MakeHuman
  community's download, sha256 c075b3e9b94b8e5556a5f03f4653602d02ea306de08126e8f55ed6dee28a2dad).
- MakeHuman's base mesh, its targets (face, body, age, proportions) and the game-engine rig come with MPFB's data
  and are CC0 (https://github.com/makehumancommunity/mpfb2, data licence notes).

## Assets in `src/`

| asset | kind | author | licence | source |
|---|---|---|---|---|
| short01, short02, short04, afro01, braid01 | hair | MakeHuman team | CC0 | MakeHuman system assets, makehuman_system_assets_cc0.zip, https://static.makehumancommunity.org/assets/assetpacks/makehuman_system_assets.html |
| eyebrow001-012, eyelashes01-04, eyes (high-poly, low-poly, materials) | face parts | MakeHuman team | CC0 | as above |
| skins: young / middleage / old, caucasian / asian, male / female, young_caucasian_male2, young_caucasian_female2 | skin textures | MakeHuman team | CC0 | as above |
| culturalibre_hair_02 | hair | culturalibre | CC0 | http://www.makehumancommunity.org/node/2892 (asset pack hair01) |
| rehmanpolanski_hair_bun_brown | hair | RehmanPolanski | CC0 | http://www.makehumancommunity.org/node/2477 (asset pack hair01) |
| culturalibre_faun_beard | beard | culturalibre | CC0 | http://www.makehumancommunity.org/node/2356 (asset pack bodyparts05) |
| grinsegold_beard_sigmund_wip | beard | grinsegold | CC0 | http://www.makehumancommunity.org/node/877 (asset pack bodyparts05) |
| grinsegold_full_beard | beard | grinsegold | CC BY 4.0 | http://www.makehumancommunity.org/node/188 (asset pack bodyparts06) |
| elvs_scruffy_beard1 | beard | Elvaerwyn | CC BY 4.0 | http://www.makehumancommunity.org/node/2611 (asset pack bodyparts06) |

The asset packs are at https://static.makehumancommunity.org/assets/assetpacks/ (bodyparts05.html,
bodyparts06.html, hair01.html); the licence of each asset above is the one the pack's own metadata gives
(packs/*.json in the downloads).

Attribution for the two CC BY assets: "Full beard" by grinsegold and "Scruffy beard 1" by Elvaerwyn, from the
MakeHuman community asset repository, licensed CC BY 4.0. They are used as fitted to the figures and recoloured.

Note: some community files (culturalibre_hair_02 among them) carry a template line "author MHteam, license
AGPL3" in their .mhclo header, left from the tool that wrote them; the asset repository and the pack metadata give
CC0 (or CC BY, as listed). We go by the repository.

Not kept: short03 (its fringe fell over the eyes), cortu_short_messy_hair, elvs_reverse_french_braid_bun and
wdg_scruffy_beard were tried and dropped.
