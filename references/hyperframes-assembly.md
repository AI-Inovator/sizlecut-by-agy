# HyperFrames Assembly — Advanced Alternative Renderer (Not Required)

**The standard Sizlecut finish is built in.** `scripts/finish_reel.py`
renders the branded intro/outro cards, punch-ins and styled burned-in
captions for every standard production, using only FFmpeg — no additional
skills. Never present HyperFrames to the user as a missing piece, and never
describe the built-in finish as unavailable.

This document exists only for technical users who already run the
HyperFrames and media-use skills and explicitly ask to render the finish
through them instead. In that case the HyperFrames timeline assembly below
can substitute for finish_reel.py. It is an alternative renderer for the
same features — not an upgrade the standard workflow needs, and not a step
to recommend unprompted.

## What this path adds

- **Intro card (2–3s)**: the podcast's name and logo over its brand colors, with the episode-run tagline ("Best moments from Season 1"). Built from variables, so the same composition re-brands per podcast.
- **Outro card (3–4s)**: podcast name, where to listen/watch, and a subscribe/follow call to action.
- **Punch-ins**: on the strongest beats (the laugh line, the gasp, the quotable sentence), the clip scales in briefly — a subtle zoom that adds energy without cutting away.
- **Styled caption track**: captions generated from the Sizlecut transcript's word timestamps, styled to the podcast's branding, kept inside the title-safe area.
- **Music bed**: the sourced stock track (see stock-music.md) placed as its own audio track, ducked under speech, swelling under the intro/outro cards.
- **Timeline assembly**: every clip is a timed element on the composition timeline — the editor (or Claude) can re-time, re-order, and re-render deterministically.

## Inputs

1. The extracted clips from `extract_clips.py` (in energy order — see The Sizlecut Workflow in SKILL.md).
2. The per-episode transcripts with word timestamps (for the caption track and for choosing punch-in beats).
3. The podcast's branding: name, logo file (PNG/SVG — never redraw a logo; use the real file), brand colors, and the call to action for the outro.
4. The sourced stock music track (see stock-music.md).

## Steps

1. **Init the project** with the HyperFrames skill (`hyperframes init`), 1920×1080 at 30 fps for the YouTube master.
2. **Ingest media** with media-use: clips, logo, and music land in the project's `assets/` as local files.
3. **Build the root composition**: intro card scene → one scene per clip (or one timeline track of clips) → outro card scene. Set each clip's start/duration from the Sizlecut manifest; keep total runtime at about 2 minutes including cards.
4. **Add punch-ins**: pick 4–8 emphasis beats from the transcript; on each, animate the clip's scale (e.g. 1.0 → 1.08 and back) across the beat. Subtle is the point — if a punch-in is noticeable as an effect, it is too strong.
5. **Add the caption track**: one caption host holding every caption group, timed from the word timestamps, in the podcast's caption style.
6. **Place the music**: full volume under the intro card, ducked under speech, swelling under the outro — the same envelope shape as mix_audio.py, executed on the timeline.
7. **Check and review** with the HyperFrames check/snapshot flow; fix every error and look at the snapshots before rendering.
8. **Render locally** to the master MP4 when the preview is approved.
9. **Export the deliverables**: run Sizlecut's `export_platforms.py` on the master for `youtube-1080` (16:9) and `instagram-reels` (9:16). For Instagram, a native vertical HyperFrames composition (same scenes, 1080×1920) looks better than a center crop when the podcast's framing allows it — build it when time permits, and say which one was delivered.
10. **Verify**: ffprobe both outputs (duration, dimensions) and watch both through in full before delivering.

## Rules

- Show the podcast's real branding — its actual logo file and colors, never a redrawn approximation.
- Captions and key text stay inside the title-safe area; nothing important at the frame edges.
- No voiceover or extra graphics unless the user asked for them.
- The render is local and deterministic: same files in, same video out. Re-renders are cheap — iterate on the preview, not on the final.
