# Sizlecut by AGY

**Turn a run of podcast episodes into one exciting two-minute sizzle reel.**

Sizlecut is a Claude skill. Give it a season of podcast episodes as MP4s — sixteen, say — and it transcribes every episode, reads across the whole run to find the strongest moments, cuts them frame-accurately, and assembles them into a single dynamic sizzle reel of about two minutes: hook first, energy throughout, a royalty-free stock music bed underneath, and finished exports for **YouTube (16:9)** and **Instagram (9:16)**.

It runs inside Claude on your own Mac. On Apple Silicon, transcription and rendering run locally at full speed — no server, no cloud rendering, and your episode files are never modified.

## The pipeline

1. **Analyze** — ffprobe metadata for every episode (duration, resolution, framerate).
2. **Transcribe** — Whisper with word-level timestamps, one transcript per episode (mlx-whisper on Apple Silicon).
3. **Select** — Claude reads all the transcripts as one body of material and picks the best beats across the whole run: the funniest line, the surprising claim, the emotional peak, the great guest moment. Roughly 110–125 seconds of clips, strongest moment first.
4. **Cut** — frame-accurate clip extraction by re-encoding (never sloppy keyframe cuts).
5. **Assemble** — two paths:
   - **Built-in FFmpeg path**: crossfade (xfade) transitions between clips, then the music mix.
   - **HyperFrames finishing path** (when the HyperFrames + media-use skills are installed alongside): clips on a timeline, branded **intro/outro cards** in the podcast's own name, logo and colors, **punch-ins** on the big beats, a **styled caption track** from the transcript, rendered locally to a finished MP4.
6. **Music** — a royalty-free stock track sourced online for the reel's energy, license-checked for commercial YouTube + Instagram use, ducked under speech and running the full length of the reel.
7. **Export** — platform presets: YouTube 1080p/4K, Instagram Reels (up to 3 minutes) and Feed, TikTok, LinkedIn, Twitter/X — all aspect-correct, faststart-enabled MP4s.

## Requirements

- Claude with skills support (e.g. Claude Code), on macOS
- ffmpeg 5+ with libx264 — `brew install ffmpeg`
- Python 3.10+
- Whisper: `pip install mlx-whisper` (Apple Silicon, recommended) — see `requirements.txt`; or `pip install openai-whisper`
- Optional: the HyperFrames and media-use skills, for the branded finishing path

## Install

Clone this repository into your Claude skills folder manually:

```bash
cd ~/.claude/skills
git clone https://github.com/AI-Inovator/sizlecut-by-agy sizlecut
```

Then ask Claude for a sizzle reel — the skill triggers on requests to edit episodes into a highlight or sizzle reel.

## Usage

> "Here are the 16 episodes of the podcast in this folder. Make me a two-minute sizzle reel for YouTube and Instagram — find music that makes it pop, and use the podcast's branding on the intro and outro cards."

Sizlecut will inventory and transcribe the episodes, propose the selected moments, cut and assemble the reel, source and clear the music, and deliver both exports — verifying each one before calling it done.

## What's in the box

- `SKILL.md` — the skill itself: principles, quick start, the Sizlecut workflow (many episodes → one reel), workflow router, anti-patterns, production checklist
- `scripts/` — analyze_video, transcribe, extract_clips, build_reel, mix_audio, export_platforms
- `references/` — ffmpeg filters, transcription guide, audio mixing, platform export specs, **stock music sourcing**, **HyperFrames assembly**
- `examples/` — a worked highlight-reel example

## Sizlecut improvements over the base editor

- Multi-episode sizzle workflow (transcribe everything, select across the run, order for energy)
- Stock music sourcing step with license checks and crediting
- Optional HyperFrames finishing path: branded cards, punch-ins, styled captions, timeline assembly
- Music bed now runs the full length of the video by default (previously it faded out at 25 seconds unless told otherwise)
- 16:9 export presets preserve aspect ratio with padding instead of stretching
- Instagram Reels export cap raised to 3 minutes, so a full 2-minute reel exports intact
- Clip labels are sanitized before becoming filenames

## Attribution

Based on [ai-video-editor](https://github.com/aacamara/ai-video-editor) by Aziz Camara, used under the MIT License. See `LICENSE`.

## License

MIT — see `LICENSE`.
