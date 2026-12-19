"""The sound in the engine: assets/sound/*.wav as Sound Waves in /Game/Runtime/Sound ("sound" in ue/build.sh).

AColosseumSound (ue/Colosseum/Source/Colosseum/ColosseumSound.cpp) plays them as sources placed in the world, with
attenuation, air absorption, occlusion, panning and reverb; the film records the mix (ue/film.sh, mix_ue.wav).
Slots and sources: reference/sound.md. /Game/Runtime is always cooked, so the app gets them too.

Each wave goes to one of four submixes, all children of the main one, so the film can also record them apart
(-ColosseumSoundStems): SM_Crowd (bed, roars, shouts), SM_Voices (announcer, salute), SM_Arena (clashes),
SM_Ambience (city, wind, birds). Loops loop and keep playing while silent (they are started at different places in
the file per emitter; a virtualised loop would restart at 0 and bring the emitters back in step).
"""
import glob
import os

import unreal

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
SRC = os.path.join(ROOT, "assets", "sound")
DEST = "/Game/Runtime/Sound"
AT = unreal.AssetToolsHelpers.get_asset_tools()
EAL = unreal.EditorAssetLibrary

LOOPS = ("crowd_murmur", "crowd_cheer", "city_ancient", "wind", "birds", "city_modern", "fountain")
SUBMIX = {"crowd": "SM_Crowd", "call": "SM_Crowd", "announcer": "SM_Voices", "salute": "SM_Voices", "clash": "SM_Arena"}


def log(m):
    unreal.log_warning("[colosseum] sound: " + m)


def set_prop(obj, name, value):
    try:
        obj.set_editor_property(name, value)
        return True
    except Exception as e:   # a property renamed in this engine version: say so, go on
        log("%s: cannot set %s (%s)" % (obj.get_name(), name, e))
        return False


def submix(name):
    path = DEST + "/" + name
    sm = unreal.load_asset(path) if EAL.does_asset_exist(path) else AT.create_asset(name, DEST, unreal.SoundSubmix, unreal.SoundSubmixFactory())
    if not sm:
        raise RuntimeError("submix not made: " + path)
    set_prop(sm, "auto_disable", False)    # a silent stem must still record, sample for sample with the main mix
    EAL.save_loaded_asset(sm)
    return sm


def sound_assets():
    mixes = {n: submix(n) for n in ("SM_Crowd", "SM_Voices", "SM_Arena", "SM_Ambience")}
    files = sorted(glob.glob(os.path.join(SRC, "*.wav")))
    for f in files:
        stem = os.path.splitext(os.path.basename(f))[0]
        t = unreal.AssetImportTask()
        for k, v in (("filename", f), ("destination_path", DEST), ("destination_name", stem), ("automated", True),
                     ("replace_existing", True), ("save", True)):
            t.set_editor_property(k, v)
        AT.import_asset_tasks([t])
        wave = unreal.load_asset(DEST + "/" + stem)
        if not wave:
            raise RuntimeError("not imported: " + f)
        loop = stem in LOOPS
        set_prop(wave, "looping", loop)
        if loop:
            set_prop(wave, "virtualization_mode", unreal.VirtualizationMode.PLAY_WHEN_SILENT)
        set_prop(wave, "sound_submix_object", mixes[next((v for k, v in SUBMIX.items() if stem.startswith(k)), "SM_Ambience")])
        # plain PCM, loaded with the level: no decoder latency or stream-cache wait to put a sound late
        set_prop(wave, "sound_asset_compression_type", unreal.SoundAssetCompressionType.PCM)
        set_prop(wave, "loading_behavior", unreal.SoundWaveLoadingBehavior.FORCE_INLINE)
        EAL.save_loaded_asset(wave)
    log("%d waves into %s" % (len(files), DEST))
