"""
Blender 5.3.1 Procedural Builder:
Shibuya 3D-to-2D Anime Animated Background for Cosplay (inspired by Yuji Shibuya project)

Separated Collections (Layers):
  01_Road_ถนน
  02_Buildings_ตึก
  03_TrafficLights_ไฟจราจร
  04_Cars_รถยนต์
  05_Crowd_ผู้คน
  06_Camera_Lights
  06B_Cosplay_Yuji_Ref   (toggleable 2D cosplay card using user's Yuji cutout)
  07_LineArt_เส้น2D       (Grease Pencil 2D anime ink outlines)

Run with:
  blender.exe --background --python build_shibuya_scene.py
"""
import os
import math
import random
import bpy
import bmesh
from mathutils import Vector, Euler

PROJECT_DIR = r"C:\Users\watch\blender_shibuya_2d_cosplay"
TEX_DIR = os.path.join(PROJECT_DIR, "textures")
BLEND_PATH = os.path.join(PROJECT_DIR, "Shibuya_2D_Anime_Cosplay_BG.blend")
QA_DIR = os.path.join(PROJECT_DIR, "qa")
YUJI_CUTOUT = r"C:\Users\watch\Downloads\content\fb_photo_1014480564595215\01_model_relit_RGBA_3456x4608.png"

os.makedirs(QA_DIR, exist_ok=True)

FRAME_START = 1
FRAME_END = 240
FPS = 30


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_collection(name, parent=None):
    col = bpy.data.collections.new(name)
    if parent is None:
        bpy.context.scene.collection.children.link(col)
    else:
        parent.children.link(col)
    return col


def link_obj(obj, col):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)
    return obj


def set_fcurves_interpolation(id_block, interp="LINEAR"):
    """Blender 5.3 layered action fcurve interpolation helper."""
    ad = getattr(id_block, "animation_data", None)
    if not ad or not ad.action:
        return
    act = ad.action
    slot = ad.action_slot
    for layer in act.layers:
        for strip in layer.strips:
            try:
                cb = strip.channelbag(slot)
            except Exception:
                cb = None
            if not cb:
                continue
            for fc in cb.fcurves:
                for kp in fc.keyframe_points:
                    kp.interpolation = interp


def load_image(path):
    name = os.path.basename(path)
    if name in bpy.data.images:
        return bpy.data.images[name]
    img = bpy.data.images.load(path)
    return img


def create_box(name, size, loc, col, mat=None, rot=(0, 0, 0), bevel=0.0):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    if bevel > 0.0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=2, affect="EDGES")
    bm.to_mesh(mesh)
    bm.free()
    # Generate simple box-projected UVs
    uv_layer = mesh.uv_layers.new(name="UVMap")
    for poly in mesh.polygons:
        n = poly.normal
        ax = max(range(3), key=lambda i: abs(n[i]))
        for li in poly.loop_indices:
            v = mesh.vertices[mesh.loops[li].vertex_index].co
            if ax == 0:
                u = (v.y / max(0.01, size[1])) + 0.5
                w = (v.z / max(0.01, size[2])) + 0.5
            elif ax == 1:
                u = (v.x / max(0.01, size[0])) + 0.5
                w = (v.z / max(0.01, size[2])) + 0.5
            else:
                u = (v.x / max(0.01, size[0])) + 0.5
                w = (v.y / max(0.01, size[1])) + 0.5
            uv_layer.data[li].uv = (u, w)
    obj = bpy.data.objects.new(name, mesh)
    obj.location = loc
    obj.rotation_euler = rot
    if mat:
        obj.data.materials.append(mat)
    link_obj(obj, col)
    return obj


def create_cylinder(name, radius, depth, loc, col, mat=None, rot=(0, 0, 0), segs=16):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=radius, radius2=radius, depth=depth)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = loc
    obj.rotation_euler = rot
    if mat:
        obj.data.materials.append(mat)
    link_obj(obj, col)
    return obj


def create_uv_plane(name, width, height, loc, col, mat=None, rot=(0, 0, 0)):
    mesh = bpy.data.meshes.new(name)
    w, h = width / 2.0, height / 2.0
    verts = [(-w, -h, 0), (w, -h, 0), (w, h, 0), (-w, h, 0)]
    faces = [(0, 1, 2, 3)]
    mesh.from_pydata(verts, [], faces)
    uv_layer = mesh.uv_layers.new(name="UVMap")
    uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    for li, uv in enumerate(uvs):
        uv_layer.data[li].uv = uv
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = loc
    obj.rotation_euler = rot
    if mat:
        obj.data.materials.append(mat)
    link_obj(obj, col)
    return obj


# ---------------------------------------------------------------------------
# Stylized 2D-Anime Shaders (EEVEE)
# ---------------------------------------------------------------------------
def make_cel_material(name, base_color, shadow_tint=(0.38, 0.42, 0.56, 1.0), roughness=0.45, metallic=0.0):
    """True 2D anime cel-shaded material using ShaderToRGB + ColorRamp in EEVEE."""
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (650, 0)

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (-400, 120)
    bsdf.inputs["Base Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic

    s2r = nt.nodes.new("ShaderNodeShaderToRGB")
    s2r.location = (-120, 120)

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.location = (90, 120)
    ramp.color_ramp.interpolation = "CONSTANT"
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = shadow_tint
    ramp.color_ramp.elements[1].position = 0.22
    ramp.color_ramp.elements[1].color = (0.78, 0.80, 0.88, 1.0)
    e2 = ramp.color_ramp.elements.new(0.62)
    e2.color = (1.05, 1.05, 1.08, 1.0)

    mix_col = nt.nodes.new("ShaderNodeMix")
    mix_col.data_type = "RGBA"
    mix_col.blend_type = "MULTIPLY"
    mix_col.location = (370, 80)
    mix_col.inputs["Factor"].default_value = 1.0
    mix_col.inputs["A"].default_value = base_color

    # Mix small portion of live Principled reflection with cel look so neon reflects!
    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    mix_sh.location = (510, 0)
    mix_sh.inputs["Fac"].default_value = 0.22

    em = nt.nodes.new("ShaderNodeEmission")
    em.location = (380, -140)
    em.inputs["Strength"].default_value = 1.0

    # Real colored bsdf for neon specular sheen
    bsdf_real = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf_real.location = (120, -240)
    bsdf_real.inputs["Base Color"].default_value = base_color
    bsdf_real.inputs["Roughness"].default_value = roughness
    bsdf_real.inputs["Metallic"].default_value = metallic

    nt.links.new(bsdf.outputs["BSDF"], s2r.inputs["Shader"])
    nt.links.new(s2r.outputs["Color"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], mix_col.inputs["B"])
    nt.links.new(mix_col.outputs["Result"], em.inputs["Color"])
    nt.links.new(em.outputs["Emission"], mix_sh.inputs[1])
    nt.links.new(bsdf_real.outputs["BSDF"], mix_sh.inputs[2])
    nt.links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    return mat


def make_emissive_material(name, color, strength=10.0):
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = color
    em.inputs["Strength"].default_value = strength
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat, em


def make_neon_sign_material(name, tex_file, strength=5.5):
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = load_image(os.path.join(TEX_DIR, tex_file))
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = strength
    nt.links.new(tex.outputs["Color"], em.inputs["Color"])
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def make_road_material():
    mat = bpy.data.materials.new("Mat_Wet_Cracked_Shibuya_Road")
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (600, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (260, 0)
    bsdf.inputs["Coat Weight"].default_value = 0.22
    bsdf.inputs["Coat Roughness"].default_value = 0.22
    bsdf.inputs["Specular IOR Level"].default_value = 0.58

    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    tex_alb.location = (-340, 220)
    tex_alb.image = load_image(os.path.join(TEX_DIR, "road_albedo.png"))

    tex_rgh = nt.nodes.new("ShaderNodeTexImage")
    tex_rgh.location = (-340, -60)
    tex_rgh.image = load_image(os.path.join(TEX_DIR, "road_roughness.png"))
    tex_rgh.image.colorspace_settings.name = "Non-Color"

    tex_bmp = nt.nodes.new("ShaderNodeTexImage")
    tex_bmp.location = (-340, -340)
    tex_bmp.image = load_image(os.path.join(TEX_DIR, "road_bump.png"))
    tex_bmp.image.colorspace_settings.name = "Non-Color"

    # High-frequency procedural asphalt grain to break up sharp mirror reflections organically!
    noise_tex = nt.nodes.new("ShaderNodeTexNoise")
    noise_tex.location = (-340, -560)
    noise_tex.inputs["Scale"].default_value = 260.0
    noise_tex.inputs["Detail"].default_value = 6.0

    # Subtle stylized contrast boost on albedo
    bc = nt.nodes.new("ShaderNodeBrightContrast")
    bc.location = (-20, 220)
    bc.inputs["Bright"].default_value = 0.04
    bc.inputs["Contrast"].default_value = 0.10

    # Map roughness to natural wet Shibuya puddles (0.14 to 0.50)
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.location = (-20, -60)
    mr.inputs["From Min"].default_value = 0.0
    mr.inputs["From Max"].default_value = 1.0
    mr.inputs["To Min"].default_value = 0.14
    mr.inputs["To Max"].default_value = 0.50

    bump_grain = nt.nodes.new("ShaderNodeBump")
    bump_grain.location = (-120, -520)
    bump_grain.inputs["Strength"].default_value = 0.22
    bump_grain.inputs["Distance"].default_value = 0.008

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (60, -340)
    bump.inputs["Strength"].default_value = 0.45
    bump.inputs["Distance"].default_value = 0.02

    nt.links.new(tex_alb.outputs["Color"], bc.inputs["Color"])
    nt.links.new(bc.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex_rgh.outputs["Color"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
    nt.links.new(noise_tex.outputs["Fac"], bump_grain.inputs["Height"])
    nt.links.new(bump_grain.outputs["Normal"], bump.inputs["Normal"])
    nt.links.new(tex_bmp.outputs["Color"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_building_cracked_material(name="Mat_Building_Cracked", tint=(1.0, 1.0, 1.0, 1.0), emit_str=2.2):
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (650, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (280, 0)
    bsdf.inputs["Roughness"].default_value = 0.65
    bsdf.inputs["Emission Strength"].default_value = emit_str

    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    tex_alb.location = (-360, 240)
    tex_alb.image = load_image(os.path.join(TEX_DIR, "building_cracked_albedo.png"))

    tex_bmp = nt.nodes.new("ShaderNodeTexImage")
    tex_bmp.location = (-360, -40)
    tex_bmp.image = load_image(os.path.join(TEX_DIR, "building_cracked_bump.png"))
    tex_bmp.image.colorspace_settings.name = "Non-Color"

    tex_em = nt.nodes.new("ShaderNodeTexImage")
    tex_em.location = (-360, -320)
    tex_em.image = load_image(os.path.join(TEX_DIR, "building_cracked_emit.png"))

    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.location = (-20, 240)
    mix.inputs["Factor"].default_value = 1.0
    mix.inputs["B"].default_value = tint

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (-20, -40)
    bump.inputs["Strength"].default_value = 0.95
    bump.inputs["Distance"].default_value = 0.08

    nt.links.new(tex_alb.outputs["Color"], mix.inputs["A"])
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    nt.links.new(tex_bmp.outputs["Color"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(tex_em.outputs["Color"], bsdf.inputs["Emission Color"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_blurred_crowd_material(name, color, alpha=0.82):
    """Smooth alpha-blended smoky silhouette shader (zero dither grain!) for motion-blurred pedestrians."""
    mat = bpy.data.materials.new(name)
    # Use smooth BLENDED transparency (eliminates EEVEE hashed dither noise!)
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "BLENDED"
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (520, 0)

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (0, 80)
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = 0.88

    trans = nt.nodes.new("ShaderNodeBsdfTransparent")
    trans.location = (0, -140)

    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.location = (-260, 220)
    lw.inputs["Blend"].default_value = 0.55

    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.location = (-60, 220)
    inv.inputs[0].default_value = 1.0

    # Smooth power falloff so silhouette edges feather like motion blur!
    pw = nt.nodes.new("ShaderNodeMath")
    pw.operation = "POWER"
    pw.location = (80, 220)
    pw.inputs[1].default_value = 1.65

    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.location = (220, 220)
    mul.inputs[1].default_value = alpha

    mix = nt.nodes.new("ShaderNodeMixShader")
    mix.location = (360, 0)

    nt.links.new(lw.outputs["Facing"], inv.inputs[1])
    nt.links.new(inv.outputs["Value"], pw.inputs[0])
    nt.links.new(pw.outputs["Value"], mul.inputs[0])
    nt.links.new(mul.outputs["Value"], mix.inputs["Fac"])
    nt.links.new(trans.outputs["BSDF"], mix.inputs[1])
    nt.links.new(bsdf.outputs["BSDF"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    return mat


# ---------------------------------------------------------------------------
# Layer 1: 01_Road_ถนน
# ---------------------------------------------------------------------------
def build_road_layer(col):
    mat_road = make_road_material()
    mat_sidewalk = make_cel_material("Mat_Sidewalk", (0.14, 0.15, 0.18, 1.0), roughness=0.22)
    mat_curb = make_cel_material("Mat_Curb", (0.28, 0.30, 0.34, 1.0), roughness=0.42)
    mat_tactile = make_cel_material("Mat_Tactile_Yellow", (0.82, 0.64, 0.10, 1.0), roughness=0.45)
    mat_rubble = make_cel_material("Mat_Rubble_Chunk", (0.11, 0.12, 0.14, 1.0), roughness=0.72)

    # Main road surface: X in [-14, 14] (28m), Y in [-6, 50] (56m)
    road = create_uv_plane("Road_Shibuya_Asphalt", 28.0, 56.0, (0.0, 22.0, 0.0), col, mat_road)

    # Distant avenue continuation (Y = 50 to 90)
    create_uv_plane("Road_Far_Extension", 28.0, 42.0, (0.0, 70.0, -0.01), col, mat_road)

    # Raised Left & Right Sidewalks (segmented around the cross-street Y = 9..16)
    sidewalk_blocks = [
        ("Sidewalk_Left_Near",  (4.4, 14.0, 0.18), (-9.8, 1.8, 0.09)),
        ("Sidewalk_Left_Far",   (4.4, 38.0, 0.18), (-9.8, 35.5, 0.09)),
        ("Sidewalk_Right_Near", (4.4, 14.0, 0.18), (9.8, 1.8, 0.09)),
        ("Sidewalk_Right_Far",  (4.4, 38.0, 0.18), (9.8, 35.5, 0.09)),
    ]
    for name, sz, loc in sidewalk_blocks:
        create_box(name, sz, loc, col, mat_sidewalk, bevel=0.04)

    # Yellow Japanese Braille tactile paving strips near curbs
    for sx in (-7.9, 7.9):
        create_box(f"Tactile_{'L' if sx < 0 else 'R'}_Near", (0.34, 11.5, 0.02), (sx, 2.5, 0.19), col, mat_tactile)
        create_box(f"Tactile_{'L' if sx < 0 else 'R'}_Far",  (0.34, 24.0, 0.02), (sx, 29.0, 0.19), col, mat_tactile)

    # Guardrails / Street bollards on right sidewalk (like Shibuya!)
    mat_metal = make_cel_material("Mat_Street_Metal", (0.55, 0.58, 0.64, 1.0), roughness=0.35, metallic=0.6)
    for idx, gy in enumerate([19.5, 22.0, 24.5, 27.0]):
        create_cylinder(f"Bollard_R_{idx}", 0.07, 0.85, (7.85, gy, 0.60), col, mat_metal)
        create_cylinder(f"Bollard_L_{idx}", 0.07, 0.85, (-7.85, gy, 0.60), col, mat_metal)

    # 3D Cracked Asphalt Debris / Rubble Chunks around foreground impact zone (2.4, 2.2)
    rng = random.Random(2026)
    for i in range(28):
        ang = rng.uniform(0, 2 * math.pi)
        dist = rng.uniform(0.15, 2.2)
        rx = 2.4 + math.cos(ang) * dist
        ry = 2.2 + math.sin(ang) * dist * 0.85
        sx = rng.uniform(0.06, 0.24)
        sy = rng.uniform(0.05, 0.20)
        sz = rng.uniform(0.03, 0.12)
        create_box(
            f"Road_Rubble_{i:02d}",
            (sx, sy, sz),
            (rx, ry, sz * 0.45),
            col,
            mat_rubble,
            rot=(rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3), rng.uniform(0, 3.14)),
            bevel=0.012,
        )

    return road


# ---------------------------------------------------------------------------
# Layer 2: 02_Buildings_ตึก (with 3D Cracks + Shibuya Neon Signs)
# ---------------------------------------------------------------------------
def add_3d_wall_crack(name, origin, normal_dir, scale, col, mat_crack, mat_chip, seed=1):
    """Create a physical 3D jagged anime crack web proud of a building wall (so Line Art & camera see crisp cracks!)."""
    rng = random.Random(seed)
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()

    # Build 6 radiating jagged branches in local YZ plane (wall facing ±X) or XZ plane (wall facing -Y)
    ox, oy, oz = origin
    for b in range(7):
        ang = (2 * math.pi * b / 7.0) + rng.uniform(-0.25, 0.25)
        length = rng.uniform(1.1, 2.8) * scale
        segs = 6
        prev = Vector((0.0, 0.0))
        for s in range(1, segs + 1):
            frac = s / segs
            a = ang + rng.uniform(-0.22, 0.22)
            cur = Vector((math.cos(a) * length * frac, math.sin(a) * length * frac))
            d = (cur - prev)
            if d.length < 1e-4:
                continue
            perp = Vector((-d.y, d.x)).normalized()
            w0 = (0.095 * scale) * (1.0 - 0.72 * ((s - 1) / segs))
            w1 = (0.095 * scale) * (1.0 - 0.72 * (s / segs))
            p0 = prev + perp * w0
            p1 = prev - perp * w0
            p2 = cur - perp * w1
            p3 = cur + perp * w1

            # Map 2D crack quad onto wall plane
            pts3 = []
            for p2d in (p0, p1, p2, p3):
                if normal_dir == "+X":
                    pts3.append((ox + 0.04, oy + p2d.x, oz + p2d.y))
                elif normal_dir == "-X":
                    pts3.append((ox - 0.04, oy + p2d.x, oz + p2d.y))
                else:  # -Y
                    pts3.append((ox + p2d.x, oy - 0.04, oz + p2d.y))
            vs = [bm.verts.new(pt) for pt in pts3]
            try:
                bm.faces.new(vs)
            except ValueError:
                pass
            prev = cur

    bmesh.ops.solidify(bm, geom=list(bm.faces), thickness=0.05)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat_crack)
    link_obj(obj, col)

    # Add 3-4 chipped concrete shards around crack hub
    for k in range(4):
        ca = rng.uniform(0, 6.28)
        cd = rng.uniform(0.15, 0.7) * scale
        cx, cy, cz = ox, oy, oz
        if normal_dir == "+X":
            cx += 0.06
            cy += math.cos(ca) * cd
            cz += math.sin(ca) * cd
        elif normal_dir == "-X":
            cx -= 0.06
            cy += math.cos(ca) * cd
            cz += math.sin(ca) * cd
        else:
            cy -= 0.06
            cx += math.cos(ca) * cd
            cz += math.sin(ca) * cd
        create_box(
            f"{name}_Chip_{k}",
            (0.16 * scale, 0.28 * scale, 0.22 * scale),
            (cx, cy, cz),
            col,
            mat_chip,
            rot=(rng.uniform(-0.5, 0.5), rng.uniform(-0.5, 0.5), rng.uniform(-0.5, 0.5)),
        )
    return obj


def build_buildings_layer(col):
    mat_bldg_l = make_building_cracked_material("Mat_Building_Left_Cracked", tint=(0.76, 0.74, 0.84, 1.0), emit_str=0.85)
    mat_bldg_r = make_building_cracked_material("Mat_Building_Right_Cracked", tint=(0.72, 0.78, 0.88, 1.0), emit_str=0.90)
    mat_bldg_far = make_building_cracked_material("Mat_Building_Far", tint=(0.55, 0.60, 0.74, 1.0), emit_str=0.65)
    mat_dark_trim = make_cel_material("Mat_Building_Trim", (0.08, 0.09, 0.13, 1.0), roughness=0.55)
    mat_crack_ink = make_emissive_material("Mat_Crack_DeepInk", (0.01, 0.01, 0.015, 1.0), strength=0.0)[0]
    mat_chip = make_cel_material("Mat_Concrete_Chip", (0.32, 0.34, 0.40, 1.0), roughness=0.75)

    mat_sign_pink = make_neon_sign_material("Mat_Neon_Pink_Left", "sign_pink_left.png", strength=5.8)
    mat_sign_white = make_neon_sign_material("Mat_Neon_White_Left", "sign_white_left.png", strength=3.0)
    mat_sign_blue = make_neon_sign_material("Mat_Neon_Blue_Right", "sign_blue_right.png", strength=5.6)
    mat_sign_red = make_neon_sign_material("Mat_Neon_Red_Right", "sign_red_right.png", strength=5.2)
    mat_sign_yellow = make_neon_sign_material("Mat_Neon_Yellow_Far", "sign_yellow_far.png", strength=4.2)
    mat_shop_warm, _ = make_emissive_material("Mat_Shop_WarmGlow", (1.0, 0.84, 0.60, 1.0), strength=2.2)

    # --- LEFT SIDE BUILDINGS (matching Yuji left pink/white storefronts!) ---
    # Front-Left Hero Building (just past left cross-street, Y = 17..29)
    create_box("Bldg_Left_Hero", (8.0, 11.5, 19.0), (-14.8, 22.8, 9.5), col, mat_bldg_l, bevel=0.08)
    # Bright ground floor shopfront facing road (+X) and intersection (-Y)
    create_box("Shop_Left_Window_Front", (0.2, 7.2, 3.2), (-10.75, 22.5, 1.9), col, mat_shop_warm)
    create_box("Shop_Left_Window_Corner", (5.5, 0.2, 3.2), (-13.6, 17.0, 1.9), col, mat_shop_warm)
    # Iconic HOT-PINK vertical neon sign protruding on left corner!
    create_box("Sign_Pink_Frame", (0.45, 1.65, 6.2), (-10.2, 17.7, 7.0), col, mat_dark_trim)
    create_uv_plane("Sign_Pink_Front", 1.55, 6.0, (-10.2, 16.85, 7.0), col, mat_sign_pink, rot=(math.radians(90), 0, 0))
    create_uv_plane("Sign_Pink_Side", 1.55, 6.0, (-9.95, 17.7, 7.0), col, mat_sign_pink, rot=(math.radians(90), 0, math.radians(90)))
    # Lavender/White horizontal cafe sign facing intersection (-Y)
    create_uv_plane("Sign_White_LeftCorner", 4.6, 2.7, (-13.6, 16.95, 5.4), col, mat_sign_white, rot=(math.radians(90), 0, 0))

    # 3D Cracks on Left Hero Building (clearly facing camera on -Y and +X!)
    add_3d_wall_crack("Crack_LeftBldg_Front", (-12.5, 17.02, 7.6), "-Y", 1.15, col, mat_crack_ink, mat_chip, seed=11)
    add_3d_wall_crack("Crack_LeftBldg_Side", (-10.78, 20.5, 5.4), "+X", 1.05, col, mat_crack_ink, mat_chip, seed=12)

    # Near-Left Corner Building (framing extreme left edge if visible)
    create_box("Bldg_Left_Near", (8.0, 9.0, 16.0), (-15.0, 3.5, 8.0), col, mat_bldg_l, bevel=0.08)

    # Mid-Left & Far-Left receding Shibuya blocks
    create_box("Bldg_Left_Mid", (8.5, 12.0, 24.0), (-15.0, 35.5, 12.0), col, mat_bldg_far, bevel=0.08)
    create_uv_plane("Sign_Yellow_LeftMid", 1.4, 5.2, (-10.3, 31.0, 8.2), col, mat_sign_yellow, rot=(math.radians(90), 0, 0))
    create_box("Bldg_Left_Far", (9.0, 16.0, 30.0), (-15.2, 50.5, 15.0), col, mat_bldg_far, bevel=0.08)

    # --- RIGHT SIDE BUILDINGS (matching Yuji right vivid BLUE + CRIMSON signs!) ---
    # Front-Right Hero Building (Y = 16.5..29)
    create_box("Bldg_Right_Hero", (8.0, 12.0, 20.0), (14.8, 22.5, 10.0), col, mat_bldg_r, bevel=0.08)
    # Bright warm retail ground floor shopfront
    create_box("Shop_Right_Window_Side", (0.2, 8.2, 3.3), (10.75, 22.2, 1.9), col, mat_shop_warm)
    create_box("Shop_Right_Window_Front", (5.5, 0.2, 3.3), (13.6, 16.45, 1.9), col, mat_shop_warm)
    # Iconic VIVID BLUE vertical neon sign on right corner!
    create_box("Sign_Blue_Frame", (0.5, 1.8, 6.8), (10.2, 17.2, 7.4), col, mat_dark_trim)
    create_uv_plane("Sign_Blue_Front", 1.7, 6.6, (10.2, 16.28, 7.4), col, mat_sign_blue, rot=(math.radians(90), 0, 0))
    create_uv_plane("Sign_Blue_Side", 1.7, 6.6, (9.92, 17.2, 7.4), col, mat_sign_blue, rot=(math.radians(90), 0, math.radians(-90)))
    # Iconic CRIMSON RED billboard right next to the blue sign!
    create_uv_plane("Sign_Red_RightHero", 4.6, 3.6, (10.72, 21.5, 7.2), col, mat_sign_red, rot=(math.radians(90), 0, math.radians(-90)))
    create_uv_plane("Sign_Red_RightFront", 4.2, 3.5, (13.8, 16.42, 6.4), col, mat_sign_red, rot=(math.radians(90), 0, 0))

    # 3D Cracks on Right Hero Building (prominent fractures facing camera!)
    add_3d_wall_crack("Crack_RightBldg_Front", (11.8, 16.46, 4.8), "-Y", 1.15, col, mat_crack_ink, mat_chip, seed=21)
    add_3d_wall_crack("Crack_RightBldg_Side", (10.78, 19.6, 5.2), "-X", 1.25, col, mat_crack_ink, mat_chip, seed=22)

    # Near-Right Building (right edge near camera)
    create_box("Bldg_Right_Near", (8.0, 9.5, 17.0), (15.0, 3.5, 8.5), col, mat_bldg_r, bevel=0.08)

    # Mid-Right & Far-Right receding Shibuya blocks
    create_box("Bldg_Right_Mid", (8.5, 13.0, 26.0), (15.0, 36.0, 13.0), col, mat_bldg_far, bevel=0.08)
    create_uv_plane("Sign_Pink_RightFar", 1.5, 5.5, (10.3, 33.0, 8.5), col, mat_sign_pink, rot=(math.radians(90), 0, 0))
    create_box("Bldg_Right_Far", (9.5, 18.0, 34.0), (15.5, 52.0, 17.0), col, mat_bldg_far, bevel=0.08)

    # Distant Skyline Towers framing left/right with OPEN dark Shibuya night sky canyon in the center!
    create_box("Bldg_Skyline_CenterL", (14.0, 12.0, 36.0), (-14.5, 76.0, 18.0), col, mat_bldg_far)
    create_box("Bldg_Skyline_CenterR", (14.0, 12.0, 40.0), (14.5,  78.0, 20.0), col, mat_bldg_far)
    create_uv_plane("Sign_Far_Blue",   1.8, 6.2, (-8.5, 64.0, 10.5), col, mat_sign_blue, rot=(math.radians(90), 0, 0))
    create_uv_plane("Sign_Far_Yellow", 1.8, 6.0, (8.5,  65.0, 11.0), col, mat_sign_yellow, rot=(math.radians(90), 0, 0))


# ---------------------------------------------------------------------------
# Layer 3: 03_TrafficLights_ไฟจราจร (Animated Color Cycle: Green -> Yellow -> Red)
# ---------------------------------------------------------------------------
def animate_emission_strength(em_node, keyframes):
    inp = em_node.inputs["Strength"]
    for f, val in keyframes:
        inp.default_value = val
        inp.keyframe_insert("default_value", frame=f)
    # Set CONSTANT interpolation on material node tree action
    nt = em_node.id_data
    set_fcurves_interpolation(nt, "CONSTANT")


def animate_light_energy(light_data, keyframes):
    for f, val in keyframes:
        light_data.energy = val
        light_data.keyframe_insert("energy", frame=f)
    set_fcurves_interpolation(light_data, "CONSTANT")


def build_traffic_lights_layer(col):
    mat_pole = make_cel_material("Mat_TrafficPole", (0.34, 0.37, 0.42, 1.0), roughness=0.38, metallic=0.5)
    mat_box = make_cel_material("Mat_TrafficBox", (0.12, 0.13, 0.16, 1.0), roughness=0.42)

    # Shared animated materials for Vehicle Signal (vivid saturated emerald Green / golden Yellow / crimson Red!)
    mat_green, em_green = make_emissive_material("Mat_TL_Green", (0.0, 1.0, 0.32, 1.0), strength=16.0)
    mat_yellow, em_yellow = make_emissive_material("Mat_TL_Yellow", (1.0, 0.56, 0.0, 1.0), strength=0.15)
    mat_red, em_red = make_emissive_material("Mat_TL_Red", (1.0, 0.02, 0.02, 1.0), strength=0.15)

    # Pedestrian signals (opposite phase: Red when cars Green/Yellow, Green when cars Red!)
    mat_ped_red, em_ped_red = make_emissive_material("Mat_Ped_Red", (1.0, 0.04, 0.03, 1.0), strength=14.0)
    mat_ped_grn, em_ped_grn = make_emissive_material("Mat_Ped_Green", (0.0, 1.0, 0.38, 1.0), strength=0.15)

    # Keyframes across 240-frame seamless loop (30fps = 8.0s):
    # F1..80: GREEN | F81..115: YELLOW | F116..210: RED | F211..240: GREEN
    ON_V, OFF_V = 16.5, 0.12
    animate_emission_strength(em_green,  [(1, ON_V), (80, ON_V), (81, OFF_V), (210, OFF_V), (211, ON_V), (240, ON_V)])
    animate_emission_strength(em_yellow, [(1, OFF_V), (80, OFF_V), (81, ON_V), (115, ON_V), (116, OFF_V), (240, OFF_V)])
    animate_emission_strength(em_red,    [(1, OFF_V), (115, OFF_V), (116, ON_V), (210, ON_V), (211, OFF_V), (240, OFF_V)])

    # Pedestrian blink near end of green (F190..209)
    animate_emission_strength(em_ped_red, [(1, 26.0), (115, 26.0), (116, 0.2), (210, 0.2), (211, 26.0), (240, 26.0)])
    animate_emission_strength(em_ped_grn, [
        (1, 0.2), (115, 0.2), (116, 28.0), (188, 28.0),
        (189, 0.2), (194, 28.0), (199, 0.2), (204, 28.0), (210, 0.2), (240, 0.2)
    ])

    def create_gantry(prefix, pole_x, pole_y, arm_dir):
        """arm_dir = +1 extends right (+X), -1 extends left (-X)."""
        # Main vertical pole
        create_cylinder(f"{prefix}_Pole", 0.13, 6.6, (pole_x, pole_y, 3.3), col, mat_pole)
        # Horizontal cantilevered arm at Z=5.35
        arm_len = 3.8
        arm_cx = pole_x + arm_dir * (arm_len * 0.5)
        create_cylinder(f"{prefix}_Arm", 0.085, arm_len, (arm_cx, pole_y, 5.35), col, mat_pole, rot=(0, math.radians(90), 0))

        # Horizontal Japanese 3-lens signal housing facing camera (-Y)
        hx = pole_x + arm_dir * 2.45
        hy = pole_y - 0.18
        hz = 5.35
        create_box(f"{prefix}_Housing", (1.65, 0.38, 0.58), (hx, hy, hz), col, mat_box, bevel=0.04)

        # Lenses: Green (left), Yellow (mid), Red (right) — authentic Japan order!
        lens_specs = [
            ("Green",  hx - 0.50, mat_green,  (0.06, 1.0, 0.45), [(1, 280), (80, 280), (81, 0), (210, 0), (211, 280), (240, 280)]),
            ("Yellow", hx + 0.00, mat_yellow, (1.0, 0.72, 0.05), [(1, 0), (80, 0), (81, 280), (115, 280), (116, 0), (240, 0)]),
            ("Red",    hx + 0.50, mat_red,    (1.0, 0.08, 0.08), [(1, 0), (115, 0), (116, 320), (210, 320), (211, 0), (240, 0)]),
        ]
        for lname, lx, lmat, lcol, lkeys in lens_specs:
            # Lens disk
            create_cylinder(f"{prefix}_Lens_{lname}", 0.18, 0.08, (lx, hy - 0.19, hz), col, lmat, rot=(math.radians(90), 0, 0), segs=20)
            # Protective visor hood over each lens
            create_box(f"{prefix}_Hood_{lname}", (0.38, 0.24, 0.04), (lx, hy - 0.28, hz + 0.19), col, mat_box)
            # Synced dynamic Point Light casting live Green/Yellow/Red light onto pole & wet road!
            ldata = bpy.data.lights.new(f"{prefix}_Light_{lname}", type="POINT")
            ldata.color = lcol
            ldata.shadow_soft_size = 0.25
            animate_light_energy(ldata, lkeys)
            lobj = bpy.data.objects.new(f"{prefix}_Light_{lname}", ldata)
            lobj.location = (lx, hy - 0.45, hz - 0.1)
            link_obj(lobj, col)

        # Lower Pedestrian Signal Box on pole (Z = 3.25)
        px = pole_x + arm_dir * 0.34
        create_box(f"{prefix}_PedBox", (0.42, 0.30, 0.84), (px, pole_y - 0.14, 3.25), col, mat_box, bevel=0.03)
        create_box(f"{prefix}_PedRedLens", (0.26, 0.06, 0.26), (px, pole_y - 0.29, 3.44), col, mat_ped_red)
        create_box(f"{prefix}_PedGrnLens", (0.26, 0.06, 0.26), (px, pole_y - 0.29, 3.06), col, mat_ped_grn)

    # Place 2 hero traffic light gantries clearly visible in frame + 1 far gantry
    create_gantry("TL_Hero_Left",  pole_x=-8.1, pole_y=15.5, arm_dir=+1)
    create_gantry("TL_Hero_Right", pole_x=8.1,  pole_y=15.2, arm_dir=-1)
    create_gantry("TL_Far_Right",  pole_x=8.2,  pole_y=32.0, arm_dir=-1)


# ---------------------------------------------------------------------------
# Layer 4: 04_Cars_รถยนต์ (Stylized 2D Anime Cars + Blinking Turn Signals!)
# ---------------------------------------------------------------------------
def build_stylized_car(name, col, body_color, has_taxi_sign=False, turn_side="LEFT", blink_period=12, blink_offset=0):
    """Build a crisp stylized Japanese sedan/taxi parented to an Empty root with blinking amber turn signal."""
    root = bpy.data.objects.new(name, None)
    link_obj(root, col)

    mat_body = make_cel_material(f"{name}_Paint", body_color, shadow_tint=(0.35, 0.40, 0.54, 1.0), roughness=0.22, metallic=0.18)
    mat_glass = make_cel_material(f"{name}_Glass", (0.06, 0.09, 0.15, 1.0), roughness=0.08, metallic=0.35)
    mat_wheel = make_cel_material(f"{name}_Tire", (0.04, 0.04, 0.05, 1.0), roughness=0.75)
    mat_head, _ = make_emissive_material(f"{name}_Headlight", (1.0, 0.96, 0.88, 1.0), strength=18.0)
    mat_tail, _ = make_emissive_material(f"{name}_Taillight", (1.0, 0.02, 0.02, 1.0), strength=14.0)
    mat_blink, em_blink = make_emissive_material(f"{name}_TurnSignal", (1.0, 0.34, 0.0, 1.0), strength=0.15)
    mat_blink_off, _ = make_emissive_material(f"{name}_TurnSignalOff", (0.35, 0.18, 0.02, 1.0), strength=0.3)

    # Car oriented facing +Y (length along Y = 4.4m, width along X = 1.82m)
    parts = [
        create_box(f"{name}_LowerBody", (1.82, 4.35, 0.68), (0, 0, 0.62), col, mat_body, bevel=0.10),
        create_box(f"{name}_Cabin",     (1.56, 2.15, 0.58), (0, -0.18, 1.18), col, mat_body, bevel=0.12),
        # Front & Rear windshields (slightly proud)
        create_box(f"{name}_WinFront",  (1.44, 0.10, 0.46), (0, 0.88, 1.16), col, mat_glass, rot=(math.radians(-24), 0, 0)),
        create_box(f"{name}_WinRear",   (1.42, 0.10, 0.44), (0, -1.23, 1.16), col, mat_glass, rot=(math.radians(26), 0, 0)),
        create_box(f"{name}_WinSide",   (1.60, 1.72, 0.40), (0, -0.18, 1.19), col, mat_glass),
        # Headlights (+Y front) & Taillights (-Y rear)
        create_box(f"{name}_HeadL", (0.34, 0.10, 0.18), (-0.62, 2.17, 0.68), col, mat_head),
        create_box(f"{name}_HeadR", (0.34, 0.10, 0.18), (0.62,  2.17, 0.68), col, mat_head),
        create_box(f"{name}_TailL", (0.36, 0.10, 0.18), (-0.62, -2.17, 0.72), col, mat_tail),
        create_box(f"{name}_TailR", (0.36, 0.10, 0.18), (0.62,  -2.17, 0.72), col, mat_tail),
    ]

    # 4 Wheels
    for wx in (-0.88, 0.88):
        for wy in (-1.32, 1.32):
            w = create_cylinder(f"{name}_Wheel_{wx:.1f}_{wy:.1f}", 0.34, 0.24, (wx, wy, 0.34), col, mat_wheel, rot=(0, math.radians(90), 0))
            parts.append(w)

    # Optional Tokyo Taxi roof lantern
    if has_taxi_sign:
        mat_taxi, _ = make_emissive_material(f"{name}_TaxiLantern", (1.0, 0.85, 0.25, 1.0), strength=14.0)
        parts.append(create_box(f"{name}_TaxiRoofSign", (0.56, 0.26, 0.22), (0, 0.05, 1.56), col, mat_taxi, bevel=0.04))

    # Oversized crisp AMBER TURN SIGNALS (front & rear corners + side mirror indicator!)
    sx = -0.82 if turn_side == "LEFT" else 0.82
    ox = -sx
    # Active blinking turn signal lamps (front, rear, and roof/mirror repeater so visible from high camera!)
    parts.append(create_box(f"{name}_Blink_Rear",  (0.30, 0.14, 0.20), (sx, -2.18, 0.74), col, mat_blink, bevel=0.02))
    parts.append(create_box(f"{name}_Blink_Front", (0.30, 0.14, 0.20), (sx,  2.18, 0.68), col, mat_blink, bevel=0.02))
    parts.append(create_box(f"{name}_Blink_Side",  (0.14, 0.28, 0.14), (sx * 1.12, 0.72, 0.98), col, mat_blink, bevel=0.02))
    # Inactive opposite corner
    parts.append(create_box(f"{name}_BlinkOff_R", (0.24, 0.10, 0.16), (ox, -2.17, 0.74), col, mat_blink_off))
    parts.append(create_box(f"{name}_BlinkOff_F", (0.24, 0.10, 0.16), (ox,  2.17, 0.68), col, mat_blink_off))

    # Headlight & Taillight spill lights
    hl_data = bpy.data.lights.new(f"{name}_HeadBeam", type="SPOT")
    hl_data.energy = 1200.0
    hl_data.color = (1.0, 0.95, 0.85)
    hl_data.spot_size = math.radians(55)
    hl_data.spot_blend = 0.6
    hl_obj = bpy.data.objects.new(f"{name}_HeadBeam", hl_data)
    hl_obj.location = (0, 2.25, 0.72)
    hl_obj.rotation_euler = (math.radians(82), 0, 0)
    link_obj(hl_obj, col)
    parts.append(hl_obj)

    # Synced Blinking Amber Point Lights (casting bright orange reflection onto wet Shibuya road!)
    bl_keys_em = []
    bl_keys_lt = []
    half = max(4, blink_period // 2)
    for f in range(FRAME_START, FRAME_END + 1, half):
        is_on = (((f + blink_offset) // half) % 2 == 0)
        bl_keys_em.append((f, 24.0 if is_on else 0.10))
        bl_keys_lt.append((f, 360.0 if is_on else 0.0))

    if turn_side in ("LEFT", "RIGHT"):
        animate_emission_strength(em_blink, bl_keys_em)
        for tag, ly in [("Rear", -2.35), ("Front", 2.35)]:
            bd = bpy.data.lights.new(f"{name}_BlinkLight_{tag}", type="POINT")
            bd.color = (1.0, 0.48, 0.02)
            bd.shadow_soft_size = 0.22
            animate_light_energy(bd, bl_keys_lt)
            bo = bpy.data.objects.new(f"{name}_BlinkLight_{tag}", bd)
            bo.location = (sx * 1.15, ly, 0.72)
            link_obj(bo, col)
            parts.append(bo)

    for p in parts:
        p.parent = root
    return root


def build_cars_layer(col):
    # 1. Hero White Shibuya Taxi (matching the iconic white car in Yuji BG!)
    # Slowly rolls into the intersection & turns left with LEFT AMBER TURN SIGNAL blinking!
    taxi = build_stylized_car(
        "Car_Hero_WhiteTaxi_BlinkLeft",
        col,
        body_color=(0.86, 0.88, 0.92, 1.0),
        has_taxi_sign=True,
        turn_side="LEFT",
        blink_period=12,
        blink_offset=0,
    )
    # Clean collision-free path: Taxi stays in center-right lane & signals LEFT turn cleanly!
    taxi_keys = [
        (1,   (0.6,  8.6, 0.0),  (0, 0, math.radians(4))),
        (75,  (0.2, 11.8, 0.0),  (0, 0, math.radians(12))),
        (135, (-0.3, 13.0, 0.0), (0, 0, math.radians(20))),  # slows on Yellow/Red while pedestrians cross!
        (195, (-0.6, 13.4, 0.0), (0, 0, math.radians(26))),
        (240, (-1.8, 14.4, 0.0), (0, 0, math.radians(42))),
    ]
    for f, loc, rot in taxi_keys:
        taxi.location = loc
        taxi.rotation_euler = rot
        taxi.keyframe_insert("location", frame=f)
        taxi.keyframe_insert("rotation_euler", frame=f)

    # 2. Hero Silver Sedan on upper-left lane (zero collision with taxi!) signaling RIGHT turn!
    sedan = build_stylized_car(
        "Car_Hero_SilverSedan_BlinkRight",
        col,
        body_color=(0.48, 0.52, 0.62, 1.0),
        has_taxi_sign=False,
        turn_side="RIGHT",
        blink_period=14,
        blink_offset=5,
    )
    sedan_keys = [
        (1,   (-7.4, 15.8, 0.0), (0, 0, math.radians(-86))),
        (95,  (-5.6, 15.6, 0.0), (0, 0, math.radians(-84))),
        (165, (-5.1, 15.4, 0.0), (0, 0, math.radians(-80))),
        (240, (-4.5, 14.8, 0.0), (0, 0, math.radians(-68))),
    ]
    for f, loc, rot in sedan_keys:
        sedan.location = loc
        sedan.rotation_euler = rot
        sedan.keyframe_insert("location", frame=f)
        sedan.keyframe_insert("rotation_euler", frame=f)

    # 3. Distant Cruiser driving deep down Shibuya street
    far_car = build_stylized_car(
        "Car_Far_Cruiser",
        col,
        body_color=(0.18, 0.21, 0.28, 1.0),
        has_taxi_sign=False,
        turn_side="NONE",
    )
    for f, loc in [(1, (2.2, 22.0, 0.0)), (240, (2.2, 54.0, 0.0))]:
        far_car.location = loc
        far_car.rotation_euler = (0, 0, 0)
        far_car.keyframe_insert("location", frame=f)
    set_fcurves_interpolation(far_car, "LINEAR")


# ---------------------------------------------------------------------------
# Layer 5: 05_Crowd_ผู้คน (Motion-Blurred Walking Pedestrians + Cyclist)
# ---------------------------------------------------------------------------
def build_blurred_pedestrian(name, col, coat_color, start_pos, end_pos, walk_speed_cycles=6, is_cyclist=False):
    """
    Create a stylized Shibuya pedestrian with:
    1. Smooth walking translation (triggers real EEVEE Motion Blur!)
    2. Animated stride legs/arms
    3. Semi-transparent Fresnel-softened silhouette + 2 trailing motion-smear ghosts
       so they look cinematically blurred ('เดินผ่านไปมาแบบเบลอๆ') in BOTH stills and video!
    """
    root = bpy.data.objects.new(name, None)
    link_obj(root, col)

    mat_main = make_blurred_crowd_material(f"{name}_MainMat", coat_color, alpha=0.80)
    mat_ghost1 = make_blurred_crowd_material(f"{name}_Ghost1Mat", coat_color, alpha=0.30)
    mat_ghost2 = make_blurred_crowd_material(f"{name}_Ghost2Mat", coat_color, alpha=0.13)
    mat_head = make_blurred_crowd_material(f"{name}_HeadMat", (0.12, 0.11, 0.14, 1.0), alpha=0.82)

    # Facing direction from start_pos -> end_pos
    dv = Vector(end_pos) - Vector(start_pos)
    yaw = math.atan2(dv.y, dv.x) - math.pi / 2.0  # +Y local is forward

    # Build main stylized human silhouette (smooth rounded coat & head, zero boxy slabs!)
    torso = create_cylinder(f"{name}_Torso", 0.21, 0.86, (0, 0, 1.12), col, mat_main, segs=12)
    torso.scale = (1.05, 0.68, 1.0)
    head = create_cylinder(f"{name}_Head", 0.13, 0.24, (0, 0.02, 1.68), col, mat_head, segs=12)
    leg_l = create_cylinder(f"{name}_LegL", 0.075, 0.78, (-0.10, 0, 0.40), col, mat_main, segs=10)
    leg_r = create_cylinder(f"{name}_LegR", 0.075, 0.78, (0.10,  0, 0.40), col, mat_main, segs=10)
    arm_l = create_cylinder(f"{name}_ArmL", 0.055, 0.62, (-0.25, 0, 1.12), col, mat_main, segs=8)
    arm_r = create_cylinder(f"{name}_ArmR", 0.055, 0.62, (0.25,  0, 1.12), col, mat_main, segs=8)

    parts = [torso, head, leg_l, leg_r, arm_l, arm_r]

    # Smooth human-shaped translucent motion-blur trails (zero rectangular blocks!)
    for g_idx, (gy, gmat) in enumerate([(-0.26, mat_ghost1), (-0.54, mat_ghost2)]):
        g_torso = create_cylinder(f"{name}_SmearT{g_idx}", 0.22, 1.18, (0, gy, 0.92), col, gmat, segs=12)
        g_torso.scale = (1.05, 0.85, 1.0)
        g_head = create_cylinder(f"{name}_SmearH{g_idx}", 0.13, 0.24, (0, gy, 1.66), col, gmat, segs=10)
        parts.extend([g_torso, g_head])

    if is_cyclist:
        mat_bike = make_blurred_crowd_material(f"{name}_BikeMat", (0.25, 0.28, 0.34, 1.0), alpha=0.75)
        parts.append(create_cylinder(f"{name}_WheelF", 0.34, 0.06, (0,  0.55, 0.34), col, mat_bike, rot=(0, math.radians(90), 0)))
        parts.append(create_cylinder(f"{name}_WheelR", 0.34, 0.06, (0, -0.55, 0.34), col, mat_bike, rot=(0, math.radians(90), 0)))
        parts.append(create_box(f"{name}_BikeFrame", (0.08, 1.15, 0.48), (0, 0, 0.58), col, mat_bike))

    for p in parts:
        p.parent = root

    # Animate walking translation across full 240 frames (linear velocity for crisp EEVEE motion blur!)
    root.rotation_euler = (0, 0, yaw)
    root.location = start_pos
    root.keyframe_insert("location", frame=FRAME_START)
    root.location = end_pos
    root.keyframe_insert("location", frame=FRAME_END)
    set_fcurves_interpolation(root, "LINEAR")

    # Animate stride leg/arm swing
    if not is_cyclist:
        steps = max(4, walk_speed_cycles * 2)
        for s in range(steps + 1):
            f = int(FRAME_START + (FRAME_END - FRAME_START) * (s / steps))
            ang = math.radians(24) * (1 if s % 2 == 0 else -1)
            leg_l.rotation_euler = (ang, 0, 0)
            leg_r.rotation_euler = (-ang, 0, 0)
            arm_l.rotation_euler = (-ang * 0.65, 0, 0)
            arm_r.rotation_euler = (ang * 0.65, 0, 0)
            for limb in (leg_l, leg_r, arm_l, arm_r):
                limb.keyframe_insert("rotation_euler", frame=f)

    return root


def build_crowd_layer(col):
    # Pedestrians crossing far crosswalk, foreground-edge, and walking along sidewalks!
    # Includes a right-sidewalk cyclist + pedestrians matching Yuji reference!
    specs = [
        # Right sidewalk walkers & cyclist (very visible on upper-right of Yuji BG!)
        ("Crowd_Cyclist_Right", (0.14, 0.16, 0.22, 1.0), (8.6, 25.0, 0.18), (8.5, 11.5, 0.18), 8, True),
        ("Crowd_RightWalk_01",  (0.08, 0.09, 0.12, 1.0), (9.4, 22.5, 0.18), (9.2, 12.0, 0.18), 7, False),
        ("Crowd_RightWalk_02",  (0.16, 0.14, 0.18, 1.0), (8.9, 13.5, 0.18), (9.1, 24.5, 0.18), 7, False),
        ("Crowd_RightWalk_03",  (0.10, 0.11, 0.15, 1.0), (9.8, 17.5, 0.18), (9.6, 28.0, 0.18), 6, False),

        # Far crosswalk pedestrians crossing left <-> right (in front of glowing signs!)
        ("Crowd_CrossFar_01",   (0.07, 0.08, 0.11, 1.0), (-8.5, 18.2, 0.0), (7.5,  18.4, 0.0), 9, False),
        ("Crowd_CrossFar_02",   (0.18, 0.14, 0.16, 1.0), (-5.5, 19.3, 0.0), (9.5,  19.0, 0.0), 8, False),
        ("Crowd_CrossFar_03",   (0.09, 0.10, 0.14, 1.0), (8.2,  17.6, 0.0), (-7.8, 17.8, 0.0), 9, False),
        ("Crowd_CrossFar_04",   (0.12, 0.12, 0.16, 1.0), (4.5,  19.8, 0.0), (-9.2, 19.5, 0.0), 7, False),

        # Midground blurred passersby crossing foreground-mid intersection edges
        ("Crowd_MidBlur_01",    (0.06, 0.07, 0.10, 1.0), (-9.5, 8.2, 0.0),  (6.5,  8.8, 0.0), 10, False),
        ("Crowd_MidBlur_02",    (0.12, 0.10, 0.15, 1.0), (9.2,  6.8, 0.0),  (-6.8, 7.2, 0.0), 10, False),

        # Left sidewalk walkers
        ("Crowd_LeftWalk_01",   (0.08, 0.09, 0.12, 1.0), (-9.2, 24.0, 0.18), (-8.8, 13.0, 0.18), 7, False),
        ("Crowd_LeftWalk_02",   (0.15, 0.12, 0.16, 1.0), (-8.8, 16.5, 0.18), (-9.2, 27.5, 0.18), 7, False),
    ]
    for name, color, p0, p1, cyc, is_bike in specs:
        build_blurred_pedestrian(name, col, color, p0, p1, walk_speed_cycles=cyc, is_cyclist=is_bike)


# ---------------------------------------------------------------------------
# Layer 6: Camera, Shibuya Neon Lighting & Toggleable Cosplay Card
# ---------------------------------------------------------------------------
def build_camera_and_lighting(col_cam, col_cosplay):
    scene = bpy.context.scene

    # Night sky world (deep Shibuya indigo-slate)
    world = bpy.data.worlds.new("World_Shibuya_Night")
    scene.world = world
    nt = world.node_tree
    bg = nt.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.015, 0.019, 0.032, 1.0)
        bg.inputs["Strength"].default_value = 0.75

    # Main Camera: High-angle Dutch tilt matching Yuji Shibuya BG (3:4 vertical portrait!)
    cam_data = bpy.data.cameras.new("Camera_Shibuya_2D")
    cam_data.lens = 24.0
    cam_data.sensor_width = 36.0
    cam_data.clip_start = 0.1
    cam_data.clip_end = 250.0
    # Subtle cinematic Depth of Field focused on mid-foreground crosswalk
    cam_data.dof.use_dof = True
    cam_data.dof.focus_distance = 11.0
    cam_data.dof.aperture_fstop = 4.0

    cam_obj = bpy.data.objects.new("Camera_Shibuya_2D", cam_data)
    link_obj(cam_obj, col_cam)
    scene.camera = cam_obj

    # Position high looking down at crosswalk + buildings + traffic lights
    base_loc = Vector((0.35, -3.2, 7.6))
    target = Vector((0.0, 12.2, 1.2))
    direction = (target - base_loc).normalized()
    rot_quat = direction.to_track_quat("-Z", "Y")
    # Apply dramatic Dutch roll tilt (~11 degrees) matching Yuji diagonal crosswalk!
    roll_quat = Euler((0.0, 0.0, math.radians(-11.5)), "XYZ").to_quaternion()
    final_euler = (rot_quat @ roll_quat).to_euler()

    # Subtle handheld anime camera drift (seamless loop across 240 frames)
    for f in range(FRAME_START, FRAME_END + 1, 15):
        t = (f - 1) / float(FRAME_END - FRAME_START)
        ang = 2.0 * math.pi * t
        cam_obj.location = (
            base_loc.x + math.sin(ang) * 0.18,
            base_loc.y + math.cos(ang) * 0.12,
            base_loc.z + math.sin(ang * 2.0) * 0.06,
        )
        cam_obj.rotation_euler = (
            final_euler.x + math.radians(math.sin(ang) * 0.35),
            final_euler.y + math.radians(math.cos(ang) * 0.25),
            final_euler.z + math.radians(math.sin(ang) * 0.30),
        )
        cam_obj.keyframe_insert("location", frame=f)
        cam_obj.keyframe_insert("rotation_euler", frame=f)

    # Shibuya Atmospheric Neon Bounce Lights (soft broad pools on wet road — zero sharp light-bar reflections!)
    def add_area_light(name, loc, rot_deg, color, energy, size_x, size_y, spec_fac=0.22):
        ld = bpy.data.lights.new(name, type="AREA")
        ld.shape = "RECTANGLE"
        ld.size = size_x
        ld.size_y = size_y
        ld.color = color
        ld.energy = energy
        if hasattr(ld, "specular_factor"):
            ld.specular_factor = spec_fac
        lo = bpy.data.objects.new(name, ld)
        lo.location = loc
        lo.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        link_obj(lo, col_cam)
        return lo

    # Hot-Pink left neon spill onto wet intersection (broad soft pink glow like Yuji BG!)
    add_area_light("Light_Neon_Pink_Left", (-8.8, 14.5, 5.2), (62, 0, -56), (1.0, 0.08, 0.56), 5200.0, 8.5, 9.0, spec_fac=0.20)
    # Vivid Cyan-Blue right neon spill onto wet intersection (broad soft cyan glow like Yuji BG!)
    add_area_light("Light_Neon_Cyan_Right", (8.8, 15.0, 5.2), (62, 0, 56), (0.06, 0.62, 1.0), 5000.0, 8.5, 9.0, spec_fac=0.20)
    # Cool moonlight / streetlamp fill on foreground cracked crosswalk
    add_area_light("Light_Foreground_StreetFill", (0.0, 2.8, 10.5), (16, 0, 0), (0.80, 0.86, 1.0), 2600.0, 12.0, 12.0, spec_fac=0.12)
    # Distant Shibuya canyon glow
    add_area_light("Light_Far_CityGlow", (0.0, 46.0, 13.0), (50, 0, 0), (1.0, 0.72, 0.58), 4200.0, 16.0, 10.0, spec_fac=0.15)

    # Optional Toggleable 2D Cosplay Card (user's real Yuji cutout!)
    if os.path.exists(YUJI_CUTOUT):
        mat_yuji = bpy.data.materials.new("Mat_Cosplay_Yuji_2D")
        nt_y = mat_yuji.node_tree
        nt_y.nodes.clear()
        out_y = nt_y.nodes.new("ShaderNodeOutputMaterial")
        tex_y = nt_y.nodes.new("ShaderNodeTexImage")
        tex_y.image = load_image(YUJI_CUTOUT)
        em_y = nt_y.nodes.new("ShaderNodeEmission")
        em_y.inputs["Strength"].default_value = 1.0
        tr_y = nt_y.nodes.new("ShaderNodeBsdfTransparent")
        mix_y = nt_y.nodes.new("ShaderNodeMixShader")
        nt_y.links.new(tex_y.outputs["Color"], em_y.inputs["Color"])
        nt_y.links.new(tex_y.outputs["Alpha"], mix_y.inputs["Fac"])
        nt_y.links.new(tr_y.outputs["BSDF"], mix_y.inputs[1])
        nt_y.links.new(em_y.outputs["Emission"], mix_y.inputs[2])
        nt_y.links.new(mix_y.outputs["Shader"], out_y.inputs["Surface"])

        # Place card parented cleanly to camera at distance 4.2m matching 3:4 portrait aspect
        card_h = 4.2 * (36.0 / 24.0) * 0.94
        card_w = card_h * (3.0 / 4.0)
        card = create_uv_plane("Cosplay_Yuji_2D_Card", card_w, card_h, (0.0, 0.0, -4.2), col_cosplay, mat_yuji)
        card.parent = cam_obj
        # Hide cosplay card by default so BG renders clean; user can toggle 06B_Cosplay_Yuji_Ref ON anytime!
        col_cosplay.hide_viewport = True
        col_cosplay.hide_render = True

    return cam_obj


# ---------------------------------------------------------------------------
# Layer 7: 07_LineArt_เส้น2D (Grease Pencil 2D Anime Ink Outlines)
# ---------------------------------------------------------------------------
def build_line_art_layer(col_lineart, target_collections, cam_obj):
    gp = bpy.data.grease_pencils.new("Shibuya_2D_LineArt_GP")
    gpo = bpy.data.objects.new("Shibuya_2D_LineArt", gp)
    link_obj(gpo, col_lineart)

    layer = gp.layers.new("Anime_Ink_Lines")
    layer.frames.new(FRAME_START)

    mat_ink = bpy.data.materials.new("Mat_Anime_Ink_Black")
    bpy.data.materials.create_gpencil_data(mat_ink)
    mat_ink.grease_pencil.color = (0.02, 0.02, 0.04, 0.90)
    gp.materials.append(mat_ink)

    for idx, tcol in enumerate(target_collections):
        mod = gpo.modifiers.new(f"LineArt_{tcol.name}", "LINEART")
        mod.source_type = "COLLECTION"
        mod.source_collection = tcol
        mod.target_layer = "Anime_Ink_Lines"
        mod.target_material = mat_ink
        mod.radius = 0.0045  # crisp anime ink line weight
        mod.crease_threshold = math.radians(125.0)
        mod.use_crease = True
        mod.use_material = False
        mod.source_camera = cam_obj

    return gpo


# ---------------------------------------------------------------------------
# Render Settings + Blender 5.3 Compositor (Neon Bloom + Anime Contrast)
# ---------------------------------------------------------------------------
def configure_render_and_compositor():
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1080
    scene.render.resolution_y = 1440  # Exact 3:4 portrait matching Yuji Cosplay!
    scene.render.resolution_percentage = 100
    scene.render.fps = FPS
    scene.frame_start = FRAME_START
    scene.frame_end = FRAME_END

    # Enable EEVEE Raytracing (live wet road neon reflections!) & strong Motion Blur (blurred crowd!)
    scene.eevee.use_raytracing = True
    scene.eevee.taa_render_samples = 32
    scene.eevee.taa_samples = 16
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.95
    scene.eevee.motion_blur_steps = 8

    # Film / Color Management (AgX Medium High Contrast for punchy anime night look)
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    scene.view_settings.exposure = 0.15

    # Compositor: Soft Neon Bloom (Glare) for traffic lights, turn signals & Tokyo signs!
    cg = bpy.data.node_groups.new("Shibuya_Anime_Compositor", "CompositorNodeTree")
    scene.compositing_node_group = cg
    cg.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")

    rl = cg.nodes.new("CompositorNodeRLayers")
    rl.location = (-300, 0)

    glare = cg.nodes.new("CompositorNodeGlare")
    glare.location = (40, 0)
    for gtype in ("Bloom", "Fog Glow", "BLOOM", "FOG_GLOW"):
        try:
            glare.inputs["Type"].default_value = gtype
            break
        except Exception:
            pass
    try:
        glare.inputs["Threshold"].default_value = 1.25
        glare.inputs["Strength"].default_value = 0.42
        glare.inputs["Size"].default_value = 0.72
    except Exception:
        pass

    out = cg.nodes.new("NodeGroupOutput")
    out.location = (380, 0)

    cg.links.new(rl.outputs["Image"], glare.inputs["Image"])
    cg.links.new(glare.outputs["Image"], out.inputs["Image"])


# ---------------------------------------------------------------------------
# Main Build & QA Render
# ---------------------------------------------------------------------------
def main():
    clear_scene()

    col_road = make_collection("01_Road_ถนน")
    col_bldg = make_collection("02_Buildings_ตึก")
    col_tl = make_collection("03_TrafficLights_ไฟจราจร")
    col_cars = make_collection("04_Cars_รถยนต์")
    col_crowd = make_collection("05_Crowd_ผู้คน")
    col_cam = make_collection("06_Camera_Lights")
    col_cosplay = make_collection("06B_Cosplay_Yuji_Ref")
    col_lineart = make_collection("07_LineArt_เส้น2D")

    build_road_layer(col_road)
    build_buildings_layer(col_bldg)
    build_traffic_lights_layer(col_tl)
    build_cars_layer(col_cars)
    build_crowd_layer(col_crowd)
    cam_obj = build_camera_and_lighting(col_cam, col_cosplay)
    build_line_art_layer(col_lineart, [col_bldg, col_tl, col_cars], cam_obj)
    configure_render_and_compositor()

    # Pack all generated textures into the .blend so it's 100% portable!
    bpy.ops.file.pack_all()
    bpy.context.scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=BLEND_PATH)
    print(f"Saved Blender 5.3 scene to: {BLEND_PATH}")

    # Render 4 QA keyframes (Green/BlinkOn, Yellow, Red/BlinkOn, + Yuji Cosplay Overlay) at 50% res for fast visual check
    scene = bpy.context.scene
    scene.render.resolution_percentage = 50  # 540x720 quick QA
    scene.render.image_settings.file_format = "PNG"

    qa_frames = [
        (36,  "qa_01_green_blink.png",  False),
        (96,  "qa_02_yellow_light.png", False),
        (156, "qa_03_red_crowd.png",    False),
        (156, "qa_04_with_yuji_2d.png", True),
    ]
    for f, fname, show_yuji in qa_frames:
        col_cosplay.hide_render = not show_yuji
        col_cosplay.hide_viewport = not show_yuji
        scene.frame_set(f)
        scene.render.filepath = os.path.join(QA_DIR, fname)
        bpy.ops.render.render(write_still=True)
        print(f"Rendered QA frame {f}: {fname}")

    # Restore default state (100% res, Yuji ref hidden, frame 1) & save final .blend
    col_cosplay.hide_render = True
    col_cosplay.hide_viewport = True
    scene.render.resolution_percentage = 100
    scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=BLEND_PATH)
    print("DONE!")


if __name__ == "__main__":
    main()
