import os, math, json, unreal
# The Meta Sudans falls as 3D FLIP for the desktop app's near band: one system per wedge (fountain.py place_baked).
# Run by tools/fountain_near.sh, which holds the settings the shipped assets were made with.
# Assets: /Game/Fountain/Live (FLIP6_DIR: M_FlipWater, ET_FlipNear, NS_FlipFall). Settings from env FLIP6_* (defaults: the round 8
# look, the sheet widened to a whole 22.5-degree wedge), so a re-tune needs no edit. Log: $FLIP_LOG_DIR/flip_build.txt.
A = unreal.EditorAssetLibrary
MEL = unreal.MaterialEditingLibrary
AT = unreal.AssetToolsHelpers.get_asset_tools()
MP = unreal.MaterialProperty
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
SAM = os.environ.get("FLIP6_DIR", "/Game/Fountain/Live")
D = os.environ.get("FLIP_LOG_DIR", "/tmp")
LOG = open(D + "/flip_build.txt", "w")
def w(s): LOG.write(str(s) + "\n"); LOG.flush(); unreal.log_warning("[flip6] " + str(s)[:300])
FAILS = []      # every call that failed: the run then ends with an error and without "done"
def bad(s): FAILS.append(str(s)[:300]); w("FAIL " + str(s))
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
    (w if ok else bad)("set %s.%s = %s -> %s" % (module[:28], inp, str(value)[:60], "ok" if ok else "%s %s" % (str(v)[:120], str(e)[:200])))

# ---- water material. FLIP6_MAT=thin (default): translucent lit, two-sided, Fresnel opacity, slight refraction
# (a thin falling sheet: clear face-on, silvery at grazing angles). FLIP6_MAT=slw: the round 7 Single Layer Water.
MAT = E("FLIP6_MAT", "thin")
TCOL = tuple(float(x) for x in E("FLIP6_TCOL", "0.10,0.13,0.13").split(","))
OPA = tuple(float(x) for x in E("FLIP6_OPA", "0.05,0.40").split(","))

# ---- fount37: the recorded fall as a vertex-animation texture (AColosseumDesktopWater -FountainRecord): one
# static mesh of unconnected triangle slots, UV0 = the corner's texel (column, row within a frame); the texture holds
# each corner's local position (RGB, half float) and its octahedral normal (7+7 bits coded in the half float's bit
# pattern, A) for every frame; custom primitive data 1 = the first texture row of the frame shown, 0 = LiveHide
VAT_DELTA = """
int x = (int)UV.x; int y = (int)(Row + UV.y);
float4 t = Tex.Load(int3(x, y, 0));
float3 rest = float3(UV.x * 0.01, UV.y * 0.01, (fmod(UV.x, 3.0) == 1.0) ? 0.01 : 0.0);
return t.xyz - rest;
"""
VAT_NORMAL = """
int x = (int)UV.x; int y = (int)(Row + UV.y);
float a = Tex.Load(int3(x, y, 0)).w;
uint bits = f32tof16(a);
uint code = ((bits >> 10) - 1u) * 1024u + (bits & 1023u);
float2 o = float2((float)(code >> 7), (float)(code & 127u)) / 127.0 * 2.0 - 1.0;
float3 n = float3(o.x, o.y, 1.0 - abs(o.x) - abs(o.y));
if (n.z < 0.0)
{
    float nx = (1.0 - abs(n.y)) * (n.x >= 0.0 ? 1.0 : -1.0);
    float ny = (1.0 - abs(n.x)) * (n.y >= 0.0 ? 1.0 : -1.0);
    n.x = nx; n.y = ny;
}
return normalize(n);
"""
def add_vat(m):
    for k, v in (("tangent_space_normal", False), ("used_with_niagara_mesh_particles", False), ("used_with_niagara_sprites", False)):
        try: m.set_editor_property(k, v)
        except Exception as ex: bad("vat %s %s" % (k, ex))
    tex = MEL.create_material_expression(m, unreal.MaterialExpressionTextureObjectParameter, -1500, 1000)
    tex.set_editor_property("parameter_name", "VAT")
    try: tex.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
    except Exception as ex: bad("vat sampler %s" % ex)
    # the recorded texture as the default once it exists (the engine's default texture is sRGB: the linear sampler
    # would not compile with it until then)
    vt = E("FLIP6_VAT_TEX", SAM + "/T_FlipFallHQ")
    if A.does_asset_exist(vt):
        tex.set_editor_property("texture", unreal.load_asset(vt)); w("vat default texture %s" % vt)
    uv = MEL.create_material_expression(m, unreal.MaterialExpressionTextureCoordinate, -1500, 1100)
    row = MEL.create_material_expression(m, unreal.MaterialExpressionScalarParameter, -1500, 1200)
    for k, v in (("parameter_name", "VatRow"), ("default_value", 0.0), ("use_custom_primitive_data", True), ("primitive_data_index", 1)):
        row.set_editor_property(k, v)
    def custom(code, y):
        c = MEL.create_material_expression(m, unreal.MaterialExpressionCustom, -1200, y)
        c.set_editor_property("code", code)
        c.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3)
        ins = []
        for n in ("Tex", "UV", "Row"):
            ci = unreal.CustomInput(); ci.set_editor_property("input_name", n); ins.append(ci)
        c.set_editor_property("inputs", ins)
        for n, src in (("Tex", tex), ("UV", uv), ("Row", row)):
            MEL.connect_material_expressions(src, "", c, n)
        return c
    def to_world(src, y):
        t = MEL.create_material_expression(m, unreal.MaterialExpressionTransform, -950, y)
        t.set_editor_property("transform_source_type", unreal.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_LOCAL)
        t.set_editor_property("transform_type", unreal.MaterialVectorCoordTransform.TRANSFORM_WORLD)
        MEL.connect_material_expressions(src, "", t, "")
        return t
    MEL.connect_material_property(to_world(custom(VAT_DELTA, 1000), 1000), "", MP.MP_WORLD_POSITION_OFFSET)
    vi = MEL.create_material_expression(m, unreal.MaterialExpressionVertexInterpolator, -750, 1150)
    MEL.connect_material_expressions(to_world(custom(VAT_NORMAL, 1150), 1150), "", vi, "")
    side = MEL.create_material_expression(m, unreal.MaterialExpressionTwoSidedSign, -750, 1250)
    nm = MEL.create_material_expression(m, unreal.MaterialExpressionMultiply, -550, 1200)
    MEL.connect_material_expressions(vi, "", nm, "A"); MEL.connect_material_expressions(side, "", nm, "B")
    MEL.connect_material_property(nm, "", MP.MP_NORMAL)
    w("vat nodes added to %s" % m.get_path_name())

def build_material(mp, vat=False):
    # rebuilt in place (fount37): deleting it would leave NS_FlipFall's renderer pointing at nothing when only the material
    # is rebuilt (FLIP6_ONLY=material)
    if A.does_asset_exist(mp):
        m = unreal.load_asset(mp); MEL.delete_all_material_expressions(m)
    else:
        m = AT.create_asset(mp.rsplit("/", 1)[1], SAM, unreal.Material, unreal.MaterialFactoryNew())
    for k in ("used_with_niagara_mesh_particles", "used_with_niagara_sprites"):
        m.set_editor_property(k, not vat)
    def k3(rgb, x, y):
        c = MEL.create_material_expression(m, unreal.MaterialExpressionConstant3Vector, x, y)
        c.set_editor_property("constant", unreal.LinearColor(rgb[0], rgb[1], rgb[2], 1)); return c
    def k1(v, x, y):
        c = MEL.create_material_expression(m, unreal.MaterialExpressionConstant, x, y); c.set_editor_property("r", v); return c
    def prop(k, v):
        try: m.set_editor_property(k, v); w("mat %s = %s" % (k, v))
        except Exception as ex: bad("mat %s %s" % (k, ex))
    if MAT == "thin":
        prop("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
        prop("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
        prop("two_sided", True)
        def en(t, *names):
            for n in names:
                if hasattr(getattr(unreal, t, None), n): return getattr(getattr(unreal, t), n)
            bad("enum %s none of %s: %s" % (t, names, [x for x in dir(getattr(unreal, t, object)) if x.isupper()][:12])); return None
        v = en("TranslucencyLightingMode", *E("FLIP6_TLM", "TLM_SURFACE_PER_PIXEL_LIGHTING,TLM_SURFACE_FORWARD_SHADING").split(","))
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
        # fount37: the wedge's own fade as it hands over to its cache (AColosseumDesktopWater LiveHideIndex: custom
        # primitive data 0 of the Niagara component, 0 shown, 1 gone)
        hide = MEL.create_material_expression(m, unreal.MaterialExpressionScalarParameter, -650, 850)
        for k, v in (("parameter_name", "LiveHide"), ("default_value", 0.0), ("use_custom_primitive_data", True), ("primitive_data_index", 0)):
            hide.set_editor_property(k, v)
        keep = MEL.create_material_expression(m, unreal.MaterialExpressionOneMinus, -450, 850)
        MEL.connect_material_expressions(hide, "", keep, "")
        op2 = MEL.create_material_expression(m, unreal.MaterialExpressionMultiply, -100, 500)
        MEL.connect_material_expressions(op, "", op2, "A"); MEL.connect_material_expressions(keep, "", op2, "B")
        # the bending fades with it: at full refraction a copy fading in (or out) bent the scene behind it at once, a pop
        # at each end of the replay's seam
        fk = MEL.create_material_expression(m, unreal.MaterialExpressionMultiply, -550, 350)
        MEL.connect_material_expressions(fade, "", fk, "A"); MEL.connect_material_expressions(keep, "", fk, "B")
        MEL.connect_material_expressions(fk, "", ior, "Alpha")
        MEL.connect_material_property(op2, "", MP.MP_OPACITY)
        (w if all(ok) else bad)("thin opacity lerp %s %s" % (OPA, ok))
    else:
        m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_SINGLE_LAYER_WATER)
        MEL.connect_material_property(k3((0.03, 0.05, 0.05), -500, 0), "", MP.MP_BASE_COLOR)
        MEL.connect_material_property(k1(0.035, -500, 100), "", MP.MP_ROUGHNESS)
        MEL.connect_material_property(k1(0.5, -500, 200), "", MP.MP_SPECULAR)
        MEL.connect_material_property(k1(1.33, -500, 300), "", MP.MP_REFRACTION)
        out = MEL.create_material_expression(m, unreal.MaterialExpressionSingleLayerWaterMaterialOutput, 0, 500)
        for pin, val, y in (("ScatteringCoefficients", SCAT, 450), ("AbsorptionCoefficients", ABSO, 550),
                            ("ColorScaleBehindWater", (0.92, 0.96, 0.96), 650)):
            ok = MEL.connect_material_expressions(k3(val, -400, y), "", out, pin); (w if ok else bad)("slw pin %s %s" % (pin, ok))
        MEL.connect_material_expressions(k1(0.3, -400, 750), "", out, "PhaseG")
    if vat:
        add_vat(m)
    MEL.recompile_material(m); A.save_asset(mp, only_if_is_dirty=False)
    return m
mp = SAM + "/M_FlipWater"
m = build_material(mp) if E("FLIP6_ONLY", "") != "vat" else unreal.load_asset(mp)
if E("FLIP6_VAT", "1") == "1":
    vm = build_material(SAM + "/M_FlipWaterVAT", vat=True); w("material %s" % (SAM + "/M_FlipWaterVAT"))
    # the replay's slot mesh, from the note AColosseumDesktopWater's recorder leaves (-FountainRecord)
    note = os.path.join(unreal.Paths.project_saved_dir(), "fountain_vat.json")
    if os.path.exists(note) and E("FLIP6_VAT_MESH", "1") == "1":
        v = json.load(open(note))
        ok = unreal.ColosseumDesktopWater.build_replay_mesh(v["mesh"], vm, v["slots"], v["width"],
                                                         unreal.Vector(*v["min"]), unreal.Vector(*v["max"]))
        (w if ok else bad)("replay mesh %s from %s: %s (%d slots, %d frames of %d rows)" % (v["mesh"], note, ok, v["slots"], v["frames"], v["rows"]))
w("material %s" % mp)
ONLY_MAT = E("FLIP6_ONLY", "") in ("material", "vat")
if ONLY_MAT: w("material only (FLIP6_ONLY=material): the systems are left as they are")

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
        bad("kill module %s %s %s" % (ex, str(v)[:200], str(e)[:200]))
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
        (bad if e1 or v1 in ("EXC", "INCOMPLETE") else w)("renderer 1 flag: %s %s" % (str(v1)[:80], str(e1)[:120]))
        pj = {"OverrideMaterials": [{"explicitMat": {"refPath": mp + ".M_FlipWater"}}]}
        d["propertyValues"] = json.dumps(pj) if js else pj
        v2, e2 = call("SetRendererData", {"rendererRef": {"system": {"refPath": sp}, "emitterName": EM, "rendererIndex": 1}, "rendererData": d})
        (bad if e2 or v2 in ("EXC", "INCOMPLETE") else w)("renderer 1 override: %s %s" % (str(v2)[:300], str(e2)[:200]))
        v3, e3 = call("GetRendererData", {"rendererRef": {"system": {"refPath": sp}, "emitterName": EM, "rendererIndex": 1}})
        p3 = json.loads(v3)["returnValue"]["propertyValues"]; p3 = json.loads(p3) if isinstance(p3, str) else p3
        w("renderer 1 now: %s" % str(p3.get("OverrideMaterials"))[:160])
    except Exception as ex:
        bad("renderer 1 %s %s %s" % (ex, str(v)[:200], str(e)[:200]))
    if not SPRAY:
        v, e = call("SetEmitterEnabled", {"emitterRef": {"system": {"refPath": sp}, "emitterName": SEC}, "bEnabled": False})
        (bad if e or v in ("EXC", "INCOMPLETE") else w)("spray off: %s %s" % (str(v)[:80], str(e)[:200]))
    # near-band cull on the Niagara side: beyond SWITCH from the fall, kill the instance (sim and all) and restart it
    # when the camera comes back; checked every frame. Independent of AColosseumDesktopWater's soft Deactivate.
    if ET is not None:
        try: s.set_editor_property("effect_type", ET); w("effect type set on %s" % dp)
        except Exception as ex: bad("effect type %s" % ex)
    # INCOMPLETE is what a commandlet always sees here (the shipped systems' builds said it too): the shaders are compiled when the
    # system is first drawn. Whether it runs shows in the recording (tools/fountain_near.sh record).
    v, e = call("GetSystemCompileState", {"system": {"refPath": sp}}); (bad if e or v == "EXC" else w)("compile %s %s" % (str(v)[:300], str(e)[:100]))
    if not A.save_asset(dp, only_if_is_dirty=False): bad("not saved " + dp)


    w('system %s cells %d ppc %d sdfmult %.2f smooth %d rate %.0f' % (dp, CELLS, PPC, SDFMULT, SMOOTH, RATE))
    return s
def make_effect_type():
    ep = SAM + "/ET_FlipNear"
    try:
        # one that is there is set again, not made anew: the systems refer to it, so it cannot be deleted
        et = unreal.load_asset(ep) if A.does_asset_exist(ep) else AT.create_asset(
            "ET_FlipNear", SAM, unreal.NiagaraEffectType, unreal.NiagaraEffectTypeFactoryNew())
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
        bad("effect type create %s" % ex); return None
if not ONLY_MAT:
    ET = make_effect_type() if E("FLIP6_CULL", "1") == "1" else None
    # FLIP6_MAIN=0 (fount37): leave NS_FlipFall as it is and build only the variants
    SYS = {"A": make_system(SAM + "/NS_FlipFall", CELLS, PPC, SDFMULT, SMOOTH, RATE)} if E("FLIP6_MAIN", "1") == "1" else {}
    # variants to compare (FLIP6_VARIANTS="NAME:key=value,...;..."; keys width, rgrid, sdfmult, ratemul, and (fount37)
    # cells, ppc, piter, smooth): built as NS_FlipFall_<NAME> next to the main system, e.g. a narrower sheet, a lower
    # spawn rate, a coarser surface grid, or the finer fall recorded for the Mac's replay (NS_FlipFall_HQ, see
    # AColosseumDesktopWater LiveReplay: FLIP6_MAIN=0 FLIP6_VARIANTS="HQ:cells=225,ratemul=3.4,piter=60,rgrid=1.5,sdfmult=2.4")
    for _spec in [v for v in E("FLIP6_VARIANTS", "").split(";") if v]:
        _name, _, _kv = _spec.partition(":")
        _o = dict(x.split("=") for x in _kv.split(",") if x)
        _keep = (WIDTH, RGRID, PITER)
        WIDTH = float(_o.get("width", WIDTH)); RGRID = float(_o.get("rgrid", RGRID)); PITER = int(_o.get("piter", PITER))
        _rate = RATE * (WIDTH - 10.0) / (_keep[0] - 10.0) * float(_o.get("ratemul", "1"))
        SYS[_name] = make_system(SAM + "/NS_FlipFall_" + _name, int(_o.get("cells", CELLS)), int(_o.get("ppc", PPC)),
                                 float(_o.get("sdfmult", SDFMULT)), int(_o.get("smooth", SMOOTH)), _rate)
        w("variant %s width %.0f rgrid %.2f rate %.0f piter %d %s" % (_name, WIDTH, RGRID, _rate, PITER, _o))
        WIDTH, RGRID, PITER = _keep


    # ---- what the built assets need (the falls must not pull in the Water plugins)
    reg = unreal.AssetRegistryHelpers.get_asset_registry()
    opt = unreal.AssetRegistryDependencyOptions(include_soft_package_references=True, include_hard_package_references=True)
    seen, todo = set(), [x.get_path_name().split(".")[0] for x in SYS.values()] + [mp]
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
if FAILS:
    LOG.write("FAILED: %d calls\n" % len(FAILS)); LOG.close()
    raise RuntimeError("[flip6] FAILED, %d calls, first: %s" % (len(FAILS), FAILS[0]))
w("done"); LOG.close()
