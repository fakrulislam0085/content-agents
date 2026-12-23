"""Grade a photo (carousel photo, cover, dump) with Pillow + numpy, or export the same grade as a .cube LUT.

Never overwrites: --out must be a new file (it refuses to write over the input).

  python photo_grade.py IN.jpg --out OUT.jpg --preset brand-natural
  python photo_grade.py IN.jpg --out OUT.jpg --black 2 --white 97 --contrast 0.3 --vibrance 0.15 --warmth 0.2
  python photo_grade.py --cube brand-natural.cube --preset brand-natural     # same look for ffmpeg lut3d

Steps run in this fixed order (a colorist's order: exposure, levels, contrast, tones, balance, color, finish):
  --exposure EV        +/- stops, in linear light (0.3 = a bit brighter)
  --black/--white %    levels: input black point and white point in % (e.g. 3 and 96)
  --contrast c         soft S-curve around mid grey, 0..1 (0.2 light, 0.4 strong); negative = flatter
  --shadows s          lift (+) or deepen (-) the shadows, -1..1 (0.3 = light lift)
  --highlights h       bring down (-) or push (+) bright areas, -1..1 (-0.4 = recover a hot sky/window)
  --warmth w           -1 cooler .. +1 warmer (lightness kept)
  --tint t             -1 more magenta .. +1 more green
  --vibrance v         boosts weak colors more than strong ones (skin and red stay safe), 0..1
  --saturation s       multiply all color, e.g. 0.9 = 10 % less
  --reds r             only reds (hue within 30 deg of red): -0.2 = 20 % less (Instagram smears strong reds)
  --grain g            fine grain, 0..3 (1 = barely visible; stops banding in skies and walls after Instagram)
Input: EXIF rotation applied, phone Display-P3 / other ICC converted to sRGB. Output: sRGB JPEG q95, 4:4:4, sRGB ICC.
"""
import argparse
import io
import os
import sys

import numpy as np
from PIL import Image, ImageCms, ImageOps

PRESETS = {
    # same intent as the ffmpeg recipes in SKILL.md
    "flat-fix": dict(black=3, white=97, contrast=0.25, vibrance=0.10),
    "dark-lift": dict(shadows=0.35, contrast=0.05, vibrance=0.05),
    "highlight-recover": dict(highlights=-0.45),
    "brand-natural": dict(black=0, white=99, contrast=0.15, vibrance=0.08, warmth=0.08, grain=0.6),
}


def srgb_to_lin(x):
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def lin_to_srgb(x):
    x = np.clip(x, 0, 1)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - 0.055)


def luma(x):
    return x[..., 0] * 0.2126 + x[..., 1] * 0.7152 + x[..., 2] * 0.0722


def grade(x, p):
    """x: float32 array (..., 3) sRGB 0-1. Pointwise only, so it also works on a LUT lattice."""
    if p.get("exposure"):
        x = lin_to_srgb(srgb_to_lin(x) * 2 ** p["exposure"])
    b, w = p.get("black"), p.get("white")
    if b is not None or w is not None:
        b = (b or 0) / 100
        w = (w if w is not None else 100) / 100
        x = (x - b) / max(w - b, 1e-3)
    x = np.clip(x, 0, 1)
    if p.get("contrast"):
        s = x * x * (3 - 2 * x)
        x = x + p["contrast"] * (s - x)
    if p.get("shadows"):
        x = x + p["shadows"] * 1.5 * x * (1 - x) ** 2
    if p.get("highlights"):
        t = np.clip((x - 0.4) / 0.6, 0, 1)  # only the top 60 %; pure white stays white
        x = x + p["highlights"] * 1.5 * t ** 2 * (1 - t)
    x = np.clip(x, 0, 1)
    if p.get("warmth") or p.get("tint"):
        y0 = luma(x)
        g = np.array([1 + 0.06 * p.get("warmth", 0), 1 + 0.04 * p.get("tint", 0), 1 - 0.06 * p.get("warmth", 0)])
        x = x * g
        y1 = luma(x)
        x = x * (y0 / np.maximum(y1, 1e-4))[..., None]
    if p.get("vibrance") or p.get("saturation"):
        y = luma(x)[..., None]
        mx, mn = x.max(-1, keepdims=True), x.min(-1, keepdims=True)
        sat = (mx - mn) / np.maximum(mx, 1e-4)
        k = p.get("saturation", 1.0) * (1 + p.get("vibrance", 0) * (1 - sat))
        x = y + (x - y) * k
    if p.get("reds"):
        mx, mn = x.max(-1), x.min(-1)
        d = np.maximum(mx - mn, 1e-4)
        r, g, b = x[..., 0], x[..., 1], x[..., 2]
        h = np.where(mx == r, ((g - b) / d) % 6, np.where(mx == g, (b - r) / d + 2, (r - g) / d + 4)) * 60
        dist = np.minimum(h, 360 - h)  # degrees away from pure red
        wgt = np.clip(1 - dist / 30, 0, 1) * ((mx - mn) > 0.05)
        y = luma(x)[..., None]
        x = y + (x - y) * (1 + p["reds"] * wgt)[..., None]
    return np.clip(x, 0, 1)


def load(path):
    im = ImageOps.exif_transpose(Image.open(path))
    icc = im.info.get("icc_profile")
    im = im.convert("RGB")
    if icc:
        try:
            src = ImageCms.ImageCmsProfile(io.BytesIO(icc))
            im = ImageCms.profileToProfile(im, src, ImageCms.createProfile("sRGB"), outputMode="RGB")
        except Exception as e:
            print("ICC convert skipped:", e, file=sys.stderr)
    return im


def write_cube(path, p, n=33):
    r = np.linspace(0, 1, n, dtype=np.float32)
    bb, gg, rr = np.meshgrid(r, r, r, indexing="ij")  # .cube: red changes fastest
    lat = np.stack([rr, gg, bb], -1).reshape(-1, 3)
    out = grade(lat, p)
    with open(path, "w", newline="\n") as f:
        f.write(f'TITLE "{os.path.basename(path)}"\nLUT_3D_SIZE {n}\n')
        for v in out:
            f.write(f"{v[0]:.6f} {v[1]:.6f} {v[2]:.6f}\n")
    print(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src", nargs="?")
    ap.add_argument("--out")
    ap.add_argument("--cube", help="write the grade as a 33-point .cube LUT instead")
    ap.add_argument("--preset", choices=sorted(PRESETS))
    for k in ("exposure", "black", "white", "contrast", "shadows", "highlights",
              "warmth", "tint", "vibrance", "saturation", "reds", "grain"):
        ap.add_argument("--" + k, type=float)
    a = ap.parse_args()
    p = dict(PRESETS.get(a.preset, {}))
    for k, v in vars(a).items():
        if v is not None and k not in ("src", "out", "cube", "preset"):
            p[k] = v
    if a.cube:
        p.pop("grain", None)  # grain is not a color transform
        write_cube(a.cube, p)
        return
    if not (a.src and a.out):
        ap.error("need SRC and --out (or --cube)")
    if os.path.abspath(a.src) == os.path.abspath(a.out) or os.path.exists(a.out):
        ap.error("--out must be a NEW file; originals are never overwritten")
    im = load(a.src)
    x = np.asarray(im).astype(np.float32) / 255
    x = grade(x, p)
    if p.get("grain"):
        rng = np.random.default_rng(7)
        x = x + rng.normal(0, p["grain"] / 255, x.shape[:2])[..., None]
    out = Image.fromarray((np.clip(x, 0, 1) * 255 + 0.5).astype(np.uint8))
    icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    out.save(a.out, quality=95, subsampling=0, icc_profile=icc)
    print(a.out, p)


if __name__ == "__main__":
    main()
