"""
Generate stylized 2D-anime Shibuya textures for Blender 5.3 scene:
1. Wet cracked Shibuya road + diagonal crosswalk + impact cracks (Albedo, Roughness, Bump)
2. Japanese neon signs matching Yuji Shibuya reference (Hot-Pink left, Blue right, Crimson billboard, Warm shopfronts)
3. Concrete building facade with 2D-anime cracks & Shibuya windows (Albedo + Bump/Crack mask)
"""
import os
import math
import random
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

OUT_DIR = r"C:\Users\watch\blender_shibuya_2d_cosplay\textures"
os.makedirs(OUT_DIR, exist_ok=True)

JP_FONT_BOLD = r"C:\Windows\Fonts\YuGothB.ttc"
JP_FONT_FALLBACK = r"C:\Windows\Fonts\msgothic.ttc"


def load_jp_font(size):
    for p in (JP_FONT_BOLD, JP_FONT_FALLBACK):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def draw_jagged_crack(draw, pts, width=4, color=(15, 16, 20, 255), branches=True, rng=None):
    if rng is None:
        rng = random.Random(42)
    for i in range(len(pts) - 1):
        x0, y0 = pts[i]
        x1, y1 = pts[i + 1]
        steps = max(4, int(math.hypot(x1 - x0, y1 - y0) / 18))
        seg = [(x0, y0)]
        for s in range(1, steps):
            t = s / steps
            jx = rng.uniform(-7, 7)
            jy = rng.uniform(-7, 7)
            seg.append((x0 + (x1 - x0) * t + jx, y0 + (y1 - y0) * t + jy))
        seg.append((x1, y1))
        w_here = max(1, int(width * (1.0 - 0.55 * (i / max(1, len(pts) - 1)))))
        draw.line(seg, fill=color, width=w_here, joint="curve")
        if branches and rng.random() < 0.72:
            mid = seg[len(seg) // 2]
            ang = math.atan2(y1 - y0, x1 - x0) + rng.choice([-1, 1]) * rng.uniform(0.45, 1.15)
            blen = rng.uniform(35, 110)
            bx = mid[0] + math.cos(ang) * blen
            by = mid[1] + math.sin(ang) * blen
            bmid = ((mid[0] + bx) / 2 + rng.uniform(-10, 10), (mid[1] + by) / 2 + rng.uniform(-10, 10))
            draw.line([mid, bmid, (bx, by)], fill=color, width=max(1, w_here - 2))


def make_road_textures():
    """Generate 2048x2048 wet Shibuya intersection road: Albedo, Roughness, Bump."""
    W, H = 2048, 2048
    rng = random.Random(108)
    np_rng = np.random.default_rng(108)

    # Base stylized dark cool-slate asphalt with painterly noise
    noise = np_rng.normal(0, 1, (H // 2, W // 2)).astype(np.float32)
    noise_img = Image.fromarray(np.clip(128 + noise * 28, 0, 255).astype(np.uint8)).resize((W, H), Image.BILINEAR)
    n_arr = (np.array(noise_img, dtype=np.float32) - 128.0) / 128.0

    # Fine gravel grain
    grain = np_rng.normal(0, 1, (H, W)).astype(np.float32) * 10.0

    base_r = np.clip(54 + n_arr * 18 + grain * 1.4, 26, 98)
    base_g = np.clip(58 + n_arr * 19 + grain * 1.4, 30, 104)
    base_b = np.clip(66 + n_arr * 21 + grain * 1.4, 36, 116)
    road_rgb = np.stack([base_r, base_g, base_b], axis=-1).astype(np.uint8)
    albedo = Image.fromarray(road_rgb, "RGB")
    draw = ImageDraw.Draw(albedo, "RGBA")

    # Puddle mask (0 = glossy wet mirror, 255 = rougher damp asphalt)
    puddle_low = np_rng.uniform(0, 1, (64, 64)).astype(np.float32)
    puddle_img = Image.fromarray((puddle_low * 255).astype(np.uint8)).resize((W, H), Image.BICUBIC)
    puddle_img = puddle_img.filter(ImageFilter.GaussianBlur(radius=38))
    p_arr = np.array(puddle_img, dtype=np.float32) / 255.0
    # Make center intersection wetter (realistic wet asphalt roughness 0.14..0.52)
    rough_arr = np.clip(0.14 + (p_arr ** 1.1) * 0.38 + (n_arr * 0.05), 0.12, 0.56)

    # Bump map (128 = neutral, darker = recessed cracks)
    bump = Image.new("L", (W, H), 128)
    bdraw = ImageDraw.Draw(bump)

    # UV mapping note:
    # Plane X in [-14, 14] -> U in [0, 1]
    # Plane Y in [-6, 50]  -> V in [0, 1] (top of image is Y=50, bottom of image is Y=-6)
    def world_to_px(wx, wy):
        u = (wx + 14.0) / 28.0
        v = 1.0 - (wy + 6.0) / 56.0
        return int(u * W), int(v * H)

    # Sidewalk gutters (slightly lighter grey along X = ±7.8)
    for sx in (-7.8, 7.8):
        x0, _ = world_to_px(sx - 0.35, 0)
        x1, _ = world_to_px(sx + 0.35, 0)
        draw.rectangle([x0, 0, x1, H], fill=(44, 48, 56, 180))

    # Helper to draw weathered painted road stripes
    def paint_stripe_poly(poly_world, alpha=215):
        pts = [world_to_px(x, y) for x, y in poly_world]
        draw.polygon(pts, fill=(214, 218, 224, alpha))
        bdraw.polygon(pts, fill=132)

    # 1. Foreground main crosswalk (Y from 0.2 to 5.2, X from -7.2 to 7.2)
    for i in range(9):
        cx = -6.4 + i * 1.6
        paint_stripe_poly([
            (cx - 0.42, 0.2), (cx + 0.42, 0.2),
            (cx + 0.42, 5.2), (cx - 0.42, 5.2)
        ], alpha=232)

    # Foreground stop line + turn arrow (matching Yuji foreground white road paint!)
    paint_stripe_poly([(-7.2, -1.3), (7.2, -1.3), (7.2, -0.55), (-7.2, -0.55)], alpha=220)
    # Left-side diagonal crosswalk stripes near foreground-left
    for i in range(5):
        cy = 6.2 + i * 1.45
        paint_stripe_poly([
            (-12.5, cy - 0.36), (-7.8, cy - 0.36),
            (-7.8, cy + 0.36), (-12.5, cy + 0.36)
        ], alpha=215)

    # 2. Far Shibuya intersection crosswalk (Y from 16.0 to 20.5)
    for i in range(9):
        cx = -6.4 + i * 1.6
        paint_stripe_poly([
            (cx - 0.40, 16.0), (cx + 0.40, 16.0),
            (cx + 0.40, 20.5), (cx - 0.40, 20.5)
        ], alpha=225)

    # Left cross-street crosswalk (X from -13 to -7.8, Y from 10 to 15.5)
    for i in range(6):
        cy = 10.2 + i * 1.15
        paint_stripe_poly([
            (-13.2, cy - 0.28), (-7.8, cy - 0.28),
            (-7.8, cy + 0.28), (-13.2, cy + 0.28)
        ], alpha=215)

    # Right cross-street crosswalk (X from 7.8 to 13.2)
    for i in range(6):
        cy = 10.2 + i * 1.15
        paint_stripe_poly([
            (7.8, cy - 0.28), (13.2, cy - 0.28),
            (13.2, cy + 0.28), (7.8, cy + 0.28)
        ], alpha=215)

    # Center lane dashed lines going deep into Shibuya (Y = 22 to 48)
    for y in range(22, 48, 3):
        paint_stripe_poly([(-0.14, y), (0.14, y), (0.14, y + 1.6), (-0.14, y + 1.6)], alpha=200)

    # Foreground right arrow paint (just like the angled arrow on bottom-right of Yuji BG!)
    paint_stripe_poly([(1.2, -4.8), (2.4, -4.8), (2.4, -1.8), (1.2, -1.8)], alpha=225)
    paint_stripe_poly([(0.1, -2.1), (3.5, -2.1), (1.8, -0.7)], alpha=225)

    # 3. Impact Cracks & Fractured Crosswalk (Yuji Black Flash / Shibuya Battle Damage!)
    # Primary impact center near (2.6, 1.8) + secondary crack near (-1.2, 3.0)
    impact_centers = [world_to_px(2.4, 2.2), world_to_px(-0.8, 0.2), world_to_px(1.5, -2.2)]
    for ic_idx, (cx, cy) in enumerate(impact_centers):
        num_rays = 11 if ic_idx == 0 else 7
        # Dark rubble crater center (more natural broken asphalt patch, less huge solid circle)
        if ic_idx == 0:
            draw.ellipse([cx - 34, cy - 26, cx + 34, cy + 26], fill=(22, 24, 29, 220))
            bdraw.ellipse([cx - 34, cy - 26, cx + 34, cy + 26], fill=55)
            for _ in range(34):
                rx = cx + rng.randint(-110, 110)
                ry = cy + rng.randint(-85, 85)
                rs = rng.randint(4, 13)
                c = rng.randint(36, 78)
                draw.ellipse([rx - rs, ry - rs, rx + rs, ry + rs], fill=(c, c + 3, c + 6, 215))
                bdraw.ellipse([rx - rs, ry - rs, rx + rs, ry + rs], fill=175)

        for r in range(num_rays):
            ang = (2 * math.pi * r / num_rays) + rng.uniform(-0.22, 0.22)
            length = rng.uniform(120, 310) if ic_idx == 0 else rng.uniform(95, 225)
            pts = [(cx, cy)]
            for step in range(1, 5):
                frac = step / 4.0
                a_j = ang + rng.uniform(-0.18, 0.18)
                pts.append((cx + math.cos(a_j) * length * frac, cy + math.sin(a_j) * length * frac))
            draw_jagged_crack(draw, pts, width=6 if ic_idx == 0 else 4, color=(16, 18, 22, 245), branches=True, rng=rng)
            draw_jagged_crack(bdraw, pts, width=7 if ic_idx == 0 else 5, color=55, branches=True, rng=rng)

    # Extra wet puddle darkening in the intersection
    albedo_arr = np.array(albedo, dtype=np.float32)
    wet_factor = 0.72 + 0.28 * (rough_arr / 0.58)
    albedo_arr *= wet_factor[:, :, None]
    albedo = Image.fromarray(np.clip(albedo_arr, 0, 255).astype(np.uint8), "RGB")

    rough_img = Image.fromarray(np.clip(rough_arr * 255, 0, 255).astype(np.uint8), "L")
    bump = bump.filter(ImageFilter.GaussianBlur(radius=1.0))

    albedo.save(os.path.join(OUT_DIR, "road_albedo.png"))
    rough_img.save(os.path.join(OUT_DIR, "road_roughness.png"))
    bump.save(os.path.join(OUT_DIR, "road_bump.png"))
    print("Saved road textures.")


def make_neon_sign(filename, bg_rgb, border_rgb, text_lines, vertical=True, size=(512, 1024), accent_bar=None):
    W, H = size
    img = Image.new("RGB", (W, H), bg_rgb)
    draw = ImageDraw.Draw(img)

    # Subtle vertical gradient
    arr = np.array(img, dtype=np.float32)
    grad = np.linspace(1.12, 0.85, H)[:, None, None]
    arr = np.clip(arr * grad, 0, 255).astype(np.uint8)
    img = Image.fromarray(arr)
    draw = ImageDraw.Draw(img)

    # Outer glowing frame
    pad = 22
    draw.rectangle([pad, pad, W - pad, H - pad], outline=border_rgb, width=14)
    if accent_bar:
        draw.rectangle([pad + 14, pad + 14, W - pad - 14, pad + 120], fill=accent_bar)

    if vertical:
        font = load_jp_font(int(W * 0.52))
        chars = list("".join(text_lines))
        n = max(1, len(chars))
        top_y = pad + (135 if accent_bar else 40)
        avail_h = H - top_y - pad - 30
        step_y = avail_h / n
        for idx, ch in enumerate(chars):
            bbox = draw.textbbox((0, 0), ch, font=font)
            cw = bbox[2] - bbox[0]
            ch_h = bbox[3] - bbox[1]
            tx = (W - cw) // 2 - bbox[0]
            ty = int(top_y + idx * step_y + (step_y - ch_h) / 2 - bbox[1])
            # Dark anime ink stroke + crisp white neon text
            draw.text((tx, ty), ch, font=font, fill=(255, 255, 255), stroke_width=8, stroke_fill=(20, 12, 24))
    else:
        n = len(text_lines)
        step_y = (H - 80) / max(1, n)
        for idx, line in enumerate(text_lines):
            font = load_jp_font(int(min(H / (n * 1.45), W / max(2, len(line) * 0.85))))
            bbox = draw.textbbox((0, 0), line, font=font)
            cw = bbox[2] - bbox[0]
            ch_h = bbox[3] - bbox[1]
            tx = (W - cw) // 2 - bbox[0]
            ty = int(40 + idx * step_y + (step_y - ch_h) / 2 - bbox[1])
            draw.text((tx, ty), line, font=font, fill=(255, 252, 248), stroke_width=7, stroke_fill=(22, 10, 14))

    img.save(os.path.join(OUT_DIR, filename))


def make_building_facade_textures():
    """Stylized 2D-anime Tokyo concrete facade with windows + prominent Shibuya battle cracks!"""
    W, H = 1024, 1536
    rng = random.Random(77)

    # Base cool-grey concrete with anime ink panel lines
    img = Image.new("RGB", (W, H), (62, 66, 76))
    draw = ImageDraw.Draw(img, "RGBA")
    bump = Image.new("L", (W, H), 140)
    bdraw = ImageDraw.Draw(bump)
    emit = Image.new("RGB", (W, H), (0, 0, 0))
    edraw = ImageDraw.Draw(emit)

    # Subtle architectural tile grid
    for y in range(0, H, 64):
        draw.line([(0, y), (W, y)], fill=(42, 46, 54, 190), width=3)
        bdraw.line([(0, y), (W, y)], fill=105, width=3)
    for x in range(0, W, 128):
        draw.line([(x, 0), (x, H)], fill=(45, 49, 58, 150), width=2)

    # Concrete floor ledges
    for floor in range(1, 6):
        ly = H - floor * 260
        draw.rectangle([0, ly - 16, W, ly + 12], fill=(46, 50, 58, 255))
        draw.line([(0, ly - 16), (W, ly - 16)], fill=(95, 102, 114, 255), width=3)
        bdraw.rectangle([0, ly - 16, W, ly + 12], fill=190)

    # Windows (fewer bright upper windows -> moody anime Tokyo night + concrete space for visible cracks!)
    for floor in range(5):
        wy_top = H - (floor + 1) * 260 + 52
        wy_bot = wy_top + 135
        for col in range(4):
            wx0 = 72 + col * 240
            wx1 = wx0 + 152
            # Window frame
            draw.rectangle([wx0 - 8, wy_top - 8, wx1 + 8, wy_bot + 8], fill=(22, 25, 32, 255))
            bdraw.rectangle([wx0, wy_top, wx1, wy_bot], fill=75)
            is_ground = (floor == 0)
            is_lit = is_ground or (rng.random() < 0.28)
            if is_lit:
                win_col = (235, 198, 145) if is_ground else rng.choice([(220, 185, 130), (155, 198, 240), (225, 165, 140)])
                draw.rectangle([wx0, wy_top, wx1, wy_bot], fill=win_col + (255,))
                edraw.rectangle([wx0, wy_top, wx1, wy_bot], fill=tuple(int(c * 0.72) for c in win_col))
                draw.polygon([(wx0 + 14, wy_top), (wx0 + 48, wy_top), (wx0 + 14, wy_bot), (wx0, wy_bot)], fill=(255, 255, 255, 75))
            else:
                draw.rectangle([wx0, wy_top, wx1, wy_bot], fill=(24, 30, 44, 255))
                draw.polygon([(wx0 + 16, wy_top), (wx0 + 52, wy_top), (wx0 + 12, wy_bot), (wx0, wy_bot)], fill=(70, 92, 122, 65))
            mx = (wx0 + wx1) // 2
            draw.line([(mx, wy_top), (mx, wy_bot)], fill=(18, 20, 26, 255), width=6)
            edraw.line([(mx, wy_top), (mx, wy_bot)], fill=(0, 0, 0), width=6)

    # PROMINENT SHIBUYA BATTLE-DAMAGE CRACKS (รอยแตกร้าวบนตึก!)
    crack_origins = [(230, 820), (760, 560), (520, 1120)]
    for orig in crack_origins:
        ox, oy = orig
        # Chipped dark concrete patch at crack hub
        draw.ellipse([ox - 34, oy - 28, ox + 34, oy + 28], fill=(18, 19, 24, 240))
        bdraw.ellipse([ox - 34, oy - 28, ox + 34, oy + 28], fill=20)
        for r in range(8):
            ang = (2 * math.pi * r / 8) + rng.uniform(-0.28, 0.28)
            length = rng.uniform(160, 420)
            pts = [(ox, oy)]
            for s in range(1, 6):
                frac = s / 5.0
                a_j = ang + rng.uniform(-0.22, 0.22)
                pts.append((ox + math.cos(a_j) * length * frac, oy + math.sin(a_j) * length * frac))
            # Outer lighter chipped concrete rim
            draw_jagged_crack(draw, pts, width=15, color=(112, 116, 126, 200), branches=False, rng=rng)
            # Deep black anime ink fissure
            draw_jagged_crack(draw, pts, width=9, color=(10, 10, 14, 255), branches=True, rng=rng)
            draw_jagged_crack(bdraw, pts, width=12, color=12, branches=True, rng=rng)
            # Crack blocks light emission where it crosses windows
            draw_jagged_crack(edraw, pts, width=11, color=(0, 0, 0), branches=True, rng=rng)

    img.save(os.path.join(OUT_DIR, "building_cracked_albedo.png"))
    bump.filter(ImageFilter.GaussianBlur(radius=0.8)).save(os.path.join(OUT_DIR, "building_cracked_bump.png"))
    emit.save(os.path.join(OUT_DIR, "building_cracked_emit.png"))
    print("Saved cracked building facade textures.")


def make_all():
    make_road_textures()
    make_building_facade_textures()
    # Left hot-pink vertical sign (matches Yuji BG left!)
    make_neon_sign("sign_pink_left.png", (238, 28, 128), (255, 190, 225), ["渋谷", "カラ", "オケ"], vertical=True, size=(384, 1024))
    # Left pale-lavender/white shop billboard
    make_neon_sign("sign_white_left.png", (225, 208, 222), (255, 255, 255), ["SHIBUYA", "24H", "CAFE"], vertical=False, size=(768, 512))
    # Right vivid cyan-blue vertical sign (matches Yuji BG right!)
    make_neon_sign("sign_blue_right.png", (12, 138, 240), (185, 235, 255), ["信用", "東京", "ビル"], vertical=True, size=(384, 1024), accent_bar=(0, 88, 195))
    # Right crimson-red anime billboard (matches Yuji BG right!)
    make_neon_sign("sign_red_right.png", (195, 18, 32), (255, 165, 175), ["呪術", "渋谷事変", "LIVE"], vertical=False, size=(768, 640))
    # Distant warm yellow/orange Tokyo sign
    make_neon_sign("sign_yellow_far.png", (245, 188, 22), (255, 245, 190), ["深夜", "営業", "駅"], vertical=True, size=(320, 896))
    print("All textures generated in:", OUT_DIR)


if __name__ == "__main__":
    make_all()
