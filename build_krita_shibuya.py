r"""
Build cleanly separated, photorealistic Shibuya 2D RGBA layers AND package them into a
100% native Krita 5.3.5 layered document (.kra):
  C:\Users\watch\blender_shibuya_2d_cosplay\Shibuya_Yuji_Layered.kra

Layers (bottom -> top in Krita & back -> front in Blender):
  01_FarCity_Sky_เมืองไกล          (Full far Shibuya avenue & night sky base)
  02_Buildings_Left_ตึกซ้าย_มีรอยร้าว   (Left Shibuya storefront + pink neon + wall cracks, RGBA)
  03_Buildings_Right_ตึกขวา_มีรอยร้าว   (Right Shibuya storefront + blue/red signs + cracked pillar, RGBA)
  04_Road_Wet_Asphalt_ถนนเปียก      (Wet Shibuya asphalt + sidewalks + pink/cyan reflections, NO crosswalk, RGBA)
  05_Crosswalk_Cracked_ทางม้าลาย     (Crisp geometrically straight cracked white zebra crosswalk ONLY, RGBA)
  06_TrafficLights_Ref_เสาไฟจราจร     (Reference placement of Japanese traffic light poles, RGBA)
"""
import io
import os
import uuid
import zipfile
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

PROJECT_DIR = r"C:\Users\watch\blender_shibuya_2d_cosplay"
KRITA_LAYERS_DIR = os.path.join(PROJECT_DIR, "krita_layers")
QA_DIR = os.path.join(PROJECT_DIR, "qa")
OUT_KRA = os.path.join(PROJECT_DIR, "Shibuya_Yuji_Layered.kra")
REF_KRA = r"C:\Users\watch\PHUMAPANTHER\Krita_Padoru_Tiger\Chibi_Tiger_Padoru_Layered.kra"

IMG_MASTER = r"C:\Users\watch\.gemini\antigravity-cli\brain\2a965a14-e0c5-4833-9b7c-53d8161156cc\bg_base_fixed_crosswalk_v2_1798425770632.jpg"
IMG_NOCROSS = r"C:\Users\watch\.gemini\antigravity-cli\brain\2a965a14-e0c5-4833-9b7c-53d8161156cc\shibuya_no_crosswalk_v1_1798425851989.jpg"
TL_SPRITE = os.path.join(PROJECT_DIR, "layers_2d", "traffic_light_pole.png")

os.makedirs(KRITA_LAYERS_DIR, exist_ok=True)
os.makedirs(QA_DIR, exist_ok=True)

W, H = 1440, 1920  # Crisp 3:4 portrait matching Yuji Cosplay!


def ecc_align(ref_rgb, mov_rgb):
    g_ref = cv2.cvtColor(ref_rgb, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
    g_mov = cv2.cvtColor(mov_rgb, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
    # Focus alignment on buildings + curbs (top 35%) which are identical between both images!
    mask = np.zeros((H, W), dtype=np.uint8)
    mask[:int(H * 0.38), :] = 255
    warp = np.eye(2, 3, dtype=np.float32)
    try:
        cc, warp = cv2.findTransformECC(
            g_ref, g_mov, warp, cv2.MOTION_AFFINE,
            (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 150, 1e-5),
            mask, 5,
        )
        aligned = cv2.warpAffine(
            mov_rgb, warp, (W, H),
            flags=cv2.INTER_CUBIC + cv2.WARP_INVERSE_MAP,
            borderMode=cv2.BORDER_REPLICATE,
        )
        print(f"ECC align no_crosswalk -> master: cc={cc:.5f}")
        return aligned
    except Exception as e:
        print(f"ECC align fallback: {e}")
        return mov_rgb


def extract_clean_layers():
    master = np.array(Image.open(IMG_MASTER).convert("RGB").resize((W, H), Image.LANCZOS))
    nocross_raw = np.array(Image.open(IMG_NOCROSS).convert("RGB").resize((W, H), Image.LANCZOS))
    nocross = ecc_align(master, nocross_raw)

    # 1. Layer 01: Far City & Night Sky Base (full clean base from no-crosswalk so zero holes during parallax)
    layer_01 = np.dstack([nocross, np.full((H, W), 255, dtype=np.uint8)])

    # 2. Layer 02: Left Cracked Building (top-left storefront + hot-pink vertical sign + wall cracks)
    mask_l = Image.new("L", (W, H), 0)
    dl = ImageDraw.Draw(mask_l)
    dl.polygon([
        (0, 0),
        (int(W * 0.34), 0),
        (int(W * 0.31), int(H * 0.132)),
        (int(W * 0.165), int(H * 0.162)),
        (0, int(H * 0.172)),
    ], fill=255)
    mask_l = mask_l.filter(ImageFilter.GaussianBlur(radius=3))
    layer_02 = np.dstack([master, np.array(mask_l)])

    # 3. Layer 03: Right Cracked Building (top-right blue/red signs + warm shop + cracked pillar)
    mask_r = Image.new("L", (W, H), 0)
    dr = ImageDraw.Draw(mask_r)
    dr.polygon([
        (int(W * 0.59), 0),
        (W, 0),
        (W, int(H * 0.268)),
        (int(W * 0.87), int(H * 0.218)),
        (int(W * 0.74), int(H * 0.172)),
        (int(W * 0.65), int(H * 0.145)),
        (int(W * 0.60), int(H * 0.105)),
    ], fill=255)
    mask_r = mask_r.filter(ImageFilter.GaussianBlur(radius=3))
    layer_03 = np.dstack([master, np.array(mask_r)])

    # 4. Layer 04: Clean Wet Asphalt Road & Sidewalks (NO white zebra crosswalk stripes!)
    mask_road = Image.new("L", (W, H), 0)
    droad = ImageDraw.Draw(mask_road)
    droad.polygon([
        (0, int(H * 0.155)),
        (int(W * 0.25), int(H * 0.140)),
        (int(W * 0.33), int(H * 0.088)),
        (int(W * 0.57), int(H * 0.088)),
        (int(W * 0.63), int(H * 0.155)),
        (int(W * 0.78), int(H * 0.195)),
        (W, int(H * 0.252)),
        (W, H),
        (0, H),
    ], fill=255)
    mask_road = mask_road.filter(ImageFilter.GaussianBlur(radius=5))
    layer_04 = np.dstack([nocross, np.array(mask_road)])

    # 5. Layer 05: Crisp Separated White Crosswalk + Hairline Cracks ONLY (RGBA)!
    # Extracted cleanly from positive luminance difference (master - nocross) strictly inside the road crosswalk zones!
    m_f = master.astype(np.float32)
    n_f = nocross.astype(np.float32)
    m_luma = 0.299 * m_f[:, :, 0] + 0.587 * m_f[:, :, 1] + 0.114 * m_f[:, :, 2]
    n_luma = 0.299 * n_f[:, :, 0] + 0.587 * n_f[:, :, 1] + 0.114 * n_f[:, :, 2]
    pos_diff = m_luma - n_luma

    # Restrict strictly to the 2 real crosswalk zones (far horizontal crosswalk + foreground diagonal crosswalk)
    cw_zone = Image.new("L", (W, H), 0)
    dcw = ImageDraw.Draw(cw_zone)
    # Far horizontal crosswalk band
    dcw.polygon([
        (0, int(H * 0.165)),
        (int(W * 0.625), int(H * 0.165)),
        (int(W * 0.635), int(H * 0.245)),
        (0, int(H * 0.225)),
    ], fill=255)
    # Foreground diagonal zebra crosswalk zone
    dcw.polygon([
        (0, int(H * 0.56)),
        (W, int(H * 0.36)),
        (W, H),
        (0, H),
    ], fill=255)
    cw_zone_arr = np.array(cw_zone.filter(ImageFilter.GaussianBlur(radius=4)), dtype=np.float32) / 255.0

    # Build clean smooth alpha matte for white zebra stripes (preserves realistic dark cracks inside the stripes!)
    # Threshold pos_diff > 22..72 AND bright enough in master
    raw_cw = np.clip((pos_diff - 22.0) / 48.0, 0.0, 1.0) * cw_zone_arr
    # Also include hairline dark cracks strictly enclosed INSIDE the white zebra bars (via morphological closing on binary stripe mask!)
    bin_stripes = (raw_cw > 0.35).astype(np.uint8) * 255
    # Remove tiny gravel noise specs outside bars
    kernel_open = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    bin_clean = cv2.morphologyEx(bin_stripes, cv2.MORPH_OPEN, kernel_open)
    # Close hairline cracks strictly inside the white zebra paint bars so cracks come along with the stripe layer!
    kernel_close = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
    bin_closed = cv2.morphologyEx(bin_clean, cv2.MORPH_CLOSE, kernel_close)
    # Smooth anti-aliased alpha edge
    cw_alpha = cv2.GaussianBlur(bin_closed.astype(np.float32) / 255.0, (5, 5), 1.1)
    # Preserve crisp white paint edges by combining closed crack-interior mask with soft diff matte
    cw_alpha = np.clip(np.maximum(cw_alpha * 0.96, raw_cw * (bin_closed > 0)), 0.0, 1.0) * cw_zone_arr
    layer_05 = np.dstack([master, np.clip(cw_alpha * 255.0, 0, 255).astype(np.uint8)])

    # 6. Layer 06: Reference Traffic Light Poles (RGBA) so Krita artist sees exact Blender placement too!
    layer_06_img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if os.path.exists(TL_SPRITE):
        tl = Image.open(TL_SPRITE).convert("RGBA")
        # Left pole (scr_u=0.255, scr_v=0.105, h_frac=0.175)
        h1 = int(H * 0.175)
        w1 = int(h1 * tl.width / tl.height)
        tl1 = tl.resize((w1, h1), Image.LANCZOS)
        layer_06_img.alpha_composite(tl1, (int(W * 0.255 - w1 / 2), int(H * 0.105 - h1 / 2)))
        # Right pole flipped (scr_u=0.695, scr_v=0.125, h_frac=0.205)
        h2 = int(H * 0.205)
        w2 = int(h2 * tl.width / tl.height)
        tl2 = tl.transpose(Image.FLIP_LEFT_RIGHT).resize((w2, h2), Image.LANCZOS)
        layer_06_img.alpha_composite(tl2, (int(W * 0.695 - w2 / 2), int(H * 0.125 - h2 / 2)))
    layer_06 = np.array(layer_06_img)

    # Save Road Roughness Map for Blender wet puddle speculars
    hsv = cv2.cvtColor(master, cv2.COLOR_RGB2HSV).astype(np.float32)
    val = hsv[:, :, 2] / 255.0
    sat = hsv[:, :, 1] / 255.0
    rough = np.clip(0.56 - sat * 0.28 - np.where((val > 0.18) & (val < 0.72), 0.14, 0.0), 0.16, 0.68)
    rough_u8 = cv2.GaussianBlur((rough * 255.0).astype(np.uint8), (9, 9), 2.5)
    Image.fromarray(rough_u8, "L").save(os.path.join(KRITA_LAYERS_DIR, "04_Road_Roughness.png"))

    layers = [
        ("01_FarCity_Sky_เมืองไกล",          "01_FarCity_Sky.png",         layer_01, True,  1),
        ("02_Buildings_Left_ตึกซ้าย_มีรอยร้าว",  "02_Buildings_Left.png",      layer_02, True,  2),
        ("03_Buildings_Right_ตึกขวา_มีรอยร้าว",  "03_Buildings_Right.png",     layer_03, True,  3),
        ("04_Road_Wet_Asphalt_ถนนเปียก",     "04_Road_Wet_Asphalt.png",    layer_04, True,  4),
        ("05_Crosswalk_Cracked_ทางม้าลาย",   "05_Crosswalk_Cracked.png",   layer_05, True,  5),
        ("06_TrafficLights_Ref_เสาไฟจราจร",   "06_TrafficLights_Ref.png",   layer_06, False, 6),
    ]

    for _, fname, arr, _, _ in layers:
        Image.fromarray(arr, "RGBA").save(os.path.join(KRITA_LAYERS_DIR, fname))

    print("Saved 6 separated RGBA PNG layers in:", KRITA_LAYERS_DIR)
    return layers, master


def encode_kra_layer_tiles(rgba_arr):
    """Encode HxWx4 RGBA uint8 numpy array into verified Krita 5.3 VERSION 2 64x64 BGRA tile data."""
    hh, ww = rgba_arr.shape[:2]
    bgra = rgba_arr[:, :, [2, 1, 0, 3]]
    tiles = []
    for ty in range(0, hh, 64):
        for tx in range(0, ww, 64):
            tile = np.zeros((64, 64, 4), dtype=np.uint8)
            sub = bgra[ty:min(ty + 64, hh), tx:min(tx + 64, ww)]
            tile[:sub.shape[0], :sub.shape[1]] = sub
            if not np.any(tile[:, :, 3]):
                continue
            raw = b"\x00" + tile.tobytes()  # 0x00 = uncompressed flag inside LZF slot (verified by Krita 5.3!)
            tiles.append((tx, ty, raw))
    chunks = [f"VERSION 2\nTILEWIDTH 64\nTILEHEIGHT 64\nPIXELSIZE 4\nDATA {len(tiles)}\n".encode("ascii")]
    for tx, ty, raw in tiles:
        chunks.append(f"{tx},{ty},LZF,{len(raw)}\n".encode("ascii"))
        chunks.append(raw)
    return b"".join(chunks)


def build_native_kra(layers, merged_rgb):
    with zipfile.ZipFile(REF_KRA, "r") as rz:
        icc = rz.read("Chibi_Tiger_Padoru_Layered/layers/layer3.icc")

    doc_name = "Shibuya_Yuji_Layered"
    # Krita XML lists TOP layer first, BOTTOM layer last!
    xml_layers = []
    layer_blobs = []
    for idx, (display_name, _, arr, visible, color_lbl) in enumerate(reversed(layers), start=1):
        fid = f"layer{idx}"
        uid = str(uuid.uuid4())
        vis_flag = "1" if visible else "0"
        xml_layers.append(
            f'   <layer visible="{vis_flag}" nodetype="paintlayer" intimeline="0" channellockflags="1111" '
            f'uuid="{{{uid}}}" compositeop="normal" locked="0" colorlabel="{color_lbl}" colorspacename="RGBA" '
            f'opacity="255" x="0" y="0" name="{display_name}" filename="{fid}" collapsed="0" channelflags="" onionskin="0"/>'
        )
        layer_blobs.append((fid, encode_kra_layer_tiles(arr)))

    maindoc = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<!DOCTYPE DOC PUBLIC '-//KDE//DTD krita 2.0//EN' 'http://www.calligra.org/DTD/krita-2.0.dtd'>\n"
        '<DOC xmlns="http://www.calligra.org/DTD/krita" kritaVersion="5.3.5" editor="Krita" syntaxVersion="2.0">\n'
        f' <IMAGE description="Shibuya 2.5D Layered Background for Yuji Cosplay" profile="sRGB-elle-V2-srgbtrc.icc" '
        f'mime="application/x-kra" colorspacename="RGBA" width="{W}" height="{H}" name="{doc_name}" x-res="300" y-res="300">\n'
        '  <layers>\n'
        + "\n".join(xml_layers) + "\n"
        '  </layers>\n'
        ' </IMAGE>\n'
        '</DOC>\n'
    )

    docinfo = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<!DOCTYPE document-info PUBLIC '-//KDE//DTD document-info 1.1//EN' 'http://www.calligra.org/DTD/document-info-1.1.dtd'>\n"
        '<document-info xmlns="http://www.calligra.org/DTD/document-info">\n'
        ' <about>\n'
        f'  <title>{doc_name}</title>\n'
        '  <description>Separated Shibuya Buildings, Wet Road, and Redrawn Crosswalk Layers for Blender 2.5D</description>\n'
        ' </about>\n'
        '</document-info>\n'
    )

    merged_im = Image.fromarray(merged_rgb, "RGB").convert("RGBA")
    merged_buf = io.BytesIO()
    merged_im.save(merged_buf, "PNG")
    prev_im = merged_im.copy()
    prev_im.thumbnail((256, 256), Image.LANCZOS)
    prev_buf = io.BytesIO()
    prev_im.save(prev_buf, "PNG")

    with zipfile.ZipFile(OUT_KRA, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("mimetype", "application/x-kra", compress_type=zipfile.ZIP_STORED)
        z.writestr("maindoc.xml", maindoc.encode("utf-8"))
        z.writestr("documentinfo.xml", docinfo.encode("utf-8"))
        for fid, blob in layer_blobs:
            z.writestr(f"{doc_name}/layers/{fid}", blob)
            z.writestr(f"{doc_name}/layers/{fid}.defaultpixel", b"\x00\x00\x00\x00")
            z.writestr(f"{doc_name}/layers/{fid}.icc", icc)
        z.writestr("mergedimage.png", merged_buf.getvalue())
        z.writestr("preview.png", prev_buf.getvalue())

    print("Built native Krita 5.3 .kra file:", OUT_KRA)


def save_qa_sheet(layers, merged_rgb):
    tw, th = 320, 440
    sheet = Image.new("RGB", (tw * 3, th * 2), (22, 24, 30))
    draw = ImageDraw.Draw(sheet)

    # Show 5 separated RGBA layers + final merged composite
    panels = [
        ("L2: Left Building (RGBA)", layers[1][2]),
        ("L3: Right Building (RGBA)", layers[2][2]),
        ("L4: Wet Asphalt Road (No CW)", layers[3][2]),
        ("L5: Redrawn Crosswalk ONLY (RGBA)", layers[4][2]),
        ("L6: Traffic Lights Ref", layers[5][2]),
        ("Merged Krita Composite", np.dstack([merged_rgb, np.full((H, W), 255, dtype=np.uint8)])),
    ]
    for idx, (lbl, arr) in enumerate(panels):
        c, r = idx % 3, idx // 3
        # Subtle checkerboard background so transparent RGBA areas are unmistakable!
        cell = Image.new("RGB", (tw - 16, th - 36), (34, 38, 48))
        cd = ImageDraw.Draw(cell)
        for yy in range(0, cell.height, 16):
            for xx in range(0, cell.width, 16):
                if ((xx // 16) + (yy // 16)) % 2 == 0:
                    cd.rectangle([xx, yy, xx + 15, yy + 15], fill=(46, 50, 62))
        im = Image.fromarray(arr, "RGBA")
        im.thumbnail((cell.width, cell.height), Image.LANCZOS)
        ox = (cell.width - im.width) // 2
        oy = (cell.height - im.height) // 2
        cell.paste(im, (ox, oy), im)
        sheet.paste(cell, (c * tw + 8, r * th + 28))
        draw.text((c * tw + 10, r * th + 6), lbl, fill=(255, 224, 120))

    qa_path = os.path.join(QA_DIR, "qa_krita_layers_sheet.png")
    sheet.save(qa_path)
    print("Saved QA layers sheet:", qa_path)


if __name__ == "__main__":
    layers, merged = extract_clean_layers()
    build_native_kra(layers, merged)
    save_qa_sheet(layers, merged)
