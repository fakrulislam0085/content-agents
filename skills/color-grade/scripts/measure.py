"""Measure a photo or a video like a colorist reads scopes, with numbers.

Local only: ffmpeg/ffprobe + Pillow + numpy. Never writes next to the source.

  python measure.py PHOTO.jpg
  python measure.py CLIP.mp4                      # 6 frames spread over the clip
  python measure.py CLIP.mp4 --t 3.5              # one frame at 3.5 s
  python measure.py CLIP.mp4 --vf "curves=..."    # numbers AFTER a grade, nothing rendered
  python measure.py CLIP.mp4 --json

Numbers (8-bit full range after conversion; luma % is like IRE on a 0-100 waveform):
  black  = luma at the 1st percentile    natural target 2-8 %   (0 = crushed, >12 = milky/washed out)
  mid    = median luma                   most daylight B-roll 35-55 %, night 20-40 %
  white  = luma at the 99th percentile   natural target 85-97 %
  clip%  = pixels with a channel at 255  keep under ~1 % (screens and lamps excepted)
  crush% = pixels with luma under 2 %    keep under ~1 %
  cast   = mean R-B and G-(R+B)/2 of near-neutral pixels (0-255 units): R-B > +6 warm, < -6 cool, G > +4 green, < -4 magenta
  colorfulness = Hasler & Suesstrunk M: <15 dull, ~33 moderate, ~45 quite, ~59 high, >80 extreme
  neon%  = pixels with HSV saturation > 0.9 and value > 0.3 (Instagram turns these blocky)
  faces  = faces found by YuNet (yunet.onnx, next to this file). A face = grade very lightly and look at it up close.
           It misses side/back views and tiny faces, so ALWAYS look at the frames too.
  skin%  = skin-like pixels (YCbCr box). Wood, beige walls and warm light count too: only a hint.
  skin hue = median vectorscope angle of skin-like pixels; the skin line is ~123 deg (Cb axis = 0 deg)
"""
import os
os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")
import argparse
import io
import json
import math
import subprocess
import sys

import numpy as np
from PIL import Image, ImageOps

YUNET = os.path.join(os.path.dirname(os.path.abspath(__file__)), "yunet.onnx")
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".m4v", ".avi", ".webm", ".mts", ".3gp"}


def is_video(path):
    return any(path.lower().endswith(e) for e in VIDEO_EXT)


def probe(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height,pix_fmt,color_transfer,color_primaries,color_space:format=duration",
         "-of", "json", path], capture_output=True, text=True, check=True).stdout
    j = json.loads(out)
    s = j["streams"][0]
    s["duration"] = float(j["format"].get("duration", 0) or 0)
    return s


def grab_frame(path, t, vf=None, size=720):
    """One frame as an RGB PIL image (scaled so the long side is `size`)."""
    chain = []
    if vf:
        chain.append(vf)
    chain.append(f"scale={size}:{size}:force_original_aspect_ratio=decrease")
    chain.append("format=rgb24")
    seek = ["-ss", f"{t:.3f}"] if is_video(path) else []  # -ss on a still image gives no frame
    cmd = ["ffmpeg", "-v", "error", *seek, "-i", path, "-frames:v", "1",
           "-vf", ",".join(chain), "-f", "image2pipe", "-vcodec", "png", "-"]
    data = subprocess.run(cmd, capture_output=True, check=True).stdout
    return Image.open(io.BytesIO(data)).convert("RGB")


def load_photo(path, vf=None, size=720):
    if vf:  # run the photo through the same ffmpeg chain
        return grab_frame(path, 0, vf, size)
    im = ImageOps.exif_transpose(Image.open(path))
    icc = im.info.get("icc_profile")
    if icc:
        try:
            from PIL import ImageCms
            src = ImageCms.ImageCmsProfile(io.BytesIO(icc))
            dst = ImageCms.createProfile("sRGB")
            im = ImageCms.profileToProfile(im.convert("RGB"), src, dst, outputMode="RGB")
        except Exception:
            pass
    im = im.convert("RGB")
    im.thumbnail((size, size))
    return im


def faces(im):
    """Count faces with YuNet (OpenCV). Returns (count, biggest face height as % of frame) or (None, None)."""
    try:
        import cv2
        a = np.asarray(im)[..., ::-1].copy()
        h, w = a.shape[:2]
        k = 540 / w
        a = cv2.resize(a, (540, max(2, round(h * k))))
        det = cv2.FaceDetectorYN.create(YUNET, "", (a.shape[1], a.shape[0]), 0.6)
        _, f = det.detect(a)
        if f is None:
            return 0, 0.0
        return int(len(f)), round(float(f[:, 3].max() / a.shape[0] * 100), 1)
    except Exception:
        return None, None


def stats(im):
    a = np.asarray(im).astype(np.float32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    yp = y / 255 * 100
    cb = (b - y) / 1.8556
    cr = (r - y) / 1.5748
    mx = a.max(-1)
    mn = a.min(-1)
    sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1), 0)
    val = mx / 255
    out = {
        "black_pct": round(float(np.percentile(yp, 1)), 1),
        "mid_pct": round(float(np.percentile(yp, 50)), 1),
        "white_pct": round(float(np.percentile(yp, 99)), 1),
        "clip_pct": round(float((mx >= 254.5).mean() * 100), 2),
        "crush_pct": round(float((yp < 2).mean() * 100), 2),
    }
    neutral = (sat < 0.15) & (val > 0.15) & (val < 0.95)
    if neutral.mean() > 0.01:
        out["cast_rb"] = round(float((r - b)[neutral].mean()), 1)
        out["cast_g"] = round(float((g - (r + b) / 2)[neutral].mean()), 1)
    else:
        out["cast_rb"] = out["cast_g"] = None
    rg = r - g
    yb = 0.5 * (r + g) - b
    out["colorfulness"] = round(float(math.sqrt(rg.std() ** 2 + yb.std() ** 2)
                                      + 0.3 * math.sqrt(rg.mean() ** 2 + yb.mean() ** 2)), 1)
    out["mean_sat"] = round(float(sat.mean()), 3)
    out["neon_pct"] = round(float(((sat > 0.9) & (val > 0.3)).mean() * 100), 2)
    # skin box from Chai & Ngan (Cb 77-127, Cr 133-173 on the 0-255 offset scale)
    cb8, cr8 = cb + 128, cr + 128
    skin = (cb8 >= 77) & (cb8 <= 127) & (cr8 >= 133) & (cr8 <= 173) & (yp > 15)
    out["skin_pct"] = round(float(skin.mean() * 100), 1)
    if skin.sum() > 50:
        ang = np.degrees(np.arctan2(cr[skin], cb[skin])) % 360
        out["skin_hue_deg"] = round(float(np.median(ang)), 1)
    else:
        out["skin_hue_deg"] = None
    out["faces"], out["face_h_pct"] = faces(im)
    return out


def verdict(s):
    notes = []
    if s["black_pct"] > 12:
        notes.append("blacks lifted/milky (washed out)")
    if s["black_pct"] < 0.5 and s["crush_pct"] > 1:
        notes.append("blacks crushed")
    if s["white_pct"] < 75:
        notes.append("no real whites (dull/flat)")
    if s["clip_pct"] > 2:
        notes.append("highlights clipping")
    if s["mid_pct"] < 20:
        notes.append("dark overall")
    if s["cast_rb"] is not None:
        if s["cast_rb"] > 6:
            notes.append("warm cast")
        elif s["cast_rb"] < -6:
            notes.append("cool/blue cast")
        if s["cast_g"] > 4:
            notes.append("green cast")
        elif s["cast_g"] < -4:
            notes.append("magenta cast")
    if s["colorfulness"] > 70:
        notes.append("very saturated (IG risk)")
    if s["neon_pct"] > 3:
        notes.append("neon colors (IG blocks)")
    if s.get("faces"):
        notes.append("FACE FOUND: only a very light grade, and check the skin up close")
    elif s.get("faces") is None:
        notes.append("face check unavailable: look at the frames yourself")
    if s["skin_pct"] > 15 and not s.get("faces"):
        notes.append("many skin-like pixels (wood/beige also count): look for a face, hands or arms")
    return notes or ["looks balanced"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--t", type=float, help="one frame at this second (video)")
    ap.add_argument("--n", type=int, default=6, help="frames to sample (video)")
    ap.add_argument("--vf", help="ffmpeg filter chain to apply before measuring")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    info = {}
    frames = []
    if is_video(a.src):
        info = probe(a.src)
        trc = info.get("color_transfer", "")
        if trc in ("smpte2084", "arib-std-b67") and not a.vf:
            print(f"WARNING: HDR source ({trc}, {info.get('color_primaries')}). "
                  "Numbers are wrong until you tonemap: add --vf with recipe H0 from SKILL.md.",
                  file=sys.stderr)
        times = [a.t] if a.t is not None else [
            info["duration"] * (i + 0.5) / a.n for i in range(a.n)]
        frames = [(t, grab_frame(a.src, t, a.vf)) for t in times]
    else:
        frames = [(0, load_photo(a.src, a.vf))]

    rows = [(t, stats(im)) for t, im in frames]
    keys = rows[0][1].keys()
    avg = {}
    for k in keys:
        vals = [s[k] for _, s in rows if s[k] is not None]
        avg[k] = round(float(np.mean(vals)), 2) if vals else None
    result = {"src": a.src, "vf": a.vf, "probe": info,
              "frames": [{"t": round(t, 2), **s} for t, s in rows],
              "average": avg, "notes": verdict(avg)}
    if a.json:
        print(json.dumps(result, indent=1))
        return
    if info:
        print(f"{info.get('width')}x{info.get('height')} {info.get('pix_fmt')} "
              f"trc={info.get('color_transfer')} prim={info.get('color_primaries')} "
              f"dur={info['duration']:.1f}s")
    hdr = "   t  black  mid  white clip% crush%  castRB castG  colorf  sat  neon%  skin% skinHue faces"
    print(hdr)
    for t, s in rows + [("avg", avg)]:
        tt = f"{t:5.1f}" if isinstance(t, (int, float)) else "  avg"
        def f(v, w, p=1):
            return f"{v:{w}.{p}f}" if v is not None else " " * (w - 1) + "-"
        print(f"{tt} {f(s['black_pct'],6)} {f(s['mid_pct'],5)} {f(s['white_pct'],6)} "
              f"{f(s['clip_pct'],5,2)} {f(s['crush_pct'],6,2)} {f(s['cast_rb'],7)} {f(s['cast_g'],5)} "
              f"{f(s['colorfulness'],7)} {f(s['mean_sat'],5,2)} {f(s['neon_pct'],6,2)} "
              f"{f(s['skin_pct'],6)} {f(s['skin_hue_deg'],7)} {f(s.get('faces'),5,0)}")
    print("notes:", "; ".join(result["notes"]))


if __name__ == "__main__":
    main()
