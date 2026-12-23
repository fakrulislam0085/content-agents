"""Shot matching: make clip B sit next to reference A (same Reel, other camera / other moment / other day).

A colorist matches in two moves, and so does this script:
  1. tone: the luma black point, quarter tones, median, three-quarter tones and white point of B are moved
     toward A's  -> one smooth `curves` master curve (5 points)
  2. balance: the color of B's near-neutral pixels (walls, paper, grey desks) is moved toward A's
     -> one mid point per R/G/B curve (no per-channel histogram matching: that tears colors)
Both are blended toward "no change" by --strength (default 0.6) so it stays light.

  python match.py REF.(mp4|jpg) SRC.(mp4|jpg) [--ref-t 2] [--src-t 2] [--strength 0.6] [--pre CHAIN]
prints one ffmpeg filter:  curves=master='...':r='...':g='...':b='...'
Check it with sheet.py (put the reference in as --file). --pre = chain applied to both before measuring
(HDR tonemap); then put the same --pre in front of the printed curves when rendering.
Limits: it cannot make a night shot look like a day shot, and it matches the average, not each object.
"""
import argparse
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from measure import grab_frame, is_video, load_photo, probe  # noqa: E402

TONE_Q = [0.02, 0.25, 0.50, 0.75, 0.98]


def pixels(path, t, pre, n=3):
    if is_video(path):
        ts = [t] if t is not None else [probe(path)["duration"] * (i + 0.5) / n for i in range(n)]
        ims = [grab_frame(path, x, pre, 480) for x in ts]
    else:
        ims = [grab_frame(path, 0, pre, 480) if pre else load_photo(path, None, 480)]
    return np.concatenate([np.asarray(i).reshape(-1, 3) for i in ims]).astype(np.float32) / 255


def luma(x):
    return x[:, 0] * 0.2126 + x[:, 1] * 0.7152 + x[:, 2] * 0.0722


def neutral_ratio(x):
    mx, mn = x.max(1), x.min(1)
    sat = (mx - mn) / np.maximum(mx, 1e-4)
    m = (sat < 0.2) & (mx > 0.15) & (mx < 0.95)
    if m.mean() < 0.01:  # no neutrals: fall back to the whole frame (weaker)
        m = np.ones(len(x), bool)
    c = x[m].mean(0)
    return c / c.mean()


def tone_curve(src, ref, s):
    xs, ys = np.quantile(luma(src), TONE_Q), np.quantile(luma(ref), TONE_Q)
    ys = xs + s * (ys - xs)
    pts = [(0.0, 0.0)]
    for x, y in zip(xs, ys):
        x, y = float(np.clip(x, 0, 1)), float(np.clip(y, 0, 1))
        if x - pts[-1][0] >= 0.04 and y > pts[-1][1] + 0.01:
            pts.append((x, y))
    if pts[-1][0] < 0.97:
        pts.append((1.0, 1.0))
    return " ".join(f"{x:.3f}/{min(y, 1):.3f}" for x, y in pts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ref")
    ap.add_argument("src")
    ap.add_argument("--ref-t", type=float)
    ap.add_argument("--src-t", type=float)
    ap.add_argument("--strength", type=float, default=0.6)
    ap.add_argument("--pre")
    a = ap.parse_args()
    r = pixels(a.ref, a.ref_t, a.pre)
    s = pixels(a.src, a.src_t, a.pre)
    parts = [f"master='{tone_curve(s, r, a.strength)}'"]
    k = neutral_ratio(r) / neutral_ratio(s)
    for i, c in enumerate("rgb"):
        mid = float(np.clip(0.5 * (1 + a.strength * (k[i] - 1)), 0.35, 0.65))
        parts.append(f"{c}='0/0 0.5/{mid:.3f} 1/1'")
    print("curves=" + ":".join(parts))


if __name__ == "__main__":
    main()
