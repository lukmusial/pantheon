# The film's sound: slots, sources and licences

`tools/film_mix.py` mixes the sound track from the render's `cues.csv` and the recordings in `assets/sound/`, one file
per slot (`<slot>.wav`, `.flac`, `.mp3` or `.ogg`; one-shots may have extra takes `<slot>_1`, `<slot>_2` and so on).
A missing slot is left silent. Record every file used here, with its author, source and licence; the film's end
card credits them.

## Slots

| Slot | Kind | What | Source |
|---|---|---|---|
| `crowd_murmur` | loop | a large stadium crowd waiting, talking (no music, no announcements, no modern chants) | CC0 recording |
| `crowd_cheer` | loop | the same crowd cheering steadily | CC0 recording |
| `crowd_roar` | one-shot, 2-4 takes | a sudden roar at a goal or a knock-down, 3-6 s | CC0 recording |
| `clash` | one-shot, 4-6 takes | sword on a shield or a sword, metal on wood and bronze | CC0 recording |
| `city_ancient` | loop | a town without engines: voices, carts, a market far off | CC0 recording |
| `wind` | loop | steady light wind, outdoors | CC0 recording |
| `wind_gust` | one-shot | one gust, 2-3 s (under the switch) | CC0 recording |
| `birds` | loop | city birds (sparrows, swifts, gulls) | CC0 recording |
| `city_modern` | loop | distant traffic of a city | CC0 recording |
| `fountain` | loop | water falling from many small spouts into a wide stone basin, steady, no birds, no people (the Meta Sudans; the engine only, `tools/film_mix.py` does not use it) | generated effect |
| `announcer` | voice | the herald's call (script below), about 12 s | paid AI voice, approved per use |
| `salute` | voice | the gladiators' salute, "Ave! Imperator! Morituri te salutant!", eight men barking it, about 4.7 s | paid AI voice, approved per use |
| `call_habet`, `call_verbera`, `call_iugula`, `call_mitte` | voice | single shouts from the crowd, several voices | paid AI voice, approved per use |

Timing: the announcer starts at 24 s, as the camera comes out onto the sand; the salute at 37.65 s, 0.15 s after
the swords go up, so "Ave!" comes as they reach the top. Both get an arena echo in the mix. In the engine the crowd falls
quiet when the herald calls the gladiators on: the murmur alone, about 18 dB under the cheering bed, through the walk to the line, the
greeting and the shout (AColosseumArena::HushCrowd; the crowd's excitement settles too). As the shout ends the whole
cavea roars (all 24 emitters, twice, 2.5 s apart), the excitement goes to its height for 4 s and then dies away as
after any roar. The weapons stay up until then, with a thrust on each stressed syllable (ColosseumSound.cpp SaluteTakes, ColosseumArena.cpp
PumpOf), then come down, and each pair sets off half a second after its men stand at attention.

## Script (Latin)

Announcer (praeco), declaiming, unhurried, a strong male voice:

> Audite, Quirites! Imperator Caesar Traianus Hadrianus Augustus munus vobis edit!
> Gladiatorum paria quattuor! Pugnabunt usque ad victoriam!
> Favete, cives, et spectate!

Gladiators, eight male voices in unison (or two, layered), shouted towards the box:

> Ave, Imperator, morituri te salutant!

Crowd shouts: "Habet, hoc habet!", "Verbera!", "Iugula!", "Mitte!"

Pronunciation: restored classical Latin (c always as k, v as w, ae as in "eye"): *kwee-REE-tays*, *KAI-sar
trai-YAH-noos hah-dree-AH-noos ow-GOOS-toos*, *MOO-noos WOH-bees EH-dit*, *mo-ri-TOO-ree tay sa-LOO-tant*.

## Recordings used

All slots were generated on 2026-12-15 with ElevenLabs, made by `tools/elevenlabs_sound.py`, which lists every prompt and voice:
- **Voices:** eleven_v3 text to speech, with the premade voices George, Daniel, Harry, Adam, Charlie, Callum and Bill.
- **Effects and loops:** eleven_text_to_sound_v2.

The raw downloads are in `assets/sound/raw/`.

- **Herald:**
  - In use: George, the Latin as written, 17.4 s, starting at 20 s down the gate passage (`ANNOUNCER_AT`).
  - Kept for comparison: George and Daniel reading the classical respelling (`announcer_1`, `announcer_2`, 25 and 30 s).
- **Salute:** four voices (Harry, Adam, Charlie, Callum). `salute.wav` layers them with 35 ms offsets (the 2D mix,
  `tools/film_mix.py`); `salute_1.wav` to `salute_4.wav` hold one voice each (Adam, Callum, Charlie, Harry), at the same
  loudness, for the engine. The engine plays the salute from four places 30 ms apart: the layered track from each of
  them gave a comb echo, heard as a buzz (autocorrelation 0.46 at 30 ms in film 3's mix), so each place has its own voice.
  - In use since 2026-12-22 (the user found the first takes meek, then theatrical): the third recording,
    `salutebark_*` ("[shouting] [curt] [fast]", the natural setting), made eight men by `tools/salute_shout.py`: each
    take's pauses cut, the take sped to 4.5 s of speech, doubled 2 and 3.5 semitones down, saturated, compressed, an
    arena slap, -17 LUFS (the first takes were at -24.5). The script prints the stressed syllables' times for the
    arena's pumps (ColosseumSound.cpp `SaluteTakes`). The first recording (`salute_<voice>`) and the second
    (`salutehard_*`, `salutehard2_*`: drawn out, and the long direction gave extra words) are kept in `raw/`.
- **Crowd shouts:** three voices each (Harry, Bill, Callum).
- **Loops** of 30 s and **one-shots** are as listed in the script.
- **Fountain** (2026-12-16): one generation, 30 s, looping; steady at -27 to -28 dB a second with splashes peaking -2 to -8 dB, its energy between 1 and 12 kHz, the loop's seam level. Checked by measuring only; nobody has listened to it yet.

Licence: ElevenLabs terms for the account's plan. The film is non-commercial. Credit on the end card: "Voices and sound effects generated with ElevenLabs (elevenlabs.io)".

## In the engine: spatial sound (2026-12-15)

The same recordings play in Unreal as sources placed in the world (`ue/Colosseum/Source/Colosseum/ColosseumSound.cpp`,
imported by `ue/scripts/sound.py`, `ue/build.sh sound`, into `/Game/Runtime/Sound`). The walk-through hears them live;
the film records them (`ue/film.sh`: `mix_ue.wav` in the render folder). `tools/film_mix.py` stays as the fallback
(`FILM_SOUND=0 ue/film.sh ...` renders without sound, as before).

Sources, Blender metres (Unreal cm = (x, -y, z) x 100):

| Source | Where | When |
|---|---|---|
| crowd bed | 24 emitters: 12 wedges x 2 tiers, 10 m and 27 m out from the arena's edge, 1.5 m over the seats; each a murmur and a cheer loop, started at its own place in the file | always in the past with ghosts on; murmur to cheer by the arena's excitement, up to +4 dB where the wave of cheering is |
| roars | 6 crowd emitters: the lower wedge nearest the fight and every 120 degrees round, with upper ones between | each landed blow, 0.15-0.35 s after |
| shouts | a seat 6-16 m up the lower tier on the fight's side | "Habet" 0.7 s after a hit; "Verbera/Iugula/Mitte" after some clashes when the crowd is excited |
| herald | (0, -23, 3): a speaker's platform against the podium wall under the emperor's box (the box itself takes the podium to 5.15 m from the arena) | film 20 s; the walk-through each time the eight go back to the line |
| salute | the four pairs on the line before the box, 1.6 m up, 30 ms apart, one voice each (`salute_1..4`) | film 37.65 s; the walk-through 0.15 s after the weapons go up |
| salute roar | all 24 crowd emitters, twice, 2.5 s apart | as the salute's shout ends (the crowd hushed from the herald's call until then) |
| clashes | each bout's fight centre, 1.2 m up | each bout's own blow caught on a shield, and each hit (`AColosseumArena::GetBoutClashes/GetBoutHits`) |
| ancient city | 16 loops: 6 round the piazza (30 m out), 6 in the streets (about 250 m), 4 beyond (about 480 m) | the past |
| fountain | (-125.6, -59.1, 2): the Meta Sudans's axis, at the height of its falls. Full within the pool (8 m), then as 1/r, faded to nothing between 25 and 50 m from the axis (`FountainAtt`); no occlusion (the source is inside the drum); volume 1.0 | the past |
| wind | not placed (2D) | the ruin; in the past a little, rising with height |
| birds | 5: two on the standing north wall's top, one on the broken inner ring to the south, two in trees on the piazza | the ruin; each sings 2.5-6 s, then is quiet 10-28 s |
| modern city | 5 loops at the map's edges, about 700 m out | the ruin |
| wind gust | not placed | at the switch to the ruin, under the cut of the people |

Clash takes 1 and 4 are 25 dB quieter than 2, 3 and 5 (peaks -28 dBFS) and are not used in the engine.

Spatial settings (runtime `USoundAttenuation`s):
- **Distance:** 1/r beyond a reference distance (a custom curve): crowd 20 m, herald and salute 15 m, shouts 6 m,
  clashes 4 m, city 40 m, birds 6 m, modern city 200 m.
- **Air absorption:** a low-pass from 20 kHz near to 2.5-4 kHz far (crowd 30-600 m, clashes 20-250 m, modern city to 1.5 kHz at 1.5 km).
- **Occlusion:** traces through the building's collision (complex as simple, the visibility channel); an occluded
  source goes through a low-pass (crowd 700 Hz, voices 900, clashes 600, city 500) at 0.25-0.4 of its level, eased over 0.35 s.
- **Panning:** the engine's default panner from the camera's position and heading; stereo loops spread (crowd 25 m, city 40 m).
- **Reverb:** the room by where the camera is (a trace 15 m up: under a vault or arcade is a passage; inside the outer
  ellipse otherwise is the open cavea; else outside): passage 2.6 s, dense; cavea 1.1 s, thin, with a slap 0.25 s late;
  outside almost dry. Each source sends more to it with distance.
- **Main mix:** no limiter (a runtime limiter preset on the main submix did not act on the recording); levels leave headroom, measured peaks -5.3 dBFS (0-40 s) and -6.1 dBFS (128-145 s), mix RMS about -25.5 dBFS.

Film recording: `-DeterministicAudio` renders the audio device offline, one engine tick of audio (1/30 s) per frame, with
no audio thread; the game mode starts recording the main submix on the first saved frame and writes it (32-bit float)
when the film ends. `-ColosseumSoundStems` also writes `stem_crowd/voices/arena/ambience.wav`. `tools/sound_check.py`
measures a render: loudness and balance, the crowd by place, the herald's balance, and sync against `cues.csv`.
