# Statues for the arches

156 slots: all 80 arches of storey 3 and 76 of storey 2, without its four axial ones, which is our reading of the
published number (`statue_slots` in the past state's manifest). Ancient pictures (coins of Titus, the Haterii
relief) show figures there; no source read so far names them. The choice is therefore a reconstruction, and the
app must say so. The ruin has none.

## Files
- `statues.json`: the 32 figures with file, author, licence, source page, and how each is turned; also those left out.
- `statue_slots.json`: which figure stands in which arch, made by `blender/process_statues.py -- --slots`.
- `../assets/statues/manifest.md`: the same list to read, for the credits.

## Rules
- Gods, heroes and demigods only (no emperors), complete figures only. Two companions of Bacchus and Apollo
  count among the gods here: Silenus and the Muses Urania and Thalia.
- One figure is not ancient: Vulcan, 1861, after Thorvaldsen. No complete ancient Vulcan was found.
- No figure stands within eight bays of its twin, counting both storeys; each is used four to six times.
- The opening is 4.20 m wide and 6.45 m high. Standing figures are 3.70 m with their own base, seated ones 3.10 m,
  on a pedestal of 0.55 m: estimates.
- 150,000 triangles each, with three reduced levels made by Unreal.
- Paint follows the rules of the Pantheon project (`shared/blender/polychromy_palette.json`); which colour each figure
  wears is our choice.

## Adding a figure
The scans, the painter and its settings are shared with the Pantheon in `shared/` at the top of the repository
(`shared/README.md`); paths in `statues.json` are relative to this project's folder.
1. Put the scan in `shared/assets/statues/raw/<id>/`, add an entry to `statues.json` (`raw`, `file`, licence fields)
   and its licence to `shared/assets/statues/manifest.md`.
2. `blender -b --factory-startup --python blender/process_statues.py -- --raw <key>`; set `turn` until the picture
   in `shared/assets/statues/processed/` shows its front.
3. Regions and colours in `shared/blender/polychromy_regions.json` and `polychromy_palette.json`, then, in `shared/`,
   `tools/polychromy_venv/bin/python blender/paint_statues.py <key>` (about three minutes).
4. `process_statues.py -- <key> --slots`, then `ue/build.sh statues past`.
