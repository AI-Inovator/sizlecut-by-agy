# Sizlecut — Script Reference

Exact interfaces for the built-in scripts. SKILL.md defines the workflow;
this file defines how each script is invoked. All paths below are relative
to the installed skill folder (`~/.claude/skills/sizlecut`).

**Python rule:** run every script with Sizlecut's own environment —
`~/.claude/skills/sizlecut/.venv/bin/python` (referred to as `PY` below).
Never system pip, never `--break-system-packages`.

## Production sequence

```
analyze → transcribe → (select, approve) → extract → manifest
→ build_reel → make_captions → finish_reel → mix_audio → export ×2 → verify
```

## analyze_video.py — episode metadata

```
PY scripts/analyze_video.py <input_video>
```
Prints duration, resolution, codec, framerate, bitrate and rotation to
stdout. Run once per episode at inventory.

## transcribe.py — Whisper transcription

```
PY scripts/transcribe.py <input_video> [--model large-v3-turbo] [--output-dir .]
```
Produces in the output dir: `transcript.json` (word-level timestamps —
required by caption generation) and `transcript.txt`. Tries mlx-whisper
first, falls back to openai-whisper. The first run downloads the model.

## extract_clips.py — frame-accurate cuts

```
PY scripts/extract_clips.py <input_video> <clips.json> [--output-dir ./clips]
```
clips.json:
```json
{"clips": [{"start": 372.0, "end": 381.5, "name": "hook", "description": "..."}]}
```
Cuts are re-encoded (libx264 CRF 18) — frame-accurate, never stream copy.
Outputs `clip_000.mp4`, `clip_001.mp4`, … plus a `clips_manifest.json` in
the output dir. One clips.json per episode.

## build_reel.py — assembly

```
PY scripts/build_reel.py <clips_dir_or_manifest> <output.mp4>
    [--transition fade] [--crossfade 0.5] [--audio-curve tri] [--scale 1920:1080]
```
Concatenates the ordered clips with xfade video crossfades and audio
crossfades. All clips must share resolution, framerate, pixel format and
audio layout — normalize outliers first.

## make_captions.py — timeline-aligned captions

Single file (timestamps already on the target timeline):
```
PY scripts/make_captions.py <transcript.json> [--output captions.srt]
```
From an edit manifest (the standard production path):
```
PY scripts/make_captions.py --manifest <edit_manifest.json> [--output captions.srt]
```
edit_manifest.json — written by Claude at the cut stage:
```json
{"clips": [{"transcript": "ep03/transcript.json",
            "start": 372.0, "end": 381.5, "timeline_start": 0.0},
           {"transcript": "ep07/transcript.json",
            "start": 88.2, "end": 97.0, "timeline_start": 9.0}]}
```
`start`/`end` are source-episode seconds; `timeline_start` is where the
clip lands in the assembled reel, after transition overlaps. The script
extracts the words inside each range and re-times them onto the reel
timeline. Captions are grouped to ≤ ~84 characters and ≤ ~4.5 seconds.

## finish_reel.py — branded finish (built in)

```
PY scripts/finish_reel.py <assembled_reel.mp4> <finish.json> [--output finished.mp4]
```
finish.json:
```json
{
  "intro":  {"title": "Pair-A-Docs", "subtitle": "Best moments, Season 1",
             "logo": "assets/logo.png", "color": "0x101418", "duration": 2.5},
  "outro":  {"title": "Pair-A-Docs",
             "lines": ["New episodes every Friday", "Follow @pairadocs"],
             "color": "0x101418", "duration": 3.5},
  "captions_srt": "captions.srt",
  "punch_ins": [{"start": 12.0, "end": 15.0, "zoom": 1.1}]
}
```
- `logo` is optional; omit it for a text-only card.
- All timestamps are on the assembled reel's timeline (before cards);
  the script shifts captions by the intro duration automatically.
- Punch-in zoom: 1.08–1.15 is the tasteful range.
- If the FFmpeg build lacks the subtitles filter, the script warns and
  delivers the video without burned captions — repair the FFmpeg install
  and re-run; do not ship the uncaptioned file as complete.
- Run BEFORE mix_audio.py so the music bed spans the cards.

## mix_audio.py — music bed

```
PY scripts/mix_audio.py <video> <music_file> <output.mp4>
    [--bg-volume 0.12] [--speech-boost 1.8] [--intro-volume 0.7]
    [--intro-duration 5] [--fade-duration 3] [--outro-fade 5] [--bg-end <sec>]
```
Sidechain-ducks the music under speech, loops/trims it to the video
length, fades both ends. `--bg-end` defaults to the end of the video —
leave it unset for a full-length bed.

## verify_music.py — pre-delivery music gate

```
PY scripts/verify_music.py --project-dir <project_dir> --export <file.mp4>
    [--export <file.mp4> ...] [--dialogue-only <premix_reel.mp4>]
    [--master <mixed_master.mp4>]
```
Checks MUSIC_LICENSE.md's required fields (track, artist, library, license,
date checked, YouTube and Instagram use), the MUSIC_STATUS.json approval
record and track file (must exist, decode, and be non-silent), and every
export's audio: streams present, non-silent audio across the intro-card
window, and — when the pre-mix reel is passed — measurable difference from
the dialogue-only audio. Writes MUSIC_VERIFICATION.json with per-check
results and each export's SHA-256 into the project dir. Exit 0 only when
every check passes. Run it after export_platforms.py, before delivery
(SKILL.md stage 14); any later change to an export invalidates its hash.

## export_platforms.py — platform exports

```
PY scripts/export_platforms.py <input_video> <platform> [--output-dir .]
PY scripts/export_platforms.py <input_video> --list
```
Standard deliverables: `youtube-1080` (1920×1080) and `instagram-reels`
(1080×1920, max 180s). Other presets (youtube-4k, instagram-feed, tiktok,
linkedin, twitter) only on request. Wide presets letterbox; vertical
presets scale-and-pad — aspect is always preserved, never stretched.
All exports: libx264, AAC, yuv420p, faststart.
