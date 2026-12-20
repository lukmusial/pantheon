"""Give the oculus spot light already in the level the ray-traced shadow build_scene.py now gives it, in place
(no level rebuild), and leave the fire lights on virtual shadow maps. Run once on a level built before
2026-12-20 (see the OculusShaft comment in build_scene.py).

    UnrealEditor-Cmd ue/Pantheon/Pantheon.uproject -run=pythonscript -script=ue/scripts/oculus_shadow.py \\
        -unattended -nosplash
"""

import unreal

MAP = "/Game/Maps/Pantheon"


def main():
    unreal.EditorLoadingAndSavingUtils.load_map(MAP)
    shaft, fires = None, 0
    for a in unreal.get_editor_subsystem(unreal.EditorActorSubsystem).get_all_level_actors():
        label = a.get_actor_label()
        if label == "OculusShaft":
            shaft = a.get_component_by_class(unreal.SpotLightComponent)
            shaft.modify()
            shaft.set_editor_property("cast_raytraced_shadow", unreal.CastRayTracedShadow.ENABLED)
        elif label.startswith("Fire_"):
            c = a.get_component_by_class(unreal.PointLightComponent)
            if c is not None:
                c.modify()
                c.set_editor_property("cast_raytraced_shadow", unreal.CastRayTracedShadow.USE_PROJECT_SETTING)
                fires += 1
    if shaft is None:
        raise RuntimeError("no OculusShaft spot light in " + MAP)
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    if not unreal.EditorLoadingAndSavingUtils.save_map(world, MAP):
        raise RuntimeError("could not save " + MAP)
    unreal.log_warning("[oculus_shadow] OculusShaft ray traced; %d fire lights on virtual shadow maps; saved" % fires)


main()
