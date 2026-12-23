---
name: edit-reel
description: Edits a video where somebody talks to the camera into a vertical Reel, on this computer. Finds every word, cuts pauses and repeated lines, adds captions and simple effects, then listens to the result. Use for "edit this video", "make a reel from this", "cut the silences" or "add captions".
---

# Edit a talking Reel

Needs `ffmpeg` and Python with `pip install faster-whisper numpy`. If something is missing, say what it is and ask before you install it. The first run downloads a speech model (about 500 MB). The video itself stays on this computer.

The script is `${CLAUDE_PLUGIN_ROOT}/skills/edit-reel/scripts/reel.py`. FOLDER = a new folder for this Reel, for example `content/my-reel/edit`.

1. **Listen:** `python reel.py words VIDEO FOLDER names it should know`. It writes `words.txt` (one line per phrase) and `plan.json`.
2. **Choose:** read `words.txt`. Put `"skip": true` on repeated or broken lines and keep the best take. Show the person the lines that stay before a long edit.
3. **Effect:** the `magic` agent picks one and writes `effects.json`. Copy its `big`, `dim` and `cards` into `plan.json`.
4. **Make:** `python reel.py make FOLDER`. For a second version: `python reel.py make FOLDER plan-B.json reel-B.mp4`.
5. **Check:** read every `CHECK:` line, compare PLAN with HEARD, and look at a contact sheet: `ffmpeg -i reel.mp4 -vf "fps=1,scale=270:-1,tile=6x4" -frames:v 1 sheet.jpg`.

## plan.json (all times are seconds of the original video)
| Field | What it does |
|---|---|
| `pieces` | what stays: `from`, `to`, `say`, and `"skip": true` to leave it out |
| `fix` | wrong words in the captions: `{"cloud": "Claude"}` |
| `big` | one large text: `{"from": 4.2, "to": 6, "text": "14 days"}`. The small captions wait |
| `dim` | the picture goes dark and grey: `{"from": 9, "to": 11}` |
| `cards` | a real screenshot above the head: `{"image": "proof.png", "from": 3, "to": 6, "width": 620, "y": 240}` |
| `style` | `font` (an installed font), `size`, `big_size`, `color`, `edge`, `caption_y`, `big_y`, `max_words` |

An effect has to start and end inside one kept piece. A horizontal video keeps its full picture, with black bars.
