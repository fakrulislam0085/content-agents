"""Before/after comparison sheet: the original next to 1-3 grades, with the numbers under each.

  python sheet.py CLIP.mp4 --t 3 --out OUT.jpg --grade "A light::CHAIN" --grade "B dark-lift::CHAIN"
  python sheet.py CLIP.mp4 --t 3 --pre "TONEMAP CHAIN" --grade ...     # HDR: pre runs on every panel
  python sheet.py PHOTO.jpg --out OUT.jpg --file "A::graded_A.jpg" --file "B::graded_B.jpg"
  python sheet.py CLIP.mp4 --t 3 --out OUT.jpg --file "v2::render_v2.mp4" --crop 0.4,0.4,0.2,0.2

--grade "label::ffmpeg chain"  the chain is applied to the source frame (nothing is rendered)
--file  "label::path[@t]"       an already graded photo or video (same --t, or its own time after @)
--crop  x,y,w,h (0-1 fractions) adds a 100 % detail row: check noise, banding, edges
A chain that uses lut3d=file=NAME.cube needs a RELATIVE path: run from the LUT folder or pass --cwd.
Writes only --out. Never touches the source.
"""
import argparse
import os
import sys

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from measure import grab_frame, is_video, load_photo, stats  # noqa: E402


def font(size):
    for f in ("C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        if os.path.exists(f):
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def frame(path, t, chain, size):
    if is_video(path):
        return grab_frame(path, t, chain, size)
    if chain:
        return grab_frame(path, 0, chain, size)
    return load_photo(path, None, size)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--t", type=float, default=0.0)
    ap.add_argument("--out", required=True)
    ap.add_argument("--pre", default="", help="chain applied to every panel first (HDR tonemap)")
    ap.add_argument("--grade", action="append", default=[])
    ap.add_argument("--file", action="append", default=[])
    ap.add_argument("--crop", help="x,y,w,h fractions for a 100%% detail row")
    ap.add_argument("--size", type=int, default=900, help="long side of each panel")
    ap.add_argument("--cwd", help="folder to run ffmpeg in (for relative LUT paths)")
    a = ap.parse_args()
    if a.cwd:
        src = os.path.abspath(a.src)
        out = os.path.abspath(a.out)
        os.chdir(a.cwd)
    else:
        src, out = a.src, a.out

    def join(*c):
        return ",".join(x for x in c if x) or None

    panels = [("original" + (" (tonemapped)" if a.pre else ""), src, join(a.pre), None)]
    for g in a.grade:
        label, chain = g.split("::", 1)
        panels.append((label, src, join(a.pre, chain), None))
    for f in a.file:
        label, path = f.split("::", 1)
        t = None
        if "@" in os.path.basename(path):  # "label::render.mp4@1.5" = its own time
            path, t = path.rsplit("@", 1)
            t = float(t)
        panels.append((label, path, None, t))

    ims, nums, crops = [], [], []
    for label, path, chain, t in panels:
        t = a.t if t is None else t
        try:
            im = frame(path, t, chain, a.size)
        except Exception as e:
            sys.exit(f"no frame from {path} at {t}s (clip shorter? bad chain?): {e}")
        s = stats(im)
        ims.append(im)
        nums.append(
            f"black {s['black_pct']}  mid {s['mid_pct']}  white {s['white_pct']}\n"
            f"clip {s['clip_pct']}%  crush {s['crush_pct']}%\n"
            f"cast R-B {s['cast_rb']}  G {s['cast_g']}\n"
            f"colorful {s['colorfulness']}  neon {s['neon_pct']}%  faces {s['faces']}")
        if a.crop:
            big = frame(path, t, chain, 3840)
            x, y, w, h = [float(v) for v in a.crop.split(",")]
            W, H = big.size
            c = big.crop((int(x * W), int(y * H), int((x + w) * W), int((y + h) * H)))
            c.thumbnail((ims[-1].width, ims[-1].width))
            crops.append(c)

    pw = max(i.width for i in ims)
    ph = max(i.height for i in ims)
    gap, top, bottom = 16, 56, 150
    ch = max((c.height for c in crops), default=0)
    W = len(ims) * pw + (len(ims) + 1) * gap
    H = top + ph + bottom + (ch + gap if crops else 0) + gap
    sheet = Image.new("RGB", (W, H), (24, 24, 24))
    d = ImageDraw.Draw(sheet)
    f1, f2 = font(30), font(20)
    for i, (im, (label, _, _, _), n) in enumerate(zip(ims, panels, nums)):
        x = gap + i * (pw + gap)
        fs = 30
        while fs > 14 and d.textlength(label, font=font(fs)) > pw:
            fs -= 2
        d.text((x, 12), label, fill=(255, 255, 255), font=font(fs))
        sheet.paste(im, (x, top))
        d.multiline_text((x, top + ph + 10), n, fill=(210, 210, 210), font=f2, spacing=6)
        if crops:
            sheet.paste(crops[i], (x, top + ph + bottom))
    os.makedirs(os.path.dirname(os.path.abspath(out)) or ".", exist_ok=True)
    sheet.save(out, quality=92)
    print(out)


if __name__ == "__main__":
    main()
