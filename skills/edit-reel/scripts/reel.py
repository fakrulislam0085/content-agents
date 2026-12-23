"""Talking video in, vertical Reel out. Runs on your own computer.
  python reel.py words VIDEO FOLDER [names it should know]   listens, writes words.json, words.txt, plan.json
  python reel.py make  FOLDER [plan.json] [out.mp4]          cuts, captions, effects, then listens to the result
Needs ffmpeg and: pip install faster-whisper numpy
All times in plan.json are seconds of the ORIGINAL video."""
import json, os, re, subprocess, sys
import numpy as np

W, H, FPS = 1080, 1920, 30
STYLE = {"font": "Arial", "size": 72, "big_size": 120, "color": "FFFFFF", "edge": "0E0E0E",
         "caption_y": 1330, "big_y": 420, "max_words": 3, "loudness": -14}


def run(cmd, **k):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, **k)
    if r.returncode:
        sys.exit("ffmpeg error:\n" + r.stderr.decode("utf8", "replace")[-1500:])
    return r.stdout


def load(p):
    with open(p, encoding="utf8") as f:
        return json.load(f)


def save(p, d):
    with open(p, "w", encoding="utf8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)


def info(v):
    s = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", v]))
    q = next(x for x in s["streams"] if x["codec_type"] == "video")
    if not any(x["codec_type"] == "audio" for x in s["streams"]):
        sys.exit("This video has no sound. reel.py is for videos where somebody talks.")
    rot = next((abs(int(x["rotation"])) for x in q.get("side_data_list", []) if "rotation" in x), 0)
    w, h = q["width"], q["height"]
    return (h, w) if rot in (90, 270) else (w, h), float(s["format"]["duration"])


def listen(v, hint=""):
    from faster_whisper import WhisperModel
    a = np.frombuffer(run(["ffmpeg", "-v", "error", "-i", v, "-ac", 1, "-ar", 16000, "-f", "f32le", "-"]), np.float32)
    seg, _ = WhisperModel("small", device="cpu", compute_type="int8").transcribe(
        a, word_timestamps=True, condition_on_previous_text=False, vad_filter=True, initial_prompt=hint or None)
    return [[round(w.start, 2), round(w.end, 2), w.word.strip()] for s in seg for w in s.words]


def words(v, d, hint):
    os.makedirs(d, exist_ok=True)
    (vw, vh), dur = info(v)
    ws = listen(v, hint)
    if not ws:
        sys.exit("No words found in this video.")
    save(d + "/words.json", ws)
    phrases, cur = [], [ws[0]]
    for w in ws[1:]:
        if w[0] - cur[-1][1] > .4:                 # a pause: new piece
            phrases.append(cur); cur = []
        cur.append(w)
    phrases.append(cur)
    pieces = [{"from": round(max(0, p[0][0] - .1), 2), "to": round(min(dur, p[-1][1] + .18), 2),
               "say": " ".join(w[2] for w in p)} for p in phrases]
    for a, b in zip(pieces, pieces[1:]):           # pieces never overlap
        if a["to"] > b["from"]:
            a["to"] = b["from"] = round((a["to"] + b["from"]) / 2, 2)
    key = lambda s: re.sub(r"[^\w ]", "", s.lower()).split()[:3]
    for i, p in enumerate(pieces):
        again = [j for j in range(i + 1, min(i + 5, len(pieces))) if len(key(p["say"])) == 3 and key(p["say"]) == key(pieces[j]["say"])]
        if again:
            p["maybe_repeated_in"] = again[0]
    if not os.path.exists(d + "/plan.json"):       # never over a plan somebody changed
        save(d + "/plan.json", {"video": os.path.abspath(v).replace("\\", "/"), "style": {}, "pieces": pieces, "fix": {}, "big": [], "dim": [], "cards": []})
    txt = "\n".join(f"{i:3} {p['from']:7.2f} {p['to']:7.2f}  {p['say']}" + (f"   <- said again in {p['maybe_repeated_in']}" if "maybe_repeated_in" in p else "") for i, p in enumerate(pieces))
    with open(d + "/words.txt", "w", encoding="utf8") as f:
        f.write(txt + "\n")
    print(txt, f"\n\nvideo {vw}x{vh}, {dur:.1f} s, {len(pieces)} pieces")


def stamp(t):
    c = max(0, round(t * 100))
    return f"{c // 360000}:{c // 6000 % 60:02}:{c // 100 % 60:02}.{c % 100:02}"


def make(d, plan, out):
    d = os.path.abspath(d)
    p = load(os.path.join(d, plan)); ws = load(d + "/words.json"); st = {**STYLE, **p.get("style", {})}
    v = p["video"]; (vw, vh), dur = info(v); warn = []
    S, g = [], 0.0
    for q in p["pieces"]:
        if q.get("skip"):
            continue
        n = max(1, round((min(q["to"], dur) - q["from"]) * FPS)) / FPS
        S.append({**q, "at": g, "len": n}); g += n
    if not S:
        sys.exit("Every piece is skipped.")

    def new(t, end=False):                         # original second -> second in the Reel
        for q in S:
            if q["from"] - .02 <= t <= q["from"] + q["len"] + .02:
                return min(q["at"] + max(0, t - q["from"]), q["at"] + q["len"])
        return None

    def span(e, name):
        a, b = new(e["from"]), new(e["to"])
        if a is None or b is None or b <= a:
            warn.append(f"{name} {e['from']} to {e['to']} is not inside a kept piece: left out")
            return None
        return a, b

    big = [(*s, e["text"]) for e in p.get("big", []) if (s := span(e, "big"))]
    dim = [s for e in p.get("dim", []) if (s := span(e, "dim"))]
    cards = [(*s, e) for e in p.get("cards", []) if (s := span(e, "card"))]
    # captions: 2 or 3 words together, a new group at every pause, comma and cut
    fix = {k.lower(): x for k, x in p.get("fix", {}).items()}; G = []
    for a, b, t in ws:
        q = next((i for i, q in enumerate(S) if q["from"] - .02 <= (a + b) / 2 <= q["from"] + q["len"] + .02), None)
        if q is None:
            continue
        s = S[q]; t0 = s["at"] + max(0, a - s["from"]); t1 = min(s["at"] + s["len"], s["at"] + b - s["from"])
        if any(x - .05 <= t0 < y for x, y, _ in big):
            continue                               # a big word is on screen: no small captions
        t = fix.get(re.sub(r"[^\w']", "", t).lower(), t)
        if G and G[-1]["q"] == q and len(G[-1]["w"]) < st["max_words"] and t0 - G[-1]["b"] < .3 and not re.search(r"[.,?!]$", G[-1]["w"][-1]):
            G[-1]["w"].append(t); G[-1]["b"] = t1
        else:
            G.append({"q": q, "a": t0, "b": t1, "w": [t]})
    stops = sorted([x["a"] for x in G] + [x for x, *_ in big] + [g])
    for x in G:
        nx = next(s for s in stops if s > x["a"] + 1e-6 or s == g)
        x["b"] = nx if nx - x["b"] < .4 else x["b"] + .25
    bgr = lambda h: f"&H00{h[4:6]}{h[2:4]}{h[0:2]}"
    clean = lambda t: t.replace("\\", "").replace("{", "(").replace("}", ")")
    row = lambda name, z: f"Style: {name},{st['font']},{z},{bgr(st['color'])},{bgr(st['color'])},{bgr(st['edge'])},&H80000000,-1,0,0,0,100,100,0,0,1,5,2,5,60,60,0,1"
    ass = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 0", "", "[V4+ Styles]",
           "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding",
           row("cap", st["size"]), row("big", st["big_size"]), "", "[Events]", "Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text"]
    ass += [f"Dialogue: 0,{stamp(x['a'])},{stamp(x['b'])},cap,,0,0,0,,{{\\pos({W // 2},{st['caption_y']})}}{clean(re.sub(r'[.,;:]+$', '', ' '.join(x['w'])))}" for x in G]
    ass += [f"Dialogue: 1,{stamp(a)},{stamp(b)},big,,0,0,0,,{{\\pos({W // 2},{st['big_y']})}}{clean(t)}" for a, b, t in big]
    with open(d + "/captions.ass", "w", encoding="utf8") as f:
        f.write("\n".join(ass) + "\n")
    # picture: fill the vertical frame; a horizontal video is never cropped, it gets black bars
    if vw > vh:
        warn.append("horizontal video: kept whole, with black bars")
        fit = f"scale={W}:-2:flags=lanczos,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:black"
    else:
        fit = f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H}"
        if vw < W:
            warn.append(f"the video is only {vw} px wide: it will look soft")
    cmd = ["ffmpeg", "-v", "error", "-y"]
    for q in S:                                    # one fast, exact seek per piece
        cmd += ["-ss", q["from"], "-t", f"{q['len'] + .2:.3f}", "-i", v]
    F = []
    for i, q in enumerate(S):
        n = q["len"]
        F.append(f"[{i}:v:0]fps={FPS},{fit},setsar=1,format=yuv420p,trim=duration={n:.4f},setpts=PTS-STARTPTS[v{i}]")
        F.append(f"[{i}:a:0]aresample=48000,aformat=channel_layouts=mono,apad,atrim=duration={n:.4f},asetpts=PTS-STARTPTS,afade=t=in:d=0.01,afade=t=out:st={max(0, n - .01):.4f}:d=0.01[a{i}]")
    F.append("".join(f"[v{i}][a{i}]" for i in range(len(S))) + f"concat=n={len(S)}:v=1:a=1[v][a]")
    last = "v"
    if dim:
        on = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in dim)
        F.append(f"[{last}]hue=s=0:enable='{on}',lutyuv=y='16+(val-16)*0.5':enable='{on}'[d]"); last = "d"
    for k, (a, b, e) in enumerate(cards):
        img = e["image"] if os.path.isabs(e["image"]) else os.path.join(d, e["image"])
        if not os.path.exists(img):
            warn.append(f"card not found: {img}"); continue
        i = sum(c == "-i" for c in cmd); cmd += ["-loop", 1, "-t", f"{g:.3f}", "-i", img]
        F.append(f"[{i}:v]scale={e.get('width', 620)}:-2:flags=lanczos[c{k}]")
        F.append(f"[{last}][c{k}]overlay=(W-w)/2:{e.get('y', 240)}:enable='between(t,{a:.3f},{b:.3f})':shortest=0:eof_action=pass[o{k}]"); last = f"o{k}"
    F.append(f"[{last}]ass=captions.ass[out]")
    F.append(f"[a]loudnorm=I={st['loudness']}:TP=-1.5:LRA=11,aresample=48000[s]")
    out = out if os.path.isabs(out) else os.path.join(d, out)
    if os.path.abspath(out) == os.path.abspath(v):
        sys.exit("The result would overwrite the original video. Choose another name.")
    run(cmd + ["-filter_complex", ";".join(F), "-map", "[out]", "-map", "[s]", "-t", f"{g:.3f}", "-r", FPS, "-c:v", "libx264", "-crf", 18, "-preset", "medium",
               "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out], cwd=d)
    print("\n".join("CHECK: " + w for w in warn) or "no warnings")
    print(out, f"{info(out)[1]:.1f} s")
    print("PLAN: ", " ".join(q.get("say", "") for q in S))
    print("HEARD:", " ".join(w[2] for w in listen(out)))


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) >= 3 and a[0] == "words":
        words(a[1], a[2], " ".join(a[3:]))
    elif len(a) >= 2 and a[0] == "make":
        make(a[1], a[2] if len(a) > 2 else "plan.json", a[3] if len(a) > 3 else "reel.mp4")
    else:
        print(__doc__)
