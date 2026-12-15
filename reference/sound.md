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
| `announcer` | voice | the herald's call (script below), about 12 s | paid AI voice, approved per use |
| `salute` | voice | the gladiators' salute, two voices together, about 3 s | paid AI voice, approved per use |
| `call_habet`, `call_verbera`, `call_iugula`, `call_mitte` | voice | single shouts from the crowd, several voices | paid AI voice, approved per use |

Timing: the announcer starts at 62 s, as the camera comes out onto the sand; the salute at 86 s, half a second after
the swords go up. Both get an arena echo in the mix.

## Script (Latin)

Announcer (praeco), declaiming, unhurried, a strong male voice:

> Audite, Quirites! Imperator Caesar Traianus Hadrianus Augustus munus vobis edit!
> Hic murmillo, illic thraex. Pugnabunt usque ad victoriam!
> Favete, cives, et spectate!

Gladiators, two male voices in unison, shouted towards the box:

> Ave, Imperator, morituri te salutant!

Crowd shouts: "Habet, hoc habet!", "Verbera!", "Iugula!", "Mitte!"

Pronunciation: restored classical Latin (c always as k, v as w, ae as in "eye"): *kwee-REE-tays*, *KAI-sar
trai-YAH-noos hah-dree-AH-noos ow-GOOS-toos*, *MOO-noos WOH-bees EH-dit*, *mo-ri-TOO-ree tay sa-LOO-tant*.

## Recordings used

(none yet)
