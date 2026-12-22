"""Put the clouds into /Game/Maps/Pantheon in place (no level rebuild), as build_scene.add_clouds does
on a full build: a Volumetric Cloud actor with the engine's own cloud material, and cloud shadows from
the sun. CLOUDS=off removes them.

    UnrealEditor ue/Pantheon/Pantheon.uproject -run=pythonscript -script=ue/scripts/add_clouds.py \\
        -unattended -nosplash -AllowCommandletRendering
"""

import os
import sys

import unreal

# the builder is shared with the Colosseum's Mac sky (shared/ue/scripts/volumetric_clouds.py)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "shared", "ue", "scripts"))
import volumetric_clouds  # noqa: E402

MAP = "/Game/Maps/Pantheon"


def main():
    unreal.EditorLoadingAndSavingUtils.load_map(MAP)
    actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    sun = None
    for a in actors.get_all_level_actors():
        if a.get_actor_label() == "Clouds":
            actors.destroy_actor(a)
        elif a.get_actor_label() == "Sun":
            sun = a
    on = os.environ.get("CLOUDS", "on") != "off"
    if on:
        volumetric_clouds.add(actors, sun, unreal.log_warning)
    else:
        volumetric_clouds.set_sun(sun, False)
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    if not unreal.EditorLoadingAndSavingUtils.save_map(world, MAP):
        raise RuntimeError("could not save " + MAP)
    unreal.log_warning("[clouds] %s, sun %s" % ("on" if on else "off", "found" if sun else "missing"))


main()
