"""
Fast preview MP4 exporter for Shibuya_2D_Anime_Cosplay_BG.blend (does NOT overwrite .blend).
Renders 80 frames across the full 240-frame cycle (step=3 -> full Green->Yellow->Red + turn signals + blurred crowd)
and encodes to H.264 MP4 via FFmpeg.
"""
import os
import subprocess
import bpy

PROJECT_DIR = r"C:\Users\watch\blender_shibuya_2d_cosplay"
BLEND_PATH = os.path.join(PROJECT_DIR, "Shibuya_2D_Anime_Cosplay_BG.blend")
FRAMES_DIR = os.path.join(PROJECT_DIR, "preview_frames")
OUT_MP4 = os.path.join(PROJECT_DIR, "Shibuya_2D_Anime_BG_Preview.mp4")

os.makedirs(FRAMES_DIR, exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=BLEND_PATH)

scene = bpy.context.scene
scene.render.resolution_x = 540
scene.render.resolution_y = 720
scene.render.resolution_percentage = 100
scene.eevee.taa_render_samples = 8
scene.eevee.motion_blur_steps = 3
scene.render.image_settings.file_format = "PNG"

# Keep Yuji cosplay hidden for clean BG preview
if "06B_Cosplay_Yuji_Ref" in bpy.data.collections:
    bpy.data.collections["06B_Cosplay_Yuji_Ref"].hide_render = True

# Render 80 evenly spaced frames covering 1..240 (every 3rd frame -> 10fps playback = 8.0s real-time!)
frame_idx = 0
for f in range(1, 241, 3):
    scene.frame_set(f)
    out_png = os.path.join(FRAMES_DIR, f"frame_{frame_idx:04d}.png")
    scene.render.filepath = out_png
    bpy.ops.render.render(write_still=True)
    frame_idx += 1

print(f"Rendered {frame_idx} preview frames. Encoding MP4...")
cmd = [
    "ffmpeg", "-y", "-loglevel", "error",
    "-framerate", "10",
    "-i", os.path.join(FRAMES_DIR, "frame_%04d.png"),
    "-vf", "minterpolate=fps=30:mi_mode=blend",
    "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
    OUT_MP4,
]
subprocess.run(cmd, check=True)
print(f"Saved preview video: {OUT_MP4}")
