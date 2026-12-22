"""The volumetric clouds of both Mac apps: a Volumetric Cloud actor with the engine's own cloud material, lit by the
sun and the sky atmosphere, and soft moving patches of cloud shadow from the sun.

The Pantheon's sky since 2026-11-25 (user: "sky needs clouds - don't generate them, use assets"), seen through the
oculus too. The Colosseum's Mac sky since 2026-12-22 (user: "the clouds in the pantheon are perfect - you should use
exactly the same ones for colosseum"); its browser version keeps its procedural sky (colosseum/ue/scripts/clouds_options.py).

Callers: pantheon/ue/scripts/build_scene.add_clouds (a full build), pantheon/ue/scripts/add_clouds.py (in place),
colosseum/ue/scripts/clouds.add (build_scene.shared_map). The sky light's real-time capture sees the clouds (the
component's default), as in the Pantheon.
"""

import unreal

MATERIAL = "/Engine/EngineSky/VolumetricClouds/m_SimpleVolumetricCloud_Inst"
# the layer, km above the ground
LAYER = (("layer_bottom_altitude", 2.0), ("layer_height", 8.0))
# the sun's part: cloud shadows on the ground at 0.6, and the sun's shadows inside the clouds
SUN = (("cast_cloud_shadows", True), ("cloud_shadow_strength", 0.6), ("cast_shadows_on_clouds", True))


def _light(sun):
    """The DirectionalLightComponent of a sun given as an actor or as the component itself."""
    if sun is None or isinstance(sun, unreal.DirectionalLightComponent):
        return sun
    return sun.get_component_by_class(unreal.DirectionalLightComponent)


def set_sun(sun, on=True, cloud_shadows=True, log=None):
    """The sun's cloud settings; on=False turns them off (no clouds). cloud_shadows=False only drops the shade on the
    ground (a comparison sample), everything else as with the clouds on."""
    lc = _light(sun)
    if lc is None:
        return
    for prop, value in SUN:
        if prop == "cast_cloud_shadows":
            value = on and cloud_shadows
        elif prop == "cast_shadows_on_clouds":
            value = on
        try:
            lc.set_editor_property(prop, value)
        except Exception as exc:  # noqa: BLE001
            if log:
                log("sun property %s skipped: %s" % (prop, exc))


def add(actors, sun=None, log=None, label="Clouds", cloud_shadows=True):
    """Spawn the clouds (actors: the EditorActorSubsystem) and set the sun's part; returns the actor."""
    cloud = actors.spawn_actor_from_class(unreal.VolumetricCloud, unreal.Vector(0, 0, 0))
    cloud.set_actor_label(label)
    comp = cloud.get_component_by_class(unreal.VolumetricCloudComponent)
    mat = unreal.load_asset(MATERIAL)
    if mat is not None:
        comp.set_editor_property("material", mat)
    elif log:
        log("cloud material %s not found" % MATERIAL)
    for prop, value in LAYER:
        try:
            comp.set_editor_property(prop, value)
        except Exception as exc:  # noqa: BLE001
            if log:
                log("cloud property %s skipped: %s" % (prop, exc))
    set_sun(sun, True, cloud_shadows, log)
    return cloud
