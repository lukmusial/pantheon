import os, math, json, unreal
# The Meta Sudans falls as 3D FLIP for the desktop app's near band: one system per wedge (fountain.py place_live).
# Assets: /Game/Fountain/Live (M_FlipWater, ET_FlipNear, NS_FlipFall). Settings from env FLIP6_* (defaults: the round 8
# look, the sheet widened to a whole 22.5-degree wedge), so a re-tune needs no edit. Log: $FLIP_LOG_DIR/flip_build.txt.
A = unreal.EditorAssetLibrary
MEL = unreal.MaterialEditingLibrary
AT = unreal.AssetToolsHelpers.get_asset_tools()
MP = unreal.MaterialProperty
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
SAM = "/Game/Fountain/Live"
D = os.environ.get("FLIP_LOG_DIR", "/tmp")
LOG = open(D + "/flip_build.txt", "w")
def w(s): LOG.write(str(s) + "\n"); LOG.flush(); unreal.log_warning("[flip6] " + str(s)[:300])
E = os.environ.get
CELLS = int(E("FLIP6_CELLS", "150"))        # Num Cells Max Axis (along the 450 cm height)
PPC = int(E("FLIP6_PPC", "8"))
PITER = int(E("FLIP6_PITER", "30"))
NFALL = int(E("FLIP6_NFALL", "5"))
WIDTH = float(E("FLIP6_WIDTH", "195"))      # domain width along the ring, cm
STEP = float(E("FLIP6_STEP", "18.7"))       # degrees between falls
RATE = float(E("FLIP6_RATE", str(30000.0 * (WIDTH - 10.0) / 120.0)))
SDFMULT = float(E("FLIP6_SDFMULT", "1.8"))
SMOOTH = int(E("FLIP6_SMOOTH", "2"))
RGRID = float(E("FLIP6_RGRID", "2"))
SPRAY = E("FLIP6_SPRAY", "1") == "1"
SWITCH = float(E("FLIP6_SWITCH", "3000"))   # a safety net only: AColosseumDesktopWater starts and stops the falls
THICK = float(E("FLIP6_THICK", "0.045"))     # source sheet thickness (SphereLocation scale, radial)
SCAT = tuple(float(x) for x in E("FLIP6_SCAT", "0.012,0.013,0.013").split(","))
ABSO = tuple(float(x) for x in E("FLIP6_ABSO", "0.006,0.003,0.0025").split(","))
VEL = E("FLIP6_VEL", "float3(38.0 + 12.0 * rand(1.0f), 8.0 * (rand(1.0f) - 0.5), -60.0 - 260.0 * rand(1.0f))")
CX, CY, ZW, ZLIP, R = -12560.0, 5911.0, -18.0, 401.0, 490.0
H = 450.0; Z0 = ZW - 12.0                    # grid floor 12 cm under the pool surface, open: the water leaves there
TR = unreal.ToolsetRegistry; TS = "NiagaraToolsets.NiagaraToolset_System"
EM = "Grid3D_FLIP_FluidControl_Emitter"; SEC = "Grid3D_FLIP_Secondary_Emitter"
HOSE = "/NiagaraFluids/Templates/Liquid/3D/Systems/Grid3D_Flip_Hose"
def call(tool, inp):
    try:
        r = TR.execute_tool(TS, tool, json.dumps(inp))
        if not r.is_complete: return ("INCOMPLETE", None)
        v = r.value() if callable(r.value) else r.value
        e = r.error() if callable(r.error) else r.error
        return (v, e)
    except Exception as ex:
        return ("EXC", str(ex))
T = {"f": "/Script/Niagara.NiagaraFloat", "i": "/Script/Niagara.NiagaraInt32", "b": "/Script/Niagara.NiagaraBool",
     "v": "/Script/CoreUObject.Vector3f", "e": "/Script/NiagaraEditor.NiagaraExt_StackInputData_Enum"}
def sset(sp, script, module, inp, t, value, emitter=EM):
    ref = {"system": {"refPath": sp}, "emitterName": emitter, "scriptName": script, "moduleName": module, "inputNameStack": [inp]}
    v, e = call("SetStackInputData", {"stackInputRef": ref, "inputData": {"struct": {"refPath": T[t]}, "value": value}})
    ok = v not in (None, "", "EXC", "INCOMPLETE") and not e
    w("set %s.%s = %s -> %s" % (module[:28], inp, str(value)[:60], "ok" if ok else "FAIL %s %s" % (str(v)[:120], str(e)[:200])))

# ---- water material. FLIP6_MAT=thin (default): translucent lit, two-sided, Fresnel opacity, slight refraction
# (a thin falling sheet: clear face-on, silvery at grazing angles). FLIP6_MAT=slw: the round 7 Single Layer Water.
MAT = E("FLIP6_MAT", "thin")
TCOL = tuple(float(x) for x in E("FLIP6_TCOL", "0.10,0.13,0.13").split(","))
OPA = tuple(float(x) for x in E("FLIP6_OPA", "0.05,0.40").split(","))
mp = SAM + "/M_FlipWater"
if A.does_asset_exist(mp): A.delete_asset(mp)
m = AT.create_asset("M_FlipWater", SAM, unreal.Material, unreal.MaterialFactoryNew())
for k in ("used_with_niagara_mesh_particles", "used_with_niagara_sprites"):
    m.set_editor_property(k, True)
def k3(rgb, x, y):
    c = MEL.create_material_expression(m, unreal.MaterialExpressionConstant3Vector, x, y)
    c.set_editor_property("constant", unreal.LinearColor(rgb[0], rgb[1], rgb[2], 1)); return c
def k1(v, x, y):
    c = MEL.create_material_expression(m, unreal.MaterialExpressionConstant, x, y); c.set_editor_property("r", v); return c
def prop(k, v):
    try: m.set_editor_property(k, v); w("mat %s = %s" % (k, v))
    except Exception as ex: w("mat %s FAIL %s" % (k, ex))
if MAT == "thin":
    prop("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    prop("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    prop("two_sided", True)
    def en(t, *names):
        for n in names:
            if hasattr(getattr(unreal, t, None), n): return getattr(getattr(unreal, t), n)
        w("enum %s none of %s: %s" % (t, names, [x for x in dir(getattr(unreal, t, object)) if x.isupper()][:12])); return None
    v = en("TranslucencyLightingMode", "TLM_SURFACE_PER_PIXEL_LIGHTING", "TLM_SURFACE_FORWARD_SHADING")
    if v is not None: prop("translucency_lighting_mode", v)
    v = en("RefractionMode", "RM_PIXEL_NORMAL_OFFSET")
    if v is not None: prop("refraction_method", v)
    MEL.connect_material_property(k3(TCOL, -500, 0), "", MP.MP_BASE_COLOR)
    MEL.connect_material_property(k1(0.06, -500, 100), "", MP.MP_ROUGHNESS)
    MEL.connect_material_property(k1(0.5, -500, 200), "", MP.MP_SPECULAR)
    # the near band's fade (cm from the camera): full up to FADE0, gone by FADE1; the baked falls (fountain.py,
    # M_FountainLiquid) fade in over the same span, so walking out the live falls are gone before they stop
    cam = MEL.create_material_expression(m, unreal.MaterialExpressionCameraPositionWS, -1300, 600)
    wp = MEL.create_material_expression(m, unreal.MaterialExpressionWorldPosition, -1300, 700)
    dist = MEL.create_material_expression(m, unreal.MaterialExpressionDistance, -1100, 650)
    MEL.connect_material_expressions(cam, "", dist, "A"); MEL.connect_material_expressions(wp, "", dist, "B")
    F0, F1 = float(E("FLIP_FADE0", "2000")), float(E("FLIP_FADE1", "2350"))
    ramp = MEL.create_material_expression(m, unreal.MaterialExpressionMultiply, -950, 650)
    MEL.connect_material_expressions(dist, "", ramp, "A"); MEL.connect_material_expressions(k1(-1.0 / (F1 - F0), -1100, 750), "", ramp, "B")
    ramp2 = MEL.create_material_expression(m, unreal.MaterialExpressionAdd, -800, 650)
    MEL.connect_material_expressions(ramp, "", ramp2, "A"); MEL.connect_material_expressions(k1(F1 / (F1 - F0), -950, 750), "", ramp2, "B")
    fade = MEL.create_material_expression(m, unreal.MaterialExpressionSaturate, -650, 650)
    MEL.connect_material_expressions(ramp2, "", fade, "")
    ior = MEL.create_material_expression(m, unreal.MaterialExpressionLinearInterpolate, -400, 300)
    MEL.connect_material_expressions(k1(1.0, -650, 250), "", ior, "A")
    MEL.connect_material_expressions(k1(float(E("FLIP6_IOR", "1.25")), -650, 300), "", ior, "B")
    MEL.connect_material_expressions(fade, "", ior, "Alpha")
    MEL.connect_material_property(ior, "", MP.MP_REFRACTION)
    w("fade %.0f-%.0f cm" % (F0, F1))
    fr = MEL.create_material_expression(m, unreal.MaterialExpressionFresnel, -700, 450)
    fr.set_editor_property("exponent", 3.0); fr.set_editor_property("base_reflect_fraction", 0.04)
    lp = MEL.create_material_expression(m, unreal.MaterialExpressionLinearInterpolate, -400, 450)
    ok = [MEL.connect_material_expressions(k1(OPA[0], -700, 350), "", lp, "A"),
          MEL.connect_material_expressions(k1(OPA[1], -700, 400), "", lp, "B"),
          MEL.connect_material_expressions(fr, "", lp, "Alpha")]
    op = MEL.create_material_expression(m, unreal.MaterialExpressionMultiply, -200, 450)
    MEL.connect_material_expressions(lp, "", op, "A"); MEL.connect_material_expressions(fade, "", op, "B")
    MEL.connect_material_property(op, "", MP.MP_OPACITY)
    w("thin opacity lerp %s %s" % (OPA, ok))
else:
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_SINGLE_LAYER_WATER)
    MEL.connect_material_property(k3((0.03, 0.05, 0.05), -500, 0), "", MP.MP_BASE_COLOR)
    MEL.connect_material_property(k1(0.035, -500, 100), "", MP.MP_ROUGHNESS)
    MEL.connect_material_property(k1(0.5, -500, 200), "", MP.MP_SPECULAR)
    MEL.connect_material_property(k1(1.33, -500, 300), "", MP.MP_REFRACTION)
    out = MEL.create_material_expression(m, unreal.MaterialExpressionSingleLayerWaterMaterialOutput, 0, 500)
    for pin, val, y in (("ScatteringCoefficients", SCAT, 450), ("AbsorptionCoefficients", ABSO, 550),
                        ("ColorScaleBehindWater", (0.92, 0.96, 0.96), 650)):
        w("slw pin %s %s" % (pin, MEL.connect_material_expressions(k3(val, -400, y), "", out, pin)))
    MEL.connect_material_expressions(k1(0.3, -400, 750), "", out, "PhaseG")
MEL.recompile_material(m); A.save_asset(mp, only_if_is_dirty=False)
w("material %s" % mp)

# ---- the fall system: template copy, Mesh surface, open sides and floor, a thin sheet source at the drip edge
def make_system(dp, CELLS, PPC, SDFMULT, SMOOTH, RATE):
    if A.does_asset_exist(dp): A.delete_asset(dp)
    unreal.load_asset(HOSE)
    s = A.duplicate_asset(HOSE + ".Grid3D_FLIP_Hose", dp); sp = s.get_path_name()
    ES, EU, PS = "EmitterSpawnScript", "EmitterUpdateScript", "ParticleSpawnScript"
    FC = "Grid3D_FLIP_FLUID_CONTROLS"
    sset(sp, ES, FC, "Rendering Method", "e", {"enum": {"refPath": "/NiagaraFluids/Enums/ENiagaraFLIPRenderingMethod.ENiagaraFLIPRenderingMethod"},
                                               "enumName": "ENiagaraFLIPRenderingMethod::NewEnumerator1"})
    sset(sp, ES, FC, "Num Cells Max Axis", "i", {"value": CELLS})
    sset(sp, ES, FC, "Particles Per Cell", "i", {"value": PPC})
    sset(sp, ES, FC, "Pressure Iterations", "i", {"value": PITER})
    sset(sp, ES, FC, "PIC FLIP Ratio", "f", {"value": 0.9})
    for b in ("Back", "Down", "Front", "Left", "Right", "Up"):
        sset(sp, ES, FC, "Open Boundary " + b, "b", {"value": -1})
    sset(sp, ES, FC, "Use Landscape Collisions", "b", {"value": 0})
    sset(sp, ES, FC, "Render Grid Resolution Mult", "f", {"value": RGRID})
    sset(sp, ES, FC, "SDF Particle Size Mult", "f", {"value": SDFMULT})
    sset(sp, ES, FC, "SDF Smoothing Radius", "i", {"value": SMOOTH})
    sset(sp, EU, "SpawnRate001", "SpawnRate", "f", {"value": RATE})
    # sheet: 6 cm thick (radial x), WIDTH-10 cm wide (y), just under the lip; leaves outward 0.38 m/s, down 1.2 m/s
    sset(sp, PS, "SphereLocation", "Offset", "v", {"x": 0, "y": 0, "z": ZLIP - 3 - Z0})
    sset(sp, PS, "SphereLocation", "Non Uniform Scale", "v", {"x": THICK, "y": (WIDTH - 10) / 100.0, "z": 0.06})
    T["h"] = "/Script/NiagaraEditor.NiagaraExt_StackInputData_HlslExpression"
    sset(sp, PS, "SetVariables_9467D3964304D77DD887728C19B28EE9", "Particles.Velocity", "h", {"hlslExpression": VEL})
    # the water that has passed the pool's surface is killed (fount31, 2026-12-21): it leaves the grid through the open
    # floor, and the template kills nothing outside the grid, so a live fall went on simulating all the water it had
    # ever spilled (1.4 million particles after 50 s, the GPU time growing with it). 10 cm under the grid's floor, which
    # is 12 cm under the pool's surface (Z0), where the opaque pool hides it.
    v, e = call("AddModule", {"moduleLocationRef": {"system": {"refPath": sp}, "emitterName": EM, "scriptName": "ParticleUpdateScript",
                                                   "moduleName": "Grid3D_FLIP_IntegrateParticleVelocity"},
                              "moduleAsset": {"refPath": "/Niagara/Modules/Update/Lifetime/KillParticles.KillParticles"}})
    try:
        kill = json.loads(v)["returnValue"]["moduleName"]
        sset(sp, "ParticleUpdateScript", kill, "Kill Particles", "h", {"hlslExpression": "Particles.Position.z < Engine.Owner.Position.z - 10.0"})
    except Exception as ex:
        w("kill module FAIL %s %s %s" % (ex, str(v)[:200], str(e)[:200]))
    # surface renderer (index 1, the generated mesh) gets the water material
    v, e = call("GetRendererData", {"rendererRef": {"system": {"refPath": sp}, "emitterName": EM, "rendererIndex": 1}})
    try:
        d = json.loads(v)["returnValue"]; pv = d["propertyValues"]; js = isinstance(pv, str); pj = json.loads(pv) if js else pv
        w("renderer 1 mesh binding: %s" % str(pj.get("Meshes"))[:120])
        # only these two keys (sending the whole property set fails on read-only ones and sets nothing);
        # struct members are camelCase, object refs {"refPath": ...} (probe_s.py, round 8)
        # OverrideMaterials is gated by bOverrideMaterials (EditCondition): set the flag in a call of its own first
        d0 = dict(d); f0 = {"bOverrideMaterials": True}; d0["propertyValues"] = json.dumps(f0) if js else f0
        v1, e1 = call("SetRendererData", {"rendererRef": {"system": {"refPath": sp}, "emitterName": EM, "rendererIndex": 1}, "rendererData": d0})
        w("renderer 1 flag: %s %s" % (str(v1)[:80], str(e1)[:120]))
        pj = {"OverrideMaterials": [{"explicitMat": {"refPath": mp + ".M_FlipWater"}}]}
        d["propertyValues"] = json.dumps(pj) if js else pj
        v2, e2 = call("SetRendererData", {"rendererRef": {"system": {"refPath": sp}, "emitterName": EM, "rendererIndex": 1}, "rendererData": d})
        w("renderer 1 override: %s %s" % (str(v2)[:300], str(e2)[:200]))
        v3, e3 = call("GetRendererData", {"rendererRef": {"system": {"refPath": sp}, "emitterName": EM, "rendererIndex": 1}})
        p3 = json.loads(v3)["returnValue"]["propertyValues"]; p3 = json.loads(p3) if isinstance(p3, str) else p3
        w("renderer 1 now: %s" % str(p3.get("OverrideMaterials"))[:160])
    except Exception as ex:
        w("renderer 1 FAIL %s %s %s" % (ex, str(v)[:200], str(e)[:200]))
    if not SPRAY:
        v, e = call("SetEmitterEnabled", {"emitterRef": {"system": {"refPath": sp}, "emitterName": SEC}, "bEnabled": False})
        w("spray off: %s %s" % (str(v)[:80], str(e)[:200]))
    # near-band cull on the Niagara side: beyond SWITCH from the fall, kill the instance (sim and all) and restart it
    # when the camera comes back; checked every frame. Independent of AColosseumDesktopWater's soft Deactivate.
    if ET is not None:
        try: s.set_editor_property("effect_type", ET); w("effect type set on %s" % dp)
        except Exception as ex: w("effect type FAIL %s" % ex)
    v, e = call("GetSystemCompileState", {"system": {"refPath": sp}}); w("compile %s %s" % (str(v)[:300], str(e)[:100]))
    A.save_asset(dp, only_if_is_dirty=False)


    w('system %s cells %d ppc %d sdfmult %.2f smooth %d rate %.0f' % (dp, CELLS, PPC, SDFMULT, SMOOTH, RATE))
    return s
def make_effect_type():
    ep = SAM + "/ET_FlipNear"
    try:
        if A.does_asset_exist(ep): A.delete_asset(ep)
        et = AT.create_asset("ET_FlipNear", SAM, unreal.NiagaraEffectType, unreal.NiagaraEffectTypeFactoryNew())
        et.set_editor_property("update_frequency", unreal.NiagaraScalabilityUpdateFrequency.CONTINUOUS)
        et.set_editor_property("cull_reaction", unreal.NiagaraCullReaction.DEACTIVATE_IMMEDIATE_RESUME)
        ssa = et.get_editor_property("system_scalability_settings"); arr = list(ssa.get_editor_property("settings"))
        if not arr: arr = [unreal.NiagaraSystemScalabilitySettings()]
        for st in arr:
            st.set_editor_property("cull_by_distance", True); st.set_editor_property("max_distance", SWITCH)
            try: w("et platforms mask %s" % st.get_editor_property("platforms").get_editor_property("quality_level_mask"))
            except Exception as ex: w("et platforms ? %s" % ex)
        ssa.set_editor_property("settings", arr); et.set_editor_property("system_scalability_settings", ssa)
        A.save_asset(ep, only_if_is_dirty=False); w("effect type %s: %d settings, cull %.0f, immediate resume, continuous" % (ep, len(arr), SWITCH))
        return et
    except Exception as ex:
        w("effect type create FAIL %s" % ex); return None
ET = make_effect_type() if E("FLIP6_CULL", "1") == "1" else None
SYS = {"A": make_system(SAM + "/NS_FlipFall", CELLS, PPC, SDFMULT, SMOOTH, RATE)}
# variants to compare (FLIP6_VARIANTS="NAME:key=value,...;..."; keys width, rgrid, sdfmult, ratemul): built as
# NS_FlipFall_<NAME> next to the main system, e.g. a narrower sheet, a lower spawn rate, a coarser surface grid
for _spec in [v for v in E("FLIP6_VARIANTS", "").split(";") if v]:
    _name, _, _kv = _spec.partition(":")
    _o = dict(x.split("=") for x in _kv.split(",") if x)
    _keep = (WIDTH, RGRID)
    WIDTH = float(_o.get("width", WIDTH)); RGRID = float(_o.get("rgrid", RGRID))
    _rate = RATE * (WIDTH - 10.0) / (_keep[0] - 10.0) * float(_o.get("ratemul", "1"))
    SYS[_name] = make_system(SAM + "/NS_FlipFall_" + _name, CELLS, PPC, float(_o.get("sdfmult", SDFMULT)), SMOOTH, _rate)
    w("variant %s width %.0f rgrid %.2f rate %.0f" % (_name, WIDTH, RGRID, _rate))
    WIDTH, RGRID = _keep


# ---- what the built assets need (the falls must not pull in the Water plugins)
reg = unreal.AssetRegistryHelpers.get_asset_registry()
opt = unreal.AssetRegistryDependencyOptions(include_soft_package_references=True, include_hard_package_references=True)
seen, todo = set(), [SAM + "/NS_FlipFall", mp]
while todo:
    pk = todo.pop()
    if pk in seen: continue
    seen.add(pk)
    for dep in (reg.get_dependencies(pk, opt) or []):
        dep = str(dep)
        if dep.startswith("/Script/"): continue
        todo.append(dep)
w("deps %d: %s" % (len(seen), " ".join(sorted(x for x in seen if not x.startswith("/Game/Fountain/Live")))))
w("water plugin deps: %s" % [x for x in seen if x.startswith(("/Water/", "/WaterAdvanced/", "/Buoyancy/"))])
w("thick %.3f mat %s cells %d ppc %d piter %d width %.0f rate %.0f sdfmult %.2f smooth %d rgrid %.1f spray %s" % (THICK, MAT, CELLS, PPC, PITER, WIDTH, RATE, SDFMULT, SMOOTH, RGRID, SPRAY))
LOG.write("done\n"); LOG.close()
