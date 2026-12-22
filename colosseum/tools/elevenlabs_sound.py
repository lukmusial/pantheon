"""The film's voices and sound effects from ElevenLabs (text to speech and sound generation), into assets/sound.

Reads the API key from the environment variable ELEVEN_LABS (kept in .env.local, which git ignores):
    set -a; . ./.env.local; set +a; python3 tools/elevenlabs_sound.py [slot ...]

Every request is listed below with its prompt, so the sound track can be made again. A file that already exists is
skipped, so a run never pays twice for the same take; delete a file to make it again. The raw downloads go to
assets/sound/raw/; the slots tools/film_mix.py reads (reference/sound.md) are made from them with ffmpeg: voices
are layered for the unison salute and the crowd's shouts.

The Latin is given twice for the herald: as written, and respelled for restored classical pronunciation (c as k,
v as w, ae as in "eye"), since the voices read Latin as English otherwise.
"""
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "sound"
RAW = OUT / "raw"
API = "https://api.elevenlabs.io"
TTS_MODEL = "eleven_v3"
SFX_MODEL = "eleven_text_to_sound_v2"

# premade voices (GET /v2/voices)
GEORGE = "JBFqnCBsd6RMkjVDRZzb"    # warm, captivating storyteller, British: the herald
DANIEL = "onwK4e9ZLuTAKqWW03F9"    # steady broadcaster, British: the herald, second reading
HARRY = "SOYHLrjzK2X1ezoPC6cr"     # fierce warrior: the gladiators, the crowd
ADAM = "pNInz6obpgDQGcFmaJgB"      # dominant, firm
CHARLIE = "IKne3meq5aSn9XLyUdCD"   # deep, energetic
CALLUM = "N2lVS1w4EtoT3dr4eOWO"    # husky
BILL = "pqHfZKP75CvOlQylNhV4"      # old, mature

HERALD_LATIN = ("[declaiming, loud and slow, to a vast crowd] Audite, Quirites! Imperator Caesar Traianus Hadrianus "
                "Augustus munus vobis edit! [pause] Gladiatorum paria quattuor! Pugnabunt usque ad victoriam! [pause] "
                "Favete, cives, et spectate!")
HERALD_PHONETIC = ("[declaiming, loud and slow, to a vast crowd] Ow-DEE-teh, Kwee-REE-tays! Im-peh-RAH-tor KAI-sar "
                   "Trai-YAH-noos Hah-dree-AH-noos Ow-GOOS-toos MOO-noos WOH-bees EH-dit! [pause] Glah-dee-ah-TOH-room "
                   "PAH-ree-ah KWAHT-twor! Poog-NAH-boont OOS-kweh ahd wik-TOH-ree-ahm! [pause] Fah-WEH-teh, KEE-wehs, "
                   "et speck-TAH-teh!")
SALUTE = "[shouting in unison, fierce] Ah-weh, Im-peh-RAH-tor! Mo-ri-TOO-ree tay sah-LOO-tahnt!"
# the second recording (2026-12-22: the first sounded meek): the same words, barked as a battle shout, the expressive
# setting; tools/salute_shout.py makes eight men of them
SALUTE_HARD = ("[aggressive battle shout, barked, full-chested and raw, a grown soldier roaring at full voice, not theatrical] "
               "AH-weh! Im-peh-RAH-tor! Mo-ri-TOO-ree tay sah-LOO-tahnt!")
# (with that long direction and the expressive setting Harry, Adam and Callum said about twice as much as the words,
# 11 to 14 s; Charlie's take, 8.4 s, is kept. Again for those three: a short direction, the natural setting)
SALUTE_HARD2 = "[shouting] [angry] AH-weh! Im-peh-RAH-tor! Mo-ri-TOO-ree tay sah-LOO-tahnt!"
# the third (2026-12-22: the user found it theatrical): the same words as fast, hard, clipped barks, soldiers' chest
# voices with conviction, nothing drawn out, the natural setting
SALUTE_BARK = "[shouting] [curt] [fast] AH-weh! Im-peh-RAH-tor! Mo-ri-TOO-ree tay sah-LOO-tahnt!"
CALLS = {
    "call_habet": "[shouting from a crowd] HAH-bet! Hock HAH-bet!",
    "call_verbera": "[shouting angrily from a crowd] WEHR-beh-rah! WEHR-beh-rah!",
    "call_iugula": "[shouting from a crowd, bloodthirsty] YOO-goo-lah! YOO-goo-lah!",
    "call_mitte": "[shouting from a crowd, pleading] MIT-teh! MIT-teh!",
}

# raw takes: name -> (kind, request)
TAKES = {
    "herald_george_latin": ("tts", dict(voice=GEORGE, text=HERALD_LATIN)),
    "herald_george_phonetic": ("tts", dict(voice=GEORGE, text=HERALD_PHONETIC)),
    "herald_daniel_phonetic": ("tts", dict(voice=DANIEL, text=HERALD_PHONETIC)),
    **{"salute_" + n: ("tts", dict(voice=v, text=SALUTE)) for n, v in
       (("harry", HARRY), ("adam", ADAM), ("charlie", CHARLIE), ("callum", CALLUM))},
    **{"salutehard_" + n: ("tts", dict(voice=v, text=SALUTE_HARD, stability=0.0)) for n, v in
       (("harry", HARRY), ("adam", ADAM), ("charlie", CHARLIE), ("callum", CALLUM))},
    **{"salutehard2_" + n: ("tts", dict(voice=v, text=SALUTE_HARD2)) for n, v in
       (("harry", HARRY), ("adam", ADAM), ("callum", CALLUM))},
    **{"salutebark_" + n: ("tts", dict(voice=v, text=SALUTE_BARK)) for n, v in
       (("harry", HARRY), ("adam", ADAM), ("charlie", CHARLIE), ("callum", CALLUM))},
    **{f"{c}_{n}": ("tts", dict(voice=v, text=t)) for c, t in CALLS.items() for n, v in
       (("harry", HARRY), ("bill", BILL), ("callum", CALLUM))},
    # sound effects: (prompt, seconds, loop)
    "crowd_murmur": ("sfx", dict(text="Huge outdoor stadium crowd of fifty thousand people waiting, steady murmur of "
                                      "talking voices, no music, no announcer, no whistles, no modern chants",
                                 seconds=30, loop=True)),
    "crowd_cheer": ("sfx", dict(text="Huge ancient arena crowd cheering steadily and loudly, many voices shouting "
                                     "and applauding, no music, no horns, no modern chants", seconds=30, loop=True)),
    **{f"crowd_roar_{i}": ("sfx", dict(text="Enormous stadium crowd erupts in a sudden roar of excitement, then "
                                            "settles, no music", seconds=5)) for i in (1, 2, 3)},
    **{f"clash_{i}": ("sfx", dict(text=t, seconds=1.5)) for i, t in enumerate((
        "Iron sword strikes a wooden shield with bronze rim, heavy thud and metallic ring",
        "Two iron swords clash, sharp metallic clang, close",
        "Sword blow blocked on a large wooden shield, heavy impact",
        "Iron blade glances off a bronze helmet, ringing clang",
        "Short sword hits shield boss, metallic knock and scrape"), start=1)},
    "city_ancient": ("sfx", dict(text="Ancient Roman city ambience without engines: distant voices, a market, "
                                      "cart wheels on stone, a donkey, footsteps, no cars, no music",
                                 seconds=30, loop=True)),
    "wind": ("sfx", dict(text="Steady light wind outdoors in an open stone ruin, soft and even", seconds=30,
                         loop=True)),
    "wind_gust": ("sfx", dict(text="A single strong gust of wind sweeping past, rising and falling", seconds=3)),
    "birds": ("sfx", dict(text="City birds: sparrows chirping, swifts screaming overhead, a distant gull, "
                               "Mediterranean morning", seconds=30, loop=True)),
    "city_modern": ("sfx", dict(text="Distant modern city traffic hum, far away cars and a scooter, Rome",
                                seconds=30, loop=True)),
    # the Meta Sudans (blender/meta_sudans.py): many small falls from its cornice into the pool
    "fountain": ("sfx", dict(text="Stone fountain outdoors: water falling continuously from many small spouts and "
                                  "splashing into a wide shallow stone basin, steady and even, close, no birds, "
                                  "no people, no wind, no music", seconds=30, loop=True)),
}


def post(path, body, key):
    req = urllib.request.Request(API + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"xi-api-key": key, "Content-Type": "application/json",
                                          "User-Agent": "reference-search/1.0"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return r.read()


def make(name, kind, q, key):
    dest = RAW / (name + ".mp3")
    if dest.exists():
        return dest
    try:
        if kind == "tts":
            audio = post(f"/v1/text-to-speech/{q['voice']}?output_format=mp3_44100_128",
                         dict(text=q["text"], model_id=TTS_MODEL, voice_settings=dict(stability=q.get("stability", 0.5))), key)
        else:
            audio = post("/v1/sound-generation?output_format=mp3_44100_128",
                         dict(text=q["text"], duration_seconds=q["seconds"], prompt_influence=0.6,
                              loop=q.get("loop", False), model_id=SFX_MODEL), key)
    except urllib.error.HTTPError as e:
        # out of credits, or a plan limit: report it and go on with the takes already made
        print("failed", name, e.code, e.read()[:300].decode(errors="replace"))
        return None
    dest.write_bytes(audio)
    print("made", dest.relative_to(ROOT), len(audio) // 1024, "KB")
    return dest


def layer(sources, dest, delays_ms=(0, 35, 70, 105)):
    """Several voices as one: slightly offset, mixed and normalised."""
    args = ["ffmpeg", "-y", "-loglevel", "error"]
    for s in sources:
        args += ["-i", str(s)]
    chains = [f"[{i}]adelay={delays_ms[i % len(delays_ms)]}|{delays_ms[i % len(delays_ms)]}[a{i}]"
              for i in range(len(sources))]
    mix = "".join(f"[a{i}]" for i in range(len(sources)))
    args += ["-filter_complex", ";".join(chains) + f";{mix}amix=inputs={len(sources)}:normalize=0,loudnorm[o]",
             "-map", "[o]", "-ar", "48000", str(dest)]
    subprocess.run(args, check=True)


def convert(src, dest):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-ar", "48000", str(dest)], check=True)


def solo(src, dest):
    """One voice alone, at the loudness layer() gives a mix."""
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-af", "loudnorm", "-ac", "1", "-ar", "48000", str(dest)], check=True)


def main():
    key = os.environ.get("ELEVEN_LABS")
    if not key:
        sys.exit("ELEVEN_LABS is not set (set -a; . ./.env.local; set +a)")
    want = set(sys.argv[1:])
    RAW.mkdir(parents=True, exist_ok=True)
    made = {n: make(n, k, q, key) for n, (k, q) in TAKES.items() if not want or any(n.startswith(w) for w in want)}
    made = {n: p for n, p in made.items() if p}
    # the slots
    # the herald: the Latin as written (17 s) is the one used, since it ends before the salute; the respelled
    # readings (25 and 30 s) are kept as takes 1 and 2 to listen to
    for take, name in (("", "herald_george_latin"), ("_1", "herald_george_phonetic"), ("_2", "herald_daniel_phonetic")):
        if name in made:
            convert(made[name], OUT / ("announcer%s.wav" % take))
    salutes = [made[n] for n in made if n.startswith("salute_")]
    if salutes:
        layer(salutes, OUT / "salute.wav")                  # one track of all four: tools/film_mix.py
        # the engine plays the salute from four places a few hundredths of a second apart: the same track from
        # each made a comb echo (a buzz), so each place gets a voice of its own
        for i, s in enumerate(sorted(salutes)):
            solo(s, OUT / ("salute_%d.wav" % (i + 1)))
    for c in CALLS:
        voices = [made[n] for n in made if n.startswith(c + "_")]
        if voices:
            layer(voices, OUT / (c + ".wav"), (0, 60, 130))
    for n, p in made.items():
        if TAKES[n][0] == "sfx":
            convert(p, OUT / (n + ".wav"))


if __name__ == "__main__":
    main()
