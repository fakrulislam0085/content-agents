---
name: color-grade
description: Measures and lightly color grades videos and photos on this computer, with a before/after sheet to choose from. Use when a clip looks dark, grey, washed out, too warm or too cold, when two clips do not match, or for "grade this" and "fix the colors".
---

# Color grade

Needs `ffmpeg` and Python with `pip install numpy pillow opencv-python`. If something is missing, ask before you install it.
Scripts: `${CLAUDE_PLUGIN_ROOT}/skills/color-grade/scripts/`. They never write over the source.

## Steps
1. **Measure:** `python measure.py CLIP.mp4` (or a photo). It prints black, mid, white, clipping, color cast, colorfulness and faces.
2. **Look** at a frame yourself. Night, lamps and screens are allowed to be dark or warm.
3. **Pick a recipe,** the lightest one that solves the problem. Skip what is already fine.
4. **Before/after:** `python sheet.py CLIP.mp4 --t 3 --out sheet.jpg --grade "A light::RECIPE" --grade "B stronger::RECIPE"`. Add `--crop 0.4,0.2,0.2,0.2` to see a detail or a face up close.
5. The person chooses. "Original" is always a choice.
6. **Make the file:** `ffmpeg -i IN.mp4 -vf "RECIPE,format=yuv420p" -c:v libx264 -crf 17 -preset slow -c:a copy -movflags +faststart OUT.mp4`. Then measure OUT.

## Good numbers
| Number | Natural | Problem |
|---|---|---|
| black | 2 to 8 % | over 12 % = washed out |
| mid | day 35 to 55 %, night 15 to 40 % | under 20 % in daylight = too dark |
| white | 85 to 97 % | under 75 % = flat |
| clip | under 1 % | burnt areas do not come back |
| colorfulness | 15 to 45 | over 70 = Instagram makes it blocky |

## Recipes
| Problem | Recipe |
|---|---|
| Washed out | `colorlevels=rimin=0.03:gimin=0.03:bimin=0.03,curves=master='0/0 0.25/0.21 0.5/0.5 0.75/0.79 1/1',eq=saturation=1.06` |
| Too dark | `curves=master='0/0 0.10/0.12 0.40/0.50 0.80/0.88 1/1'` |
| Windows too bright | `curves=master='0/0 0.60/0.60 0.85/0.81 1/0.95'` |
| Too warm | `colortemperature=temperature=7000:mix=0.5:pl=1` |
| Too cold | `colortemperature=temperature=5800:mix=0.4:pl=1` |
| Red is too strong | `huesaturation=colors=r:saturation=-0.25` |
| Light natural look | `curves=master='0/0.015 0.25/0.235 0.5/0.51 0.75/0.775 1/0.985',eq=saturation=1.06` |
| Grey phone HDR | put this first: `zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=mobius:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p` |

Phone HDR = `ffprobe` shows `color_transfer=smpte2084` or `arib-std-b67`. A clip without HDR must not get that recipe.

- **Match two clips:** `python match.py BEST.mp4 OTHER.mp4 --strength 0.6` prints a recipe for the second one.
- **Photos:** `python photo_grade.py IN.jpg --out NEW.jpg --preset flat-fix`. Presets: `flat-fix`, `dark-lift`, `highlight-recover`, `brand-natural`.

## Faces
Half strength at most. Skin must not get warmer, more yellow or more colorful. No denoise and no sharpening. Always look at a close crop.
