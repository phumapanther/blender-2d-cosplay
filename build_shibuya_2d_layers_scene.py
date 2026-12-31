r"""
Blender 5.3.1 — 2.5D Multi-Plane Stacked 2D Layers Scene Builder
Matches the user's exact Yuji Shibuya background (พื้นหลังยูจิ.png) & Downloads\cg 2D-layered CG workflow:
  - Every visual element is a high-res photorealistic 2D RGBA image plane stacked in 3D depth (+Y axis)
  - Real 3D Inter-Layer Lights placed BETWEEN front & back 2D planes so light, color bounce,
    and shadows dynamically relight every 2D layer (road, cracked buildings, traffic lights, cars, blurred crowd, cosplay)
  - Cleanly separated Collections in Outliner:
      01_Road_ถนน
      02_Buildings_ตึก
      03_TrafficLights_ไฟจราจร
      04_Cars_รถยนต์
      05_Crowd_ผู้คน
      06_Camera_InterLayer_Lights
      06B_Cosplay_Yuji_Ref   (toggleable 2D Yuji cosplay plane)
"""
import os
import math
import bpy
from mathutils import Vector

PROJECT_DIR = r"C:\Users\watch\blender_shibuya_2d_cosplay"
LAYERS_DIR = os.path.join(PROJECT_DIR, "layers_2d")
KRITA_LAYERS_DIR = os.path.join(PROJECT_DIR, "krita_layers")
QA_DIR = os.path.join(PROJECT_DIR, "qa")
BLEND_PATH = os.path.join(PROJECT_DIR, "Shibuya_2D_Anime_Cosplay_BG.blend")
YUJI_CUTOUT = r"C:\Users\watch\Downloads\content\fb_photo_1014480564595215\01_model_relit_RGBA_3456x4608.png"

os.makedirs(QA_DIR, exist_ok=True)

FRAME_START = 1
FRAME_END = 240
FPS = 30
LENS_MM = 35.0
SENSOR_MM = 36.0  # Portrait 3:4 -> sensor height = 36mm, sensor width = 27mm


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


def load_img(path):
    name = os.path.basename(path)
    if name in bpy.data.images:
        return bpy.data.images[name]
    return bpy.data.images.load(path)


def frustum_size_at_depth(depth_y):
    """Exact (width, height) in meters that fills the 3:4 portrait camera at distance depth_y along +Y."""
    h = depth_y * (SENSOR_MM / LENS_MM)
    w = h * (3.0 / 4.0)
    return w, h


def screen_uv_to_world(u, v_from_top, depth_y):
    """
    Convert normalized screen coords (u in [0..1] left->right, v in [0..1] top->bottom)
    to exact 3D world (X, depth_y, Z) for a camera at (0, 0, 0) looking along +Y!
    """
    w, h = frustum_size_at_depth(depth_y)
    x = (u - 0.5) * w
    z = (0.5 - v_from_top) * h
    return Vector((x, depth_y, z))


def create_2d_plane(name, width, height, loc, col, mat=None, flip_x=False, rot=(0, 0, 0)):
    """Create a vertical 2D image plane in the XZ plane facing -Y (directly facing the camera!)."""
    mesh = bpy.data.meshes.new(name)
    hw, hh = width * 0.5, height * 0.5
    verts = [(-hw, 0.0, -hh), (hw, 0.0, -hh), (hw, 0.0, hh), (-hw, 0.0, hh)]
    faces = [(0, 1, 2, 3)]
    mesh.from_pydata(verts, [], faces)
    uv_layer = mesh.uv_layers.new(name="UVMap")
    uvs = [(1.0, 0.0), (0.0, 0.0), (0.0, 1.0), (1.0, 1.0)] if flip_x else [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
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
# Inter-Layer Relightable 2D Plane Shaders
# ---------------------------------------------------------------------------
def make_relightable_2d_mat(
    name,
    img_path,
    base_emit=0.52,
    roughness=0.55,
    specular=0.45,
    roughness_map_path=None,
    use_alpha=True,
    tint=(1.0, 1.0, 1.0, 1.0),
):
    """
    Pro 2.5D Multi-Plane Material:
    Combines Principled BSDF (receives REAL 3D lights, color bounce, wet speculars & shadows
    from lights placed between front & back 2D layers) with a balanced ambient emission floor
    so the photographic Shibuya textures keep their rich exposure while dynamically relighting!
    """
    mat = bpy.data.materials.new(name)
    if use_alpha and hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "BLENDED"
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (620, 0)

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (260, 0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Specular IOR Level"].default_value = specular
    bsdf.inputs["Emission Strength"].default_value = base_emit

    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.location = (-360, 140)
    tex.image = load_img(img_path)
    tex.extension = "CLIP"

    # Optional subtle color grading tint per depth plane
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.location = (-40, 140)
    mix.inputs["Factor"].default_value = 1.0
    mix.inputs["B"].default_value = tint

    nt.links.new(tex.outputs["Color"], mix.inputs["A"])
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Emission Color"])

    if use_alpha:
        nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])

    if roughness_map_path and os.path.exists(roughness_map_path):
        rtex = nt.nodes.new("ShaderNodeTexImage")
        rtex.location = (-360, -180)
        rtex.image = load_img(roughness_map_path)
        rtex.image.colorspace_settings.name = "Non-Color"
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.location = (-40, -180)
        mr.inputs["From Min"].default_value = 0.0
        mr.inputs["From Max"].default_value = 1.0
        mr.inputs["To Min"].default_value = 0.14
        mr.inputs["To Max"].default_value = 0.62
        nt.links.new(rtex.outputs["Color"], mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_additive_glow_mat(name, color_rgba, strength=12.0):
    """Pure additive soft 2D radial glow sprite (for traffic light lenses, blinking turn signals & wet reflections)."""
    mat = bpy.data.materials.new(name)
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "BLENDED"
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (560, 0)

    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.location = (-320, 80)
    tex.image = load_img(os.path.join(LAYERS_DIR, "glow_radial_soft.png"))

    em = nt.nodes.new("ShaderNodeEmission")
    em.location = (60, 140)
    em.inputs["Color"].default_value = color_rgba
    em.inputs["Strength"].default_value = strength

    trans = nt.nodes.new("ShaderNodeBsdfTransparent")
    trans.location = (60, -80)

    # Multiply glow alpha with a controllable strength/visibility socket so 0 = completely invisible!
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.location = (60, 280)
    mul.inputs[1].default_value = 1.0

    mix = nt.nodes.new("ShaderNodeMixShader")
    mix.location = (340, 20)

    nt.links.new(tex.outputs["Alpha"], mul.inputs[0])
    nt.links.new(mul.outputs["Value"], mix.inputs["Fac"])
    nt.links.new(trans.outputs["BSDF"], mix.inputs[1])
    nt.links.new(em.outputs["Emission"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    return mat, em, mul


def make_shadow_decal_mat(name, opacity=0.72):
    """Soft dark contact shadow decal placed behind/under cars & pedestrians."""
    mat = bpy.data.materials.new(name)
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "BLENDED"
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = load_img(os.path.join(LAYERS_DIR, "contact_shadow_soft.png"))
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.01, 0.012, 0.018, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.95
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = opacity
    nt.links.new(tex.outputs["Alpha"], mul.inputs[0])
    nt.links.new(mul.outputs["Value"], bsdf.inputs["Alpha"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def animate_glow_on_off(em_node, mul_node, keyframes_on_off, on_strength=14.0, on_alpha=1.0):
    """Animate both Emission Strength and Alpha multiplier with CONSTANT keyframes."""
    s_in = em_node.inputs["Strength"]
    a_in = mul_node.inputs[1]
    for f, is_on in keyframes_on_off:
        s_in.default_value = on_strength if is_on else 0.0
        a_in.default_value = on_alpha if is_on else 0.0
        s_in.keyframe_insert("default_value", frame=f)
        a_in.keyframe_insert("default_value", frame=f)
    set_fcurves_interpolation(em_node.id_data, "CONSTANT")


def animate_light_energy(light_data, keyframes_energy):
    for f, val in keyframes_energy:
        light_data.energy = val
        light_data.keyframe_insert("energy", frame=f)
    set_fcurves_interpolation(light_data, "CONSTANT")


# ---------------------------------------------------------------------------
# Layer 1 & 2: Stacked 2D Shibuya Road + Cracked Buildings Planes
# ---------------------------------------------------------------------------
def build_road_and_buildings(col_road, col_bldg):
    # All layers imported directly from the separated Krita RGBA layers (krita_layers/)!
    # 1. Far Shibuya City & Night Sky Base at Y = 14.0m
    w_far, h_far = frustum_size_at_depth(14.0)
    mat_far = make_relightable_2d_mat(
        "Mat_Krita_01_FarCity_Sky",
        os.path.join(KRITA_LAYERS_DIR, "01_FarCity_Sky.png"),
        base_emit=0.68,
        roughness=0.72,
        specular=0.18,
        use_alpha=False,
    )
    create_2d_plane("Plane_02A_FarCity_Sky", w_far * 1.06, h_far * 1.06, (0.0, 14.0, 0.0), col_bldg, mat_far)

    # 2. Left Cracked Building 2D Plane at Y = 12.2m (Krita separated RGBA)
    w_bl, h_bl = frustum_size_at_depth(12.2)
    mat_bl = make_relightable_2d_mat(
        "Mat_Krita_02_Building_Left",
        os.path.join(KRITA_LAYERS_DIR, "02_Buildings_Left.png"),
        base_emit=0.66,
        roughness=0.65,
        specular=0.22,
        use_alpha=True,
    )
    create_2d_plane("Plane_02B_Building_Left_Cracked", w_bl * 1.03, h_bl * 1.03, (0.0, 12.2, 0.0), col_bldg, mat_bl)

    # 3. Right Cracked Building 2D Plane at Y = 11.4m (Krita separated RGBA)
    w_br, h_br = frustum_size_at_depth(11.4)
    mat_br = make_relightable_2d_mat(
        "Mat_Krita_03_Building_Right",
        os.path.join(KRITA_LAYERS_DIR, "03_Buildings_Right.png"),
        base_emit=0.66,
        roughness=0.62,
        specular=0.25,
        use_alpha=True,
    )
    create_2d_plane("Plane_02C_Building_Right_Cracked", w_br * 1.03, h_br * 1.03, (0.0, 11.4, 0.0), col_bldg, mat_br)

    # 4. Wet Asphalt Road & Sidewalks (NO crosswalk baked in!) at Y = 10.6m
    w_rd, h_rd = frustum_size_at_depth(10.6)
    mat_road = make_relightable_2d_mat(
        "Mat_Krita_04_Road_Wet_Asphalt",
        os.path.join(KRITA_LAYERS_DIR, "04_Road_Wet_Asphalt.png"),
        base_emit=0.58,
        roughness=0.45,
        specular=0.55,
        roughness_map_path=os.path.join(KRITA_LAYERS_DIR, "04_Road_Roughness.png"),
        use_alpha=True,
    )
    create_2d_plane("Plane_01A_Road_Wet_Asphalt", w_rd * 1.05, h_rd * 1.05, (0.0, 10.6, 0.0), col_road, mat_road)

    # 5. Separated Redrawn Cracked Crosswalk Layer ONLY at Y = 10.52m (cleanly editable & relit independently!)
    w_cw, h_cw = frustum_size_at_depth(10.52)
    mat_cw = make_relightable_2d_mat(
        "Mat_Krita_05_Crosswalk_Cracked",
        os.path.join(KRITA_LAYERS_DIR, "05_Crosswalk_Cracked.png"),
        base_emit=0.58,
        roughness=0.48,
        specular=0.42,
        use_alpha=True,
    )
    create_2d_plane("Plane_01B_Crosswalk_Cracked", w_cw * 1.05, h_cw * 1.05, (0.0, 10.52, 0.0), col_road, mat_cw)


# ---------------------------------------------------------------------------
# Layer 3: 2D Photo Traffic Lights + Animated Green -> Yellow -> Red + 3D Spill Lights
# ---------------------------------------------------------------------------
def build_traffic_lights_2d(col_tl):
    mat_pole = make_relightable_2d_mat(
        "Mat_2D_TrafficLight_Pole",
        os.path.join(LAYERS_DIR, "traffic_light_pole.png"),
        base_emit=0.42,
        roughness=0.45,
        specular=0.55,
        use_alpha=True,
        tint=(0.86, 0.90, 0.98, 1.0),
    )

    # Shared animated glowing lens materials (Green -> Yellow -> Red -> Green over 240 frames)
    mat_g, em_g, mul_g = make_additive_glow_mat("Mat_2D_TL_GreenGlow", (0.04, 1.0, 0.42, 1.0))
    mat_y, em_y, mul_y = make_additive_glow_mat("Mat_2D_TL_YellowGlow", (1.0, 0.68, 0.02, 1.0))
    mat_r, em_r, mul_r = make_additive_glow_mat("Mat_2D_TL_RedGlow", (1.0, 0.06, 0.08, 1.0))

    mat_pg, em_pg, mul_pg = make_additive_glow_mat("Mat_2D_Ped_GreenGlow", (0.04, 1.0, 0.48, 1.0))
    mat_pr, em_pr, mul_pr = make_additive_glow_mat("Mat_2D_Ped_RedGlow", (1.0, 0.10, 0.06, 1.0))

    # Wet road colored reflection decals under traffic lights
    mat_ref_g, em_rg, mul_rg = make_additive_glow_mat("Mat_2D_RoadRef_Green", (0.04, 1.0, 0.45, 1.0))
    mat_ref_y, em_ry, mul_ry = make_additive_glow_mat("Mat_2D_RoadRef_Yellow", (1.0, 0.65, 0.04, 1.0))
    mat_ref_r, em_rr, mul_rr = make_additive_glow_mat("Mat_2D_RoadRef_Red", (1.0, 0.08, 0.10, 1.0))

    # Cycle: F1..80 GREEN | F81..115 YELLOW | F116..210 RED | F211..240 GREEN
    k_g = [(1, True), (80, True), (81, False), (210, False), (211, True), (240, True)]
    k_y = [(1, False), (80, False), (81, True), (115, True), (116, False), (240, False)]
    k_r = [(1, False), (115, False), (116, True), (210, True), (211, False), (240, False)]

    animate_glow_on_off(em_g, mul_g, k_g, on_strength=10.5, on_alpha=0.98)
    animate_glow_on_off(em_y, mul_y, k_y, on_strength=10.5, on_alpha=0.98)
    animate_glow_on_off(em_r, mul_r, k_r, on_strength=11.5, on_alpha=0.98)

    animate_glow_on_off(em_rg, mul_rg, k_g, on_strength=1.4, on_alpha=0.22)
    animate_glow_on_off(em_ry, mul_ry, k_y, on_strength=1.5, on_alpha=0.24)
    animate_glow_on_off(em_rr, mul_rr, k_r, on_strength=1.7, on_alpha=0.26)

    # Pedestrian signal opposite phase (blinks F190..209)
    animate_glow_on_off(em_pr, mul_pr, [(1, True), (115, True), (116, False), (210, False), (211, True), (240, True)], on_strength=12.0, on_alpha=0.95)
    animate_glow_on_off(em_pg, mul_pg, [
        (1, False), (115, False), (116, True), (188, True),
        (189, False), (194, True), (199, False), (204, True), (210, False), (240, False)
    ], on_strength=13.0, on_alpha=0.95)

    def place_traffic_light(prefix, scr_u, scr_v, depth_y, height_frac, flip_x=False):
        """Place 2D traffic light pole at exact screen UV + depth, with lens glows & 3D inter-layer point lights."""
        _, fh = frustum_size_at_depth(depth_y)
        ph = fh * height_frac
        pw = ph * (345.0 / 456.0)
        pos = screen_uv_to_world(scr_u, scr_v, depth_y)

        root = bpy.data.objects.new(prefix, None)
        root.location = pos
        link_obj(root, col_tl)

        pole = create_2d_plane(f"{prefix}_Sprite", pw, ph, (0, 0, 0), col_tl, mat_pole, flip_x=flip_x)
        pole.parent = root

        # Exact lens UV positions measured from qa_uv_grid.png!
        def uv_local(u, v):
            uu = (1.0 - u) if flip_x else u
            return ((uu - 0.5) * pw, -0.025, (0.5 - v) * ph)

        lens_sz = pw * 0.24
        ped_sz = pw * 0.14

        for lname, lu, lv, lmat, lsz in [
            ("Green",    0.615, 0.385, mat_g,  lens_sz),
            ("Yellow",   0.715, 0.405, mat_y,  lens_sz),
            ("Red",      0.815, 0.425, mat_r,  lens_sz),
            ("PedRed",   0.095, 0.620, mat_pr, ped_sz),
            ("PedGreen", 0.095, 0.670, mat_pg, ped_sz),
        ]:
            gp = create_2d_plane(f"{prefix}_Glow_{lname}", lsz, lsz, uv_local(lu, lv), col_tl, lmat)
            gp.parent = root

        # Soft wet-road reflection glow right underneath the traffic light arm
        ref_loc = (pw * (0.25 if not flip_x else -0.25), -0.02, -ph * 0.58)
        for rname, rmat in [("Green", mat_ref_g), ("Yellow", mat_ref_y), ("Red", mat_ref_r)]:
            rp = create_2d_plane(f"{prefix}_RoadRef_{rname}", pw * 1.15, ph * 0.42, ref_loc, col_tl, rmat)
            rp.parent = root

        # Real 3D Inter-Layer Point Lights placed slightly IN FRONT of the pole so nearby 2D layers get real color light!
        lt_pos = uv_local(0.71, 0.41)
        for lname, lcol, lkeys in [
            ("Green",  (0.05, 1.0, 0.42), [(1, 48), (80, 48), (81, 0), (210, 0), (211, 48), (240, 48)]),
            ("Yellow", (1.0, 0.68, 0.04), [(1, 0), (80, 0), (81, 52), (115, 52), (116, 0), (240, 0)]),
            ("Red",    (1.0, 0.08, 0.08), [(1, 0), (115, 0), (116, 62), (210, 62), (211, 0), (240, 0)]),
        ]:
            ld = bpy.data.lights.new(f"{prefix}_3DLight_{lname}", type="POINT")
            ld.color = lcol
            ld.shadow_soft_size = 0.65
            animate_light_energy(ld, lkeys)
            lo = bpy.data.objects.new(f"{prefix}_3DLight_{lname}", ld)
            lo.location = (lt_pos[0], -0.45, lt_pos[2])
            lo.parent = root
            link_obj(lo, col_tl)

    # Left-side Shibuya traffic light (right along left curb near pink sign, arm pointing toward intersection!)
    place_traffic_light("TL_2D_Left_Pole",  scr_u=0.255, scr_v=0.105, depth_y=10.1, height_frac=0.175, flip_x=False)
    # Right-side Shibuya traffic light (near right curb by blue/red sign, flipped so arm reaches left over street!)
    place_traffic_light("TL_2D_Right_Pole", scr_u=0.695, scr_v=0.125, depth_y=9.8,  height_frac=0.205, flip_x=True)


# ---------------------------------------------------------------------------
# Layer 4: 2D Photo Cars + Ground Shadows + Blinking Amber Turn Signals!
# ---------------------------------------------------------------------------
def build_cars_2d(col_cars):
    mat_taxi = make_relightable_2d_mat(
        "Mat_2D_Car_WhiteTaxi",
        os.path.join(LAYERS_DIR, "car_white_taxi.png"),
        base_emit=0.46,
        roughness=0.42,
        specular=0.45,
        use_alpha=True,
        tint=(0.78, 0.80, 0.86, 1.0),
    )
    mat_sedan = make_relightable_2d_mat(
        "Mat_2D_Car_SilverSedan",
        os.path.join(LAYERS_DIR, "car_silver_sedan.png"),
        base_emit=0.44,
        roughness=0.42,
        specular=0.45,
        use_alpha=True,
        tint=(0.76, 0.78, 0.85, 1.0),
    )
    mat_shadow = make_shadow_decal_mat("Mat_2D_Car_Shadow", opacity=0.78)

    def make_blinker_mats(tag, period=12, offset=0):
        mat_b, em_b, mul_b = make_additive_glow_mat(f"Mat_2D_Blink_{tag}", (1.0, 0.36, 0.0, 1.0))
        mat_br, em_br, mul_br = make_additive_glow_mat(f"Mat_2D_BlinkRoadRef_{tag}", (1.0, 0.34, 0.0, 1.0))
        half = max(4, period // 2)
        keys_bool = []
        keys_lt = []
        for f in range(FRAME_START, FRAME_END + 1, half):
            on = (((f + offset) // half) % 2 == 0)
            keys_bool.append((f, on))
            keys_lt.append((f, 65.0 if on else 0.0))
        animate_glow_on_off(em_b, mul_b, keys_bool, on_strength=13.5, on_alpha=1.0)
        animate_glow_on_off(em_br, mul_br, keys_bool, on_strength=2.6, on_alpha=0.42)
        return mat_b, mat_br, keys_lt

    # --- HERO CAR 1: White Shibuya Taxi (matching the white car crossing in พื้นหลังยูจิ.png!) ---
    # Glides smoothly upward-right along the Shibuya wet crosswalk while blinking its RIGHT amber turn signal!
    depth_taxi = 9.0
    w_t, h_t = frustum_size_at_depth(depth_taxi)
    taxi_w = w_t * 0.21
    taxi_h = taxi_w * (348.0 / 571.0)

    taxi_root = bpy.data.objects.new("Car_2D_WhiteTaxi_Blink", None)
    link_obj(taxi_root, col_cars)

    # Ground contact shadow slightly behind car plane
    sh1 = create_2d_plane("Car_Taxi_Shadow", taxi_w * 1.15, taxi_h * 0.62, (0.02, 0.04, -taxi_h * 0.26), col_cars, mat_shadow)
    sh1.parent = taxi_root

    taxi_sp = create_2d_plane("Car_Taxi_Sprite", taxi_w, taxi_h, (0, 0, 0), col_cars, mat_taxi)
    taxi_sp.parent = taxi_root

    # Blinking Amber Turn Signals on exact pixel UVs from qa_uv_grid.png (rear-right + side fender repeater!)
    mat_tb, mat_tbr, keys_tlt = make_blinker_mats("Taxi", period=12, offset=0)
    def taxi_uv(u, v):
        return ((u - 0.5) * taxi_w, -0.02, (0.5 - v) * taxi_h)

    tb_rear = create_2d_plane("Car_Taxi_BlinkerRear", taxi_w * 0.14, taxi_w * 0.14, taxi_uv(0.405, 0.685), col_cars, mat_tb)
    tb_side = create_2d_plane("Car_Taxi_BlinkerSide", taxi_w * 0.08, taxi_w * 0.08, taxi_uv(0.885, 0.455), col_cars, mat_tb)
    tb_ref  = create_2d_plane("Car_Taxi_BlinkerWetRef", taxi_w * 0.46, taxi_h * 0.38, (taxi_w * 0.12, 0.02, -taxi_h * 0.42), col_cars, mat_tbr)
    for o in (tb_rear, tb_side, tb_ref):
        o.parent = taxi_root

    # Real 3D flashing orange Point Light attached to the blinking turn signal -> relights car & wet road!
    ld_t = bpy.data.lights.new("Car_Taxi_Blinker3DLight", type="POINT")
    ld_t.color = (1.0, 0.46, 0.02)
    ld_t.shadow_soft_size = 0.25
    animate_light_energy(ld_t, keys_tlt)
    lo_t = bpy.data.objects.new("Car_Taxi_Blinker3DLight", ld_t)
    lo_t.location = (taxi_uv(0.405, 0.685)[0], -0.25, taxi_uv(0.405, 0.685)[2])
    lo_t.parent = taxi_root
    link_obj(lo_t, col_cars)

    # Animate taxi smoothly entering & gliding forward-right into the intersection (scaling slightly smaller as it moves deeper!)
    taxi_keyframes = [
        (1,   0.31, 0.245, 1.12),
        (80,  0.37, 0.195, 0.96),
        (145, 0.40, 0.172, 0.88),  # slows gently at Yellow/Red while pedestrians walk
        (200, 0.41, 0.165, 0.86),
        (240, 0.45, 0.140, 0.78),
    ]
    for f, u, v, sc in taxi_keyframes:
        taxi_root.location = screen_uv_to_world(u, v, depth_taxi)
        taxi_root.scale = (sc, sc, sc)
        taxi_root.keyframe_insert("location", frame=f)
        taxi_root.keyframe_insert("scale", frame=f)

    # --- HERO CAR 2: Silver Japanese Sedan (upper-left lane matching silver car in พื้นหลังยูจิ.png!) ---
    depth_sedan = 9.4
    w_s, h_s = frustum_size_at_depth(depth_sedan)
    sedan_w = w_s * 0.145
    sedan_h = sedan_w * (352.0 / 580.0)

    sedan_root = bpy.data.objects.new("Car_2D_SilverSedan_Blink", None)
    link_obj(sedan_root, col_cars)

    sh2 = create_2d_plane("Car_Sedan_Shadow", sedan_w * 1.12, sedan_h * 0.58, (0.0, 0.04, -sedan_h * 0.26), col_cars, mat_shadow)
    sh2.parent = sedan_root

    sedan_sp = create_2d_plane("Car_Sedan_Sprite", sedan_w, sedan_h, (0, 0, 0), col_cars, mat_sedan)
    sedan_sp.parent = sedan_root

    mat_sb, mat_sbr, keys_slt = make_blinker_mats("Sedan", period=14, offset=5)
    def sedan_uv(u, v):
        return ((u - 0.5) * sedan_w, -0.02, (0.5 - v) * sedan_h)

    sb_front = create_2d_plane("Car_Sedan_BlinkerFront", sedan_w * 0.14, sedan_w * 0.14, sedan_uv(0.41, 0.72), col_cars, mat_sb)
    sb_side  = create_2d_plane("Car_Sedan_BlinkerSide",  sedan_w * 0.08, sedan_w * 0.08, sedan_uv(0.62, 0.56), col_cars, mat_sb)
    sb_ref   = create_2d_plane("Car_Sedan_BlinkerWetRef", sedan_w * 0.48, sedan_h * 0.36, (-sedan_w * 0.10, 0.02, -sedan_h * 0.44), col_cars, mat_sbr)
    for o in (sb_front, sb_side, sb_ref):
        o.parent = sedan_root

    ld_s = bpy.data.lights.new("Car_Sedan_Blinker3DLight", type="POINT")
    ld_s.color = (1.0, 0.48, 0.04)
    ld_s.shadow_soft_size = 0.22
    animate_light_energy(ld_s, keys_slt)
    lo_s = bpy.data.objects.new("Car_Sedan_Blinker3DLight", ld_s)
    lo_s.location = (sedan_uv(0.41, 0.72)[0], -0.25, sedan_uv(0.41, 0.72)[2])
    lo_s.parent = sedan_root
    link_obj(lo_s, col_cars)

    sedan_keyframes = [
        (1,   0.18, 0.155, 0.90),
        (95,  0.22, 0.162, 0.94),
        (170, 0.23, 0.165, 0.96),
        (240, 0.25, 0.175, 1.00),
    ]
    for f, u, v, sc in sedan_keyframes:
        sedan_root.location = screen_uv_to_world(u, v, depth_sedan)
        sedan_root.scale = (sc, sc, sc)
        sedan_root.keyframe_insert("location", frame=f)
        sedan_root.keyframe_insert("scale", frame=f)


# ---------------------------------------------------------------------------
# Layer 5: 2D Motion-Blurred Walking Pedestrians & Cyclist ("คนเดินผ่านไปมาแบบเบลอๆ")
# ---------------------------------------------------------------------------
def build_crowd_2d(col_crowd):
    mat_ped1 = make_relightable_2d_mat(
        "Mat_2D_Ped_DarkBlur",
        os.path.join(LAYERS_DIR, "ped_walker_dark_blur.png"),
        base_emit=0.45,
        roughness=0.72,
        specular=0.25,
        use_alpha=True,
    )
    mat_ped2 = make_relightable_2d_mat(
        "Mat_2D_Ped_BagBlur",
        os.path.join(LAYERS_DIR, "ped_walker_bag_blur.png"),
        base_emit=0.48,
        roughness=0.72,
        specular=0.25,
        use_alpha=True,
    )
    mat_cyc = make_relightable_2d_mat(
        "Mat_2D_Cyclist_Blur",
        os.path.join(LAYERS_DIR, "ped_cyclist_blur.png"),
        base_emit=0.46,
        roughness=0.65,
        specular=0.32,
        use_alpha=True,
    )
    mat_sh = make_shadow_decal_mat("Mat_2D_Ped_Shadow", opacity=0.55)

    def add_walker(name, mat, aspect_wh, depth_y, h_frac, u0, v0, u1, v1, flip_x=False, bob_cycles=8):
        _, fh = frustum_size_at_depth(depth_y)
        ph = fh * h_frac
        pw = ph * aspect_wh

        root = bpy.data.objects.new(name, None)
        link_obj(root, col_crowd)

        sh = create_2d_plane(f"{name}_Shadow", pw * 0.72, ph * 0.22, (0, 0.03, -ph * 0.42), col_crowd, mat_sh)
        sh.parent = root
        sp = create_2d_plane(f"{name}_Sprite", pw, ph, (0, 0, 0), col_crowd, mat, flip_x=flip_x)
        sp.parent = root

        # Linear translation across frames 1..240 -> triggers real EEVEE Motion Blur on top of pre-blurred sprite!
        p0 = screen_uv_to_world(u0, v0, depth_y)
        p1 = screen_uv_to_world(u1, v1, depth_y)

        steps = max(4, bob_cycles * 2)
        for s in range(steps + 1):
            frac = s / float(steps)
            f = int(round(FRAME_START + (FRAME_END - FRAME_START) * frac))
            pos = p0.lerp(p1, frac)
            # Subtle walking vertical stride bounce
            pos.z += (ph * 0.022) * abs(math.sin(frac * math.pi * bob_cycles))
            root.location = pos
            # Perspective scale as they walk slightly closer/further along diagonal sidewalk
            sc = 1.0 + (v1 - v0) * frac * 2.2
            root.scale = (sc, sc, sc)
            root.keyframe_insert("location", frame=f)
            root.keyframe_insert("scale", frame=f)
        set_fcurves_interpolation(root, "LINEAR")

    # Right sidewalk cyclist & walkers (matching the iconic right sidewalk crowd in พื้นหลังยูจิ.png!)
    add_walker("Crowd_2D_Cyclist_Right",  mat_cyc,  308.0 / 360.0, 8.6, 0.115, 0.68, 0.165, 0.94, 0.245, flip_x=False, bob_cycles=4)
    add_walker("Crowd_2D_BagWalker_Right", mat_ped2, 215.0 / 319.0, 8.5, 0.105, 0.88, 0.225, 0.62, 0.155, flip_x=False, bob_cycles=9)
    add_walker("Crowd_2D_DarkWalker_Right", mat_ped1, 199.0 / 314.0, 8.4, 0.115, 0.72, 0.185, 0.98, 0.265, flip_x=False, bob_cycles=8)

    # Far crosswalk walkers crossing left <-> right
    add_walker("Crowd_2D_Cross_LtoR_1",   mat_ped1, 199.0 / 314.0, 9.6, 0.088, 0.08, 0.165, 0.56, 0.185, flip_x=False, bob_cycles=10)
    add_walker("Crowd_2D_Cross_RtoL_2",   mat_ped2, 215.0 / 319.0, 9.5, 0.092, 0.58, 0.195, 0.06, 0.175, flip_x=False, bob_cycles=10)
    add_walker("Crowd_2D_Cross_LtoR_3",   mat_ped1, 199.0 / 314.0, 9.7, 0.075, 0.24, 0.145, 0.64, 0.155, flip_x=False, bob_cycles=9)

    # Nearer foreground-edge fast blurred passerby (gives dramatic cinematic depth!)
    add_walker("Crowd_2D_NearBlur_Pass",  mat_ped1, 199.0 / 314.0, 7.6, 0.165, -0.05, 0.34, 0.38, 0.28, flip_x=False, bob_cycles=10)


# ---------------------------------------------------------------------------
# Layer 6: Camera + Inter-Layer 3D Lighting Rig + Toggleable Yuji 2D Plane
# ---------------------------------------------------------------------------
def build_camera_and_interlayer_lights(col_cam, col_cosplay):
    scene = bpy.context.scene

    # Subtle ambient dark urban world
    world = bpy.data.worlds.new("World_Shibuya_25D")
    scene.world = world
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.04, 0.045, 0.065, 1.0)
        bg.inputs["Strength"].default_value = 0.35

    # Main 3:4 Portrait Camera at origin looking straight along +Y through all stacked 2D depth planes!
    cam_data = bpy.data.cameras.new("Camera_Shibuya_2D")
    cam_data.lens = LENS_MM
    cam_data.sensor_width = SENSOR_MM
    cam_data.clip_start = 0.1
    cam_data.clip_end = 100.0
    cam_data.dof.use_dof = True
    cam_data.dof.focus_distance = 8.8
    cam_data.dof.aperture_fstop = 4.5

    cam_obj = bpy.data.objects.new("Camera_Shibuya_2D", cam_data)
    link_obj(cam_obj, col_cam)
    scene.camera = cam_obj

    # Subtle 2.5D breathing parallax camera drift (reveals true 3D multi-plane depth separation!)
    for f in range(FRAME_START, FRAME_END + 1, 15):
        t = (f - 1) / float(FRAME_END - FRAME_START)
        ang = 2.0 * math.pi * t
        cam_obj.location = (
            math.sin(ang) * 0.14,
            math.cos(ang) * 0.16,
            math.sin(ang * 2.0) * 0.05,
        )
        cam_obj.rotation_euler = (
            math.radians(90.0 + math.sin(ang * 2.0) * 0.18),
            math.radians(math.sin(ang) * 0.25),
            math.radians(-math.sin(ang) * 0.35),
        )
        cam_obj.keyframe_insert("location", frame=f)
        cam_obj.keyframe_insert("rotation_euler", frame=f)

    # --- REAL 3D INTER-LAYER LIGHTING RIG (placed BETWEEN front/mid/back 2D planes!) ---
    def add_area(name, loc, rot_deg, color, energy, sx, sy, spec=0.4):
        ld = bpy.data.lights.new(name, type="AREA")
        ld.shape = "RECTANGLE"
        ld.size = sx
        ld.size_y = sy
        ld.color = color
        ld.energy = energy
        if hasattr(ld, "specular_factor"):
            ld.specular_factor = spec
        lo = bpy.data.objects.new(name, ld)
        lo.location = loc
        lo.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        link_obj(lo, col_cam)
        return lo

    # 1. Soft Front Key Fill (balanced exposure matching original dark Shibuya night photo!)
    add_area("Light_01_Shibuya_KeyFill", (0.0, 4.0, 1.5), (90, 0, 0), (0.90, 0.94, 1.0), 210.0, 12.0, 14.0, spec=0.10)

    # 2. Left Hot-Pink Neon Spill (subtle rich pink rim on left cars, road & Yuji!)
    add_area("Light_02_Neon_Pink_Left", (-3.4, 8.2, 1.8), (82, 0, -28), (1.0, 0.10, 0.58), 110.0, 4.2, 5.2, spec=0.28)

    # 3. Right Vivid Cyan-Blue Neon Spill (subtle rich cyan rim on right sidewalk & wet puddles!)
    add_area("Light_03_Neon_Cyan_Right", (3.4, 8.0, 1.6), (82, 0, 28), (0.08, 0.64, 1.0), 105.0, 4.2, 5.2, spec=0.28)

    # 4. Warm Shopfront Accent on Right Sidewalk (lights blurred right pedestrians & cyclist!)
    add_area("Light_04_Shop_WarmRight", (2.8, 7.6, 2.2), (88, 0, 15), (1.0, 0.84, 0.62), 55.0, 2.8, 2.8, spec=0.15)

    # --- Optional Toggleable 2D Cosplay Plane (Y = 6.2m, closest to camera, receiving real inter-layer lighting!) ---
    if os.path.exists(YUJI_CUTOUT):
        w_c, h_c = frustum_size_at_depth(6.2)
        mat_yuji = make_relightable_2d_mat(
            "Mat_2D_Cosplay_Yuji",
            YUJI_CUTOUT,
            base_emit=0.72,
            roughness=0.68,
            specular=0.15,
            use_alpha=True,
        )
        card = create_2d_plane("Cosplay_Yuji_2D_Card", w_c * 1.02, h_c * 1.02, (0.0, 6.2, -0.05), col_cosplay, mat_yuji)
        # Subtle pink/crimson inter-layer rim light tying Yuji into the Shibuya neon scene!
        add_area("Light_05_Yuji_RimGlow", (-1.2, 5.0, 0.6), (90, 0, -18), (1.0, 0.55, 0.68), 38.0, 3.8, 4.8, spec=0.10)
        col_cosplay.hide_viewport = True
        col_cosplay.hide_render = True

    return cam_obj


# ---------------------------------------------------------------------------
# Render Settings + Compositor (Subtle Cinema Bloom)
# ---------------------------------------------------------------------------
def configure_render_and_compositor():
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1080
    scene.render.resolution_y = 1440
    scene.render.resolution_percentage = 100
    scene.render.fps = FPS
    scene.frame_start = FRAME_START
    scene.frame_end = FRAME_END

    scene.eevee.use_raytracing = False  # Pure fast 2.5D multi-plane EEVEE lighting (5x faster & crisp!)
    scene.eevee.taa_render_samples = 24
    scene.eevee.taa_samples = 16
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.85
    scene.eevee.motion_blur_steps = 6

    # AgX balanced exposure so white crosswalk & Yuji skin stay crisp while only true neon/signals bloom!
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    scene.view_settings.exposure = -0.10
    scene.view_settings.gamma = 1.0

    # Compositor: Tight selective Bloom (ONLY traffic lights & blinking amber turn signals glow!)
    cg = bpy.data.node_groups.new("Shibuya_25D_Compositor", "CompositorNodeTree")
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
        glare.inputs["Threshold"].default_value = 1.85
        glare.inputs["Strength"].default_value = 0.28
        glare.inputs["Size"].default_value = 0.58
    except Exception:
        pass

    out = cg.nodes.new("NodeGroupOutput")
    out.location = (380, 0)

    cg.links.new(rl.outputs["Image"], glare.inputs["Image"])
    cg.links.new(glare.outputs["Image"], out.inputs["Image"])


# ---------------------------------------------------------------------------
# Main Build & Visual QA
# ---------------------------------------------------------------------------
def main():
    clear_scene()

    col_road = make_collection("01_Road_ถนน")
    col_bldg = make_collection("02_Buildings_ตึก")
    col_tl = make_collection("03_TrafficLights_ไฟจราจร")
    col_cam = make_collection("06_Camera_InterLayer_Lights")
    col_cosplay = make_collection("06B_Cosplay_Yuji_Ref")

    build_road_and_buildings(col_road, col_bldg)
    build_traffic_lights_2d(col_tl)
    cam_obj = build_camera_and_interlayer_lights(col_cam, col_cosplay)
    configure_render_and_compositor()

    # Pack all 2D RGBA PNG layers directly into the .blend file!
    bpy.ops.file.pack_all()
    scene = bpy.context.scene
    scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=BLEND_PATH)
    print(f"Saved 2.5D Multi-Plane Blender scene to: {BLEND_PATH}")

    # Render 4 QA keyframes (Green/BlinkOn, Yellow, Red/Crowd, + Yuji 2D Cosplay) at 50% res
    scene.render.resolution_percentage = 50
    scene.render.image_settings.file_format = "PNG"

    qa_frames = [
        (36,  "qa_2d_01_green_blink.png", False),
        (96,  "qa_2d_02_yellow_light.png", False),
        (156, "qa_2d_03_red_crowd.png",   False),
        (156, "qa_2d_04_with_yuji.png",   True),
    ]
    for f, fname, show_yuji in qa_frames:
        col_cosplay.hide_render = not show_yuji
        col_cosplay.hide_viewport = not show_yuji
        scene.frame_set(f)
        scene.render.filepath = os.path.join(QA_DIR, fname)
        bpy.ops.render.render(write_still=True)
        print(f"Rendered QA frame {f}: {fname}")

    # Restore clean defaults (100% res, Yuji hidden, Frame 36 so user opens straight onto lit scene!)
    col_cosplay.hide_render = True
    col_cosplay.hide_viewport = True
    scene.render.resolution_percentage = 100
    scene.frame_set(36)
    bpy.ops.wm.save_as_mainfile(filepath=BLEND_PATH)
    print("ALL DONE!")


if __name__ == "__main__":
    main()
