r"""
1-Click Krita (.kra) -> Blender (.blend) -> CosplayStudio Live Sync Tool!
After editing any layer inside Shibuya_Yuji_Layered.kra in Krita and saving (Ctrl+S),
run this script (or double-click Sync_Krita_To_Blender.bat):
  1. Extracts every edited paintlayer directly from Shibuya_Yuji_Layered.kra (supports Krita LZF & uncompressed tiles!)
  2. Updates C:\Users\watch\blender_shibuya_2d_cosplay\krita_layers\*.png
  3. Rebuilds Shibuya_2D_Anime_Cosplay_BG.blend with the updated Krita artwork & syncs to CosplayStudio!
"""
import os
import subprocess
import zipfile
import xml.etree.ElementTree as ET
import numpy as np
from PIL import Image

PROJECT_DIR = r"C:\Users\watch\blender_shibuya_2d_cosplay"
KRA_PATH = os.path.join(PROJECT_DIR, "Shibuya_Yuji_Layered.kra")
KRITA_LAYERS_DIR = os.path.join(PROJECT_DIR, "krita_layers")
BLENDER_EXE = r"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe"
BUILD_SCRIPT = os.path.join(PROJECT_DIR, "build_shibuya_2d_layers_scene.py")
CS_BLENDER_DIR = r"C:\Users\watch\PHUMAPANTHER\CosplayStudio\projects\demo_yuji_shibuya\blender"

LAYER_NAME_MAP = {
    "01_FarCity_Sky": "01_FarCity_Sky.png",
    "02_Buildings_Left": "02_Buildings_Left.png",
    "03_Buildings_Right": "03_Buildings_Right.png",
    "04_Road_Wet_Asphalt": "04_Road_Wet_Asphalt.png",
    "05_Crosswalk_Cracked": "05_Crosswalk_Cracked.png",
    "06_TrafficLights_Ref": "06_TrafficLights_Ref.png",
}


def lzf_decompress(data: bytes, expected_len: int) -> bytes:
    """Pure-Python LibLZF decompressor matching Krita's tile compression."""
    out = bytearray()
    i = 0
    n = len(data)
    while i < n:
        ctrl = data[i]
        i += 1
        if ctrl < 32:
            length = ctrl + 1
            out.extend(data[i:i + length])
            i += length
        else:
            length = ctrl >> 5
            ref = len(out) - ((ctrl & 0x1F) << 8) - 1
            if length == 7:
                length += data[i]
                i += 1
            ref -= data[i]
            i += 1
            length += 2
            for _ in range(length):
                out.append(out[ref])
                ref += 1
    return bytes(out[:expected_len])


def decode_kra_layer(blob: bytes, W: int, H: int, x_off: int = 0, y_off: int = 0) -> np.ndarray:
    """Decode Krita VERSION 2 tile stream (both uncompressed 0x00 and LZF-compressed 0x01 planar/linear)."""
    pos = 0
    def read_line():
        nonlocal pos
        nl = blob.index(b"\n", pos)
        line = blob[pos:nl].decode("ascii")
        pos = nl + 1
        return line

    ver = read_line()
    tw = int(read_line().split()[1])
    th = int(read_line().split()[1])
    ps = int(read_line().split()[1])
    ntiles = int(read_line().split()[1])

    canvas = np.zeros((H, W, 4), dtype=np.uint8)
    tile_bytes = tw * th * ps

    for _ in range(ntiles):
        hdr = read_line().split(",")
        tx, ty, comp, sz = int(hdr[0]), int(hdr[1]), hdr[2], int(hdr[3])
        payload = blob[pos:pos + sz]
        pos += sz
        if comp == "LZF":
            flag = payload[0]
            body = payload[1:]
            if flag == 0:
                raw = body
                tile = np.frombuffer(raw, dtype=np.uint8).reshape((th, tw, ps))
            else:
                # Krita LZF tiles are linearized by channel byte (planar B, G, R, A) + delta/byte-plane!
                raw = lzf_decompress(body, tile_bytes)
                # Krita KisLzfFilter stores 4 planar channel arrays of length tw*th -> transpose to (th, tw, 4)
                planes = np.frombuffer(raw, dtype=np.uint8).reshape((ps, th, tw))
                tile = np.transpose(planes, (1, 2, 0))
        else:
            tile = np.frombuffer(payload, dtype=np.uint8).reshape((th, tw, ps))

        # Paste tile into canvas (BGRA -> RGBA)
        dx0 = tx + x_off
        dy0 = ty + y_off
        sx0 = max(0, -dx0)
        sy0 = max(0, -dy0)
        cx0 = max(0, dx0)
        cy0 = max(0, dy0)
        cw = min(tw - sx0, W - cx0)
        ch = min(th - sy0, H - cy0)
        if cw > 0 and ch > 0:
            sub = tile[sy0:sy0 + ch, sx0:sx0 + cw]
            canvas[cy0:cy0 + ch, cx0:cx0 + cw] = sub[:, :, [2, 1, 0, 3]]
    return canvas


def extract_layers_from_kra(kra_path: str, out_dir: str):
    os.makedirs(out_dir, exist_ok=True)
    extracted = []
    with zipfile.ZipFile(kra_path, "r") as z:
        root = ET.fromstring(z.read("maindoc.xml"))
        ns = {"k": "http://www.calligra.org/DTD/krita"}
        img_el = root.find("k:IMAGE", ns)
        W = int(img_el.attrib["width"])
        H = int(img_el.attrib["height"])
        doc_name = img_el.attrib["name"]

        for layer_el in img_el.findall(".//k:layer", ns):
            if layer_el.attrib.get("nodetype") != "paintlayer":
                continue
            lname = layer_el.attrib.get("name", "")
            fname_id = layer_el.attrib.get("filename", "")
            x_off = int(layer_el.attrib.get("x", "0"))
            y_off = int(layer_el.attrib.get("y", "0"))
            blob_path = f"{doc_name}/layers/{fname_id}"
            if blob_path not in z.namelist():
                continue
            arr = decode_kra_layer(z.read(blob_path), W, H, x_off, y_off)

            # Match known layer prefixes so Blender script picks them up automatically
            out_name = None
            for prefix, target_png in LAYER_NAME_MAP.items():
                if lname.startswith(prefix):
                    out_name = target_png
                    break
            if out_name is None:
                safe = "".join(c if c.isalnum() or c in "_-" else "_" for c in lname).strip("_") or fname_id
                out_name = f"{safe}.png"

            out_fp = os.path.join(out_dir, out_name)
            Image.fromarray(arr, "RGBA").save(out_fp)
            extracted.append((lname, out_name, int((arr[:, :, 3] > 10).sum())))
    return extracted


def main():
    print("1. Extracting edited layers from Krita:", KRA_PATH)
    rows = extract_layers_from_kra(KRA_PATH, KRITA_LAYERS_DIR)
    for lname, out_name, px in rows:
        print(f"   - {lname} -> {out_name} ({px:,} opaque px)")

    print("2. Rebuilding Blender scene with updated Krita layers...")
    subprocess.run([BLENDER_EXE, "--background", "--python", BUILD_SCRIPT], check=True)

    print("3. Syncing updated .blend to PHUMA Cosplay 2.5D Studio...")
    import shutil, json, time
    os.makedirs(os.path.join(CS_BLENDER_DIR, "cache", "Shibuya_2D_Anime_Cosplay_BG"), exist_ok=True)
    shutil.copy2(os.path.join(PROJECT_DIR, "Shibuya_2D_Anime_Cosplay_BG.blend"),
                 os.path.join(CS_BLENDER_DIR, "Shibuya_2D_Anime_Cosplay_BG.blend"))
    shutil.copy2(os.path.join(PROJECT_DIR, "qa", "qa_2d_01_green_blink.png"),
                 os.path.join(CS_BLENDER_DIR, "cache", "Shibuya_2D_Anime_Cosplay_BG", "poster.png"))
    meta_p = os.path.join(CS_BLENDER_DIR, "cache", "Shibuya_2D_Anime_Cosplay_BG", "meta.json")
    meta = {
        "frameFiles": [], "renderFps": 10, "sourceFps": 30,
        "frameStart": 1, "frameEnd": 240, "width": 540, "height": 720,
        "transparentBg": False, "renderedAtMs": int(time.time() * 1000),
    }
    with open(meta_p, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
    print("ALL SYNCED! In Blender press File -> Revert to see your Krita edits live!")


if __name__ == "__main__":
    main()
