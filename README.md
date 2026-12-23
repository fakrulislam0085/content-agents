# 8 content agents for Claude Code

I wanted to start content creation 2 years ago, but I was afraid of video editing. So I built 8 agents in Claude Code. Each one has one job. This is the clean version of my own setup, so you can fill it with your story.

**None of them posts.** They hand the work back and you decide.

| Agent | Its job |
|---|---|
| **binge** | studies the posts you save and tells you which to make first |
| **mastermind** | plans your next 15 days from what is finished and what is missing |
| **magic** | picks the one effect that helps your video |
| **scissors** | edits your talking videos: cuts, captions, effects |
| **palette** | color grades videos and photos, you pick before or after |
| **picky** | checks a post before it goes out: facts, hook, look, private data |
| **receipts** | reads your numbers and tells you what to recreate |
| **snitch** | audits the whole setup and says what to fix |

## Install
You need [Claude Code](https://claude.com/claude-code). In Claude Code, type these two lines one by one:

```
/plugin marketplace add fakrulislam0085/content-agents
/plugin install content-agents@content-agents
```

Restart Claude Code (or type `/reload-plugins`). Then open Claude Code in an empty folder for your content and type:

```
/content-agents:setup
```

It asks who you are, who you make content for and how you write. The agents only use what you tell them.

**For video and color you also need:**
- [ffmpeg](https://ffmpeg.org/download.html)
- [Python](https://www.python.org/downloads/), then `pip install faster-whisper numpy pillow opencv-python`
- [yt-dlp](https://github.com/yt-dlp/yt-dlp) if binge should open links. Screenshots work too

The first edit downloads a speech model (about 500 MB). Cutting, captions and color run on your computer. Claude reads the words and looks at some frames.

## Try this first
- "Binge, which of these 3 posts should I make first?" and paste the links
- "Mastermind, plan my next 15 days"
- "Magic, pick an effect for this video", then "Scissors, edit it"
- "Palette, this clip looks grey"
- "Picky, check this post"
- "Receipts, here are my numbers" and paste a screenshot
- "Snitch, audit my setup"

## Good to know
- They are only as good as your `brand/` folder. When you correct something, say "save that in memory".
- Instagram often blocks links. Then give binge screenshots.
- The editor is for one person talking to a camera. Always listen to the result once.
- My own version has my rules, my numbers and a bigger editing tool. Those are not in here.

## Credits
The 56 effects in my carousel are by Vibha Ramprakash ([@vibha.in.progress](https://www.instagram.com/vibha.in.progress/)). They are not in this repo. Get them from [her repo](https://github.com/Vibha-Ramprakash/claude-video-effects) and read her licence: non-commercial use only. The other credits are in [THIRD_PARTY.md](THIRD_PARTY.md).

Made by Fakhrul, [@fakhrul.builds](https://www.instagram.com/fakhrul.builds). MIT licence: use it, change it, share it.
