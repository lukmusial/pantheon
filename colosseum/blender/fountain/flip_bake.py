"""The Meta Sudans's falls as a liquid: Mantaflow FLIP of one 22.5-degree wedge of the ring (1.95 m chord), 30 fps, then
its frames 46 to 135 (3 s, once the falls have reached the pool) as an Alembic.

    blender -b --factory-startup --python blender/fountain/flip_bake.py -- <out folder> <resolution>

Run through tools/fountain_falls.sh, which holds the shipped settings: resolution 192 (2.3 cm cells; about 7 minutes).
Writes to <out folder>: cache/ (the simulation), falls_wedge.abc (the full mesh, about 300,000 triangles a frame) and
falls_wedge.blend, which abc_export.py thins to the shipped assets/fountain/falls_wedge.abc. Needs nothing but Blender 5.3.
Metres; the drip edge is at y = 0, z = 4.19, outward +y, the pool's surface at z = 0. The simulation is not bit-for-bit
repeatable across Blender versions; the shipped file is of 2026-12-20.
"""
import bpy, sys, os
OUT = sys.argv[sys.argv.index("--") + 1]; RES = int(sys.argv[sys.argv.index("--") + 2])
A, B = 46, 135
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene; sc.render.fps = 30; sc.frame_start = 1; sc.frame_end = B
def box(name, lo, hi):
    c = [(lo[i] + hi[i]) / 2 for i in range(3)]; d = [hi[i] - lo[i] for i in range(3)]
    bpy.ops.mesh.primitive_cube_add(location=c); o = bpy.context.object; o.name = name
    o.scale = [x / 2 for x in d]; bpy.ops.object.transform_apply(scale=True); return o
dom = box("Falls", (-0.975, -0.22, -0.06), (0.975, 0.68, 4.40))
m = dom.modifiers.new("Fluid", "FLUID"); m.fluid_type = "DOMAIN"; s = m.domain_settings
s.domain_type = "LIQUID"; s.resolution_max = RES; s.use_mesh = True; s.cache_type = "ALL"
s.cache_directory = os.path.join(OUT, "cache"); s.cache_frame_start = 1; s.cache_frame_end = B
for b in ("front", "back", "right", "left", "top", "bottom"):
    setattr(s, "use_collision_border_" + b, False)
s.use_flip_particles = True if hasattr(s, "use_flip_particles") else None
def flow(o, kind, vel=None):
    f = o.modifiers.new("Fluid", "FLUID"); f.fluid_type = "FLOW"; fs = f.flow_settings
    fs.flow_type = "LIQUID"; fs.flow_behavior = kind
    if vel: fs.use_initial_velocity = True; fs.velocity_coord = vel
    o.display_type = "WIRE"; o.hide_render = True
flow(box("Veil", (-0.975, -0.012, 4.17), (0.975, 0.012, 4.21)), "INFLOW", (0, 0.38, -0.35))
for i, x in enumerate((-0.80, -0.47, -0.08, 0.31, 0.66)):      # five threads per wedge (64 + a veil around)
    bpy.ops.mesh.primitive_cylinder_add(radius=0.032 + 0.008 * (i % 2), depth=0.06, location=(x, 0.0, 4.20))
    flow(bpy.context.object, "INFLOW", (0, 0.38, -0.45 - 0.1 * (i % 3)))
flow(box("Pool", (-0.975, -0.22, -0.06), (0.975, 0.68, 0.0)), "OUTFLOW")
bpy.context.view_layer.objects.active = dom; dom.select_set(True)
with bpy.context.temp_override(active_object=dom, object=dom):
    bpy.ops.fluid.bake_all()
print("BAKED")
for o in bpy.context.scene.objects: o.select_set(o == dom)
bpy.ops.wm.alembic_export(filepath=os.path.join(OUT, "falls_wedge.abc"), start=A, end=B, selected=True,
                          uvs=False, normals=True, face_sets=False, export_hair=False, export_particles=False)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "falls_wedge.blend"))
print("DONE")
