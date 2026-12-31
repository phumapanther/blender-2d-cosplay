r"""
Prepare crisp, despill-cleaned 2D RGBA layers from:
  - Original Yuji Shibuya BG (foreground pixel graft)
  - L1_clean_shibuya_cracked (clean road + cracked buildings)
  - L2_cars_sprites (White Shibuya Taxi + Silver Sedan)
  - L3_traffic_and_crowd_sprites (Japanese Traffic Light + 2 Pedestrians + Cyclist)

Outputs separated RGBA PNG planes + road roughness map + glow/shadow decals into:
  C:\Users\watch\blender_shibuya_2d_cosplay\layers_2d\
"""
import os
import math
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

OUT_DIR = r"C:\Users\watch\blender_shibuya_2d_cosplay\layers_2d"
QA_DIR = r"C:\Users\watch\blender_shibuya_2d_cosplay\qa"
os.makedirs(OUT_DIR, exist_ok=True)
os.makedirs(QA_DIR, exist_ok=True)

ORIG_BG = r"C:\Users\watch\Downloads\content\fb_photo_1014480564595215\พื้นหลังยูจิ.png"
L1_CLEAN = r"C:\Users\watch\.gemini\antigravity-cli\brain\2a965a14-e0c5-4833-9b7c-53d8161156cc\l1_clean_shibuya_cracked_1798424551558.jpg"
L2_CARS = r"C:\Users\watch\.gemini\antigravity-cli\brain\2a965a14-e0c5-4833-9b7c-53d8161156cc\l2_cars_sprites_1798424555106.jpg"
L3_TC = r"C:\Users\watch\.gemini\antigravity-cli\brain\2a965a14-e0c5-4833-9b7c-53d8161156cc\l3_traffic_and_crowd_sprites_1798424546421.jpg"


def load_rgb(path):
    return np.array(Image.open(path).convert("RGB"))


def save_rgba(arr, path):
    Image.fromarray(arr.astype(np.uint8), "RGBA").save(path)


def save_rgb(arr, path):
    Image.fromarray(arr.astype(np.uint8), "RGB").save(path)


def chroma_key_green_to_rgba(rgb_crop):
    """
    Studio-grade chroma green (#00FF00) matting + spill suppression.
    Zero green halo on dark jackets, bicycle spokes, glass windshields, or metal poles!
    """
    r = rgb_crop[:, :, 0].astype(np.float32)
    g = rgb_crop[:, :, 1].astype(np.float32)
    b = rgb_crop[:, :, 2].astype(np.float32)

    # Greenness excess over max(R, B)
    rb_max = np.maximum(r, b)
    g_excess = g - rb_max

    # Soft alpha matte: pure green has g_excess > ~100, foreground has g_excess < 18
    alpha = 1.0 - np.clip((g_excess - 16.0) / 56.0, 0.0, 1.0)

    # Protect very dark pixels from false keying
    luma = 0.299 * r + 0.587 * g + 0.114 * b
    alpha = np.where((luma < 28.0) & (g < 55.0), 1.0, alpha)

    # Clean up tiny isolated specks via morphological opening on binary mask
    bin_mask = (alpha > 0.15).astype(np.uint8)
    num_lbl, labels, stats, _ = cv2.connectedComponentsWithStats(bin_mask, connectivity=8)
    keep = np.zeros_like(bin_mask)
    for lbl in range(1, num_lbl):
        if stats[lbl, cv2.CC_STAT_AREA] >= 45:
            keep[labels == lbl] = 1
    alpha *= keep.astype(np.float32)

    # Slight feather & anti-alias edge
    alpha_u8 = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)
    # Erode 1px lightly only where very faint edge exists, then smooth
    edge_soft = cv2.GaussianBlur(alpha_u8, (3, 3), 0.65).astype(np.float32) / 255.0
    alpha = np.where(alpha < 0.98, np.minimum(alpha, edge_soft), alpha)

    # Despill: clamp green channel cleanly so zero green rim survives!
    despill_limit = 0.52 * r + 0.48 * b + 6.0
    spill_amt = np.maximum(0.0, g - despill_limit)
    # Apply strong despill everywhere g exceeds rb average (safe since cars/poles/coats aren't bright green)
    g_clean = np.minimum(g, despill_limit)
    # Slightly darken fringe pixels that had heavy green spill
    r_clean = np.clip(r - spill_amt * 0.08, 0, 255)
    b_clean = np.clip(b - spill_amt * 0.04, 0, 255)

    rgba = np.stack([r_clean, g_clean, b_clean, np.clip(alpha * 255.0, 0, 255)], axis=-1).astype(np.uint8)

    # Tight crop to non-transparent bounding box with 12px margin
    ys, xs = np.where(rgba[:, :, 3] > 10)
    if len(xs) == 0:
        return rgba
    pad = 14
    y0 = max(0, int(ys.min()) - pad)
    y1 = min(rgba.shape[0], int(ys.max()) + pad + 1)
    x0 = max(0, int(xs.min()) - pad)
    x1 = min(rgba.shape[1], int(xs.max()) + pad + 1)
    return rgba[y0:y1, x0:x1]


def make_motion_blurred_sprite(rgba, angle_deg=0.0, length=24, dof_sigma=1.6, alpha_scale=0.88):
    """Create realistic DSLR horizontal/angled directional motion blur + slight DoF blur on RGBA sprite!"""
    pad = length + 16
    H, W = rgba.shape[:2]
    padded = np.zeros((H + pad * 2, W + pad * 2, 4), dtype=np.float32)
    padded[pad:pad + H, pad:pad + W] = rgba.astype(np.float32)

    # Premultiply RGB by alpha BEFORE filtering (prevents black fringe!)
    a = padded[:, :, 3:4] / 255.0
    pm = np.concatenate([padded[:, :, :3] * a, padded[:, :, 3:4]], axis=-1)

    # Build directional motion blur kernel
    ksize = length if length % 2 == 1 else length + 1
    kernel = np.zeros((ksize, ksize), dtype=np.float32)
    cx = ksize // 2
    rad = math.radians(angle_deg)
    for i in range(ksize):
        d = i - cx
        kx = int(round(cx + math.cos(rad) * d))
        ky = int(round(cx + math.sin(rad) * d))
        if 0 <= kx < ksize and 0 <= ky < ksize:
            # Slight center weighting so core figure still reads cleanly while trails smear!
            w = 1.0 - 0.35 * (abs(d) / max(1, cx))
            kernel[ky, kx] += w
    kernel /= max(1e-6, kernel.sum())

    blurred = cv2.filter2D(pm, -1, kernel, borderType=cv2.BORDER_CONSTANT)
    if dof_sigma > 0:
        blurred = cv2.GaussianBlur(blurred, (0, 0), dof_sigma)

    # Un-premultiply cleanly
    ba = np.clip(blurred[:, :, 3:4] / 255.0, 0.0, 1.0)
    rgb = np.where(ba > 1e-4, np.clip(blurred[:, :, :3] / np.maximum(ba, 1e-4), 0, 255), 0.0)
    out_a = np.clip(ba * 255.0 * alpha_scale, 0, 255)
    return np.concatenate([rgb, out_a], axis=-1).astype(np.uint8)


def prepare_background_planes():
    """
    ECC-align L1_clean_shibuya_cracked onto original Yuji BG, graft bottom foreground crosswalk,
    and slice into separated 2D RGBA depth layers:
      1. bg_base_full.png           (complete clean Shibuya base plate + cracks)
      2. bg_building_left.png       (left storefront + pink neon sign + cracks, RGBA)
      3. bg_building_right.png      (right storefront + red/blue signs + cracked pillar, RGBA)
      4. bg_road_foreground.png     (wet cracked crosswalk + road plane, RGBA)
      5. bg_road_roughness.png      (wet puddle roughness map so Blender lights reflect on wet spots!)
    """
    W, H = 1440, 1920  # crisp 3:4 portrait matching Yuji Cosplay!
    orig = np.array(Image.open(ORIG_BG).convert("RGB").resize((W, H), Image.LANCZOS))
    clean = np.array(Image.open(L1_CLEAN).convert("RGB").resize((W, H), Image.LANCZOS))

    # ECC affine alignment (clean -> orig) on lower 55% foreground crosswalk
    g_orig = cv2.cvtColor(orig, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
    g_clean = cv2.cvtColor(clean, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
    mask = np.zeros((H, W), dtype=np.uint8)
    mask[int(H * 0.42):, :] = 255
    warp = np.eye(2, 3, dtype=np.float32)
    try:
        cc, warp = cv2.findTransformECC(
            g_orig, g_clean, warp, cv2.MOTION_AFFINE,
            (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 120, 1e-5),
            mask, 5,
        )
        aligned_clean = cv2.warpAffine(clean, warp, (W, H), flags=cv2.INTER_CUBIC + cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
        print(f"ECC align clean->orig cc={cc:.4f}")
    except Exception as e:
        print(f"ECC fallback (using direct clean): {e}")
        aligned_clean = clean

    # Graft untouched original foreground wet crosswalk (y > 42% smooth transition)
    y_grid = np.linspace(0.0, 1.0, H)[:, None]
    graft_w = np.clip((y_grid - 0.36) / 0.10, 0.0, 1.0)
    base_full = np.clip(aligned_clean * (1.0 - graft_w[:, :, None]) + orig * graft_w[:, :, None], 0, 255).astype(np.uint8)
    save_rgb(base_full, os.path.join(OUT_DIR, "bg_base_full.png"))

    # --- Slice 1: Left Cracked Building Layer (top-left storefront + pink neon sign) ---
    mask_l = Image.new("L", (W, H), 0)
    dl = ImageDraw.Draw(mask_l)
    # Polygon tracing left building wall down to sidewalk edge (matching L1 geometry!)
    dl.polygon([
        (0, 0),
        (int(W * 0.34), 0),
        (int(W * 0.31), int(H * 0.135)),
        (int(W * 0.17), int(H * 0.165)),
        (0, int(H * 0.175)),
    ], fill=255)
    mask_l = mask_l.filter(ImageFilter.GaussianBlur(radius=4))
    bldg_l = np.dstack([base_full, np.array(mask_l)])
    save_rgba(bldg_l, os.path.join(OUT_DIR, "bg_building_left.png"))

    # --- Slice 2: Right Cracked Building Layer (top-right blue/red signs + cracked concrete pillar) ---
    mask_r = Image.new("L", (W, H), 0)
    dr = ImageDraw.Draw(mask_r)
    dr.polygon([
        (int(W * 0.59), 0),
        (W, 0),
        (W, int(H * 0.275)),
        (int(W * 0.87), int(H * 0.225)),
        (int(W * 0.74), int(H * 0.175)),
        (int(W * 0.65), int(H * 0.145)),
        (int(W * 0.60), int(H * 0.105)),
    ], fill=255)
    mask_r = mask_r.filter(ImageFilter.GaussianBlur(radius=4))
    bldg_r = np.dstack([base_full, np.array(mask_r)])
    save_rgba(bldg_r, os.path.join(OUT_DIR, "bg_building_right.png"))

    # --- Slice 3: Road & Wet Cracked Crosswalk Layer (from mid-intersection down to bottom) ---
    mask_road = Image.new("L", (W, H), 0)
    droad = ImageDraw.Draw(mask_road)
    droad.polygon([
        (0, int(H * 0.155)),
        (int(W * 0.25), int(H * 0.140)),
        (int(W * 0.33), int(H * 0.085)),
        (int(W * 0.57), int(H * 0.085)),
        (int(W * 0.63), int(H * 0.155)),
        (int(W * 0.78), int(H * 0.195)),
        (W, int(H * 0.260)),
        (W, H),
        (0, H),
    ], fill=255)
    mask_road = mask_road.filter(ImageFilter.GaussianBlur(radius=6))
    road_rgba = np.dstack([base_full, np.array(mask_road)])
    save_rgba(road_rgba, os.path.join(OUT_DIR, "bg_road_foreground.png"))

    # --- Road Wetness / Roughness Map (bright neon puddles = low roughness, dry white paint/asphalt = rougher) ---
    hsv = cv2.cvtColor(base_full, cv2.COLOR_RGB2HSV).astype(np.float32)
    val = hsv[:, :, 2] / 255.0
    sat = hsv[:, :, 1] / 255.0
    # Wet dark sheen areas get lower roughness (0.18..0.48) so Blender 3D lights reflect softly on puddles!
    rough = np.clip(0.56 - sat * 0.28 - np.where((val > 0.18) & (val < 0.72), 0.14, 0.0), 0.16, 0.68)
    rough_u8 = (rough * 255.0).astype(np.uint8)
    rough_u8 = cv2.GaussianBlur(rough_u8, (9, 9), 2.5)
    Image.fromarray(rough_u8, "L").save(os.path.join(OUT_DIR, "bg_road_roughness.png"))
    print("Saved separated Shibuya background 2D RGBA planes.")


def prepare_sprites():
    # --- Cars from L2 ---
    l2 = load_rgb(L2_CARS)
    H2, W2 = l2.shape[:2]
    car_taxi = chroma_key_green_to_rgba(l2[:H2 // 2, :])
    car_sedan = chroma_key_green_to_rgba(l2[H2 // 2:, :])
    save_rgba(car_taxi, os.path.join(OUT_DIR, "car_white_taxi.png"))
    save_rgba(car_sedan, os.path.join(OUT_DIR, "car_silver_sedan.png"))

    # --- Traffic light & Pedestrians/Cyclist from L3 ---
    l3 = load_rgb(L3_TC)
    H3, W3 = l3.shape[:2]
    tl_rgba = chroma_key_green_to_rgba(l3[:H3 // 2, :W3 // 2])
    ped1_rgba = chroma_key_green_to_rgba(l3[:H3 // 2, W3 // 2:])
    ped2_rgba = chroma_key_green_to_rgba(l3[H3 // 2:, :W3 // 2])
    cyc_rgba = chroma_key_green_to_rgba(l3[H3 // 2:, W3 // 2:])

    save_rgba(tl_rgba, os.path.join(OUT_DIR, "traffic_light_pole.png"))
    save_rgba(ped1_rgba, os.path.join(OUT_DIR, "ped_walker_dark.png"))
    save_rgba(ped2_rgba, os.path.join(OUT_DIR, "ped_walker_bag.png"))
    save_rgba(cyc_rgba, os.path.join(OUT_DIR, "ped_cyclist.png"))

    # Motion-blurred versions for cinematic long-exposure night walkers ("คนเดินผ่านไปมาแบบเบลอๆ")!
    save_rgba(make_motion_blurred_sprite(ped1_rgba, angle_deg=-8, length=26, dof_sigma=2.0, alpha_scale=0.84),
              os.path.join(OUT_DIR, "ped_walker_dark_blur.png"))
    save_rgba(make_motion_blurred_sprite(ped2_rgba, angle_deg=12, length=28, dof_sigma=2.0, alpha_scale=0.84),
              os.path.join(OUT_DIR, "ped_walker_bag_blur.png"))
    save_rgba(make_motion_blurred_sprite(cyc_rgba, angle_deg=18, length=34, dof_sigma=2.2, alpha_scale=0.86),
              os.path.join(OUT_DIR, "ped_cyclist_blur.png"))

    # --- Soft Radial Glow & Ground Contact Shadow Decals ---
    S = 256
    yy, xx = np.mgrid[-1:1:complex(0, S), -1:1:complex(0, S)]
    rr = np.sqrt(xx * xx + yy * yy)

    # Smooth exponential glow (for traffic light lenses, blinking amber turn signals, wet road reflections)
    glow = np.clip(np.exp(-rr * rr * 5.5), 0.0, 1.0)
    glow_rgba = np.zeros((S, S, 4), dtype=np.uint8)
    glow_rgba[:, :, :3] = 255
    glow_rgba[:, :, 3] = (glow * 255.0).astype(np.uint8)
    save_rgba(glow_rgba, os.path.join(OUT_DIR, "glow_radial_soft.png"))

    # Soft elliptical contact shadow under cars & pedestrians
    rr_sh = np.sqrt((xx * 1.05) ** 2 + (yy * 1.65) ** 2)
    sh = np.clip(np.exp(-rr_sh * rr_sh * 3.8), 0.0, 1.0) * 0.78
    sh_rgba = np.zeros((S, S, 4), dtype=np.uint8)
    sh_rgba[:, :, :3] = 6
    sh_rgba[:, :, 3] = (sh * 255.0).astype(np.uint8)
    save_rgba(sh_rgba, os.path.join(OUT_DIR, "contact_shadow_soft.png"))

    # --- Save QA Sprite Check Sheet on dark night checkerboard ---
    items = [
        ("White Taxi", car_taxi),
        ("Silver Sedan", car_sedan),
        ("Traffic Light", tl_rgba),
        ("Walker Dark (Blur)", np.array(Image.open(os.path.join(OUT_DIR, "ped_walker_dark_blur.png")))),
        ("Walker Bag (Blur)", np.array(Image.open(os.path.join(OUT_DIR, "ped_walker_bag_blur.png")))),
        ("Cyclist (Blur)", np.array(Image.open(os.path.join(OUT_DIR, "ped_cyclist_blur.png")))),
    ]
    tw, th = 360, 320
    sheet = Image.new("RGB", (tw * 3, th * 2), (24, 26, 34))
    draw = ImageDraw.Draw(sheet)
    for idx, (lbl, arr) in enumerate(items):
        c, r = idx % 3, idx // 3
        im = Image.fromarray(arr, "RGBA")
        im.thumbnail((tw - 24, th - 40), Image.LANCZOS)
        x0 = c * tw + (tw - im.width) // 2
        y0 = r * th + 28 + (th - 40 - im.height) // 2
        sheet.paste(im, (x0, y0), im)
        draw.text((c * tw + 10, r * th + 6), f"{lbl} ({arr.shape[1]}x{arr.shape[0]})", fill=(255, 220, 120))
    sheet.save(os.path.join(QA_DIR, "qa_2d_sprites_cutout.png"))
    print("Saved all RGBA 2D sprites + QA cutout sheet.")


if __name__ == "__main__":
    prepare_background_planes()
    prepare_sprites()
