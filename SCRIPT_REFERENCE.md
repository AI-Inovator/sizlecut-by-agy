# Sizlecut — Script Reference

Exact interfaces for the built-in scripts. SKILL.md defines the workflow;
this file defines how each script is invoked. Script paths below start
at the installed skill folder (`~/.claude/skills/sizlecut` under Claude
Code, `~/.agents/skills/sizlecut` under Codex). Keep production records
in the project directory. Use absolute media paths when invoking scripts
from another directory.

**Python rule:** run every script with Sizlecut's own environment —
`<skill folder>/.venv/bin/python` (referred to as `PY` below).
Install NumPy in this environment for waveform verification.
Never system pip, never `--break-system-packages`.

## Production sequence

```
Set the length at intake and record it (target + source) in the project state.
Inventory and transcribe each episode; select and approve moments; identify branding.
Analyze the music and document its source and rights basis.
Extract and order the approved clips; build the reel, captions and cards.
Plan the music against the finished timeline, mix, then verify the alignment.
Render candidate exports from the mixed master; check both and finalize their music gate.
Deliver the gate-verified exports, then run and record the post-delivery review.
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
required by caption generation) and `transcript.txt`. Use a distinct
output directory per episode. Tries mlx-whisper
first, falls back to openai-whisper. The first run downloads the model.

## extract_clips.py — frame-accurate cuts

```
PY scripts/extract_clips.py <input_video> <clips.json> [--output-dir ./clips]
    [--project-dir <project>]
```
Intake gate: before cutting, the script checks the project state
(`--project-dir`, or discovered upward from the video, cut list or
output dir). `project_state.json` must record `target_duration_s` as a
positive finite number and `target_duration_source` as `"asked"` (the
owner was asked and answered, or accepted the default when asked) or
`"defaulted"` (the ~120 s default was recorded as defaulted because no
answer was obtained). Anything missing refuses with a nonzero exit and
nothing is cut — the reel's length is never silently assumed.
clips.json:
```json
{"clips": [{"start": 372.0, "end": 381.5, "name": "hook", "description": "..."}]}
```
Cuts are re-encoded (libx264 CRF 18) — frame-accurate, never stream copy.
A bare list of clip objects also works, and `label` is accepted in place
of `name`. Outputs `clip_<name>.mp4` (`clip_000.mp4`, `clip_001.mp4`, …
when a clip has no name) plus a `clips_manifest.json` in the output dir.
One clips.json per episode. An existing clip file is reused only when
its sidecar `.meta.json` proves it was cut from the same source file at
the same start/end; a changed source or changed timestamps re-extract.
Exit code is nonzero if any clip fails.

## build_reel.py — assembly

```
PY scripts/build_reel.py <clips_dir_or_manifest> <output.mp4>
    [--transition fade] [--crossfade 0.5] [--audio-curve tri] [--scale 1920:1080]
    [--clean-cuts 2,4]
```
For a multi-episode sequence, write an ordered JSON array from the per-
episode extraction manifests. Supply an absolute `path` for each clip.
This assembly manifest lists extracted files, while the separate
`edit_manifest.json` below maps the same sequence to transcript times.

```json
[{"path": "/project/clips/ep03/clip_hook.mp4"},
 {"path": "/project/clips/ep07/clip_guest.mp4"}]
```

Concatenates the ordered clips with xfade video crossfades and audio
crossfades. The only uniformity the script itself enforces is
audio presence: clips with and without audio tracks cannot be mixed —
normalize audio presence first. Mismatched resolution, framerate or
pixel format is NOT rejected at build; normalize outliers first,
because a mismatch fails loudly downstream instead. `--clean-cuts` lists transition
numbers (1 = the join between clip 1 and clip 2) to render as clean hard
cuts instead of crossfades — use them where a crossfade would smear
dialogue; groups between clean cuts are crossfaded internally and then
joined with hard cuts. A single clip is re-encoded straight through.
Exit code is nonzero on any failure.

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
clip lands in the assembled reel, after transition overlaps. Start the
first clip at zero. For each following clip, add the preceding clip's
duration minus the actual overlap at that join (zero for a clean cut).
Transcript paths here resolve from the edit manifest's directory. The script
extracts the words inside each range and re-times them onto the reel
timeline. Captions are grouped to ≤ ~84 characters and ≤ ~4.5 seconds.

Caption revision controls (the stage-15 feedback path — all optional,
combinable, on either input mode):
```
PY scripts/make_captions.py --manifest <edit_manifest.json>
    [--density sparse|standard|dense] [--max-chars N] [--max-dur SEC]
    [--reference-srt round-01/captions.srt] [--overrides overrides.json]
    [--output round-02/captions.srt]
```
- `--density` presets: `sparse` = fewer, longer cues (126 chars / 6.5 s),
  `standard` = the defaults above, `dense` = more, shorter cues
  (56 chars / 3.0 s). `--max-chars` / `--max-dur` override the preset.
- `--overrides` takes a wording-overrides JSON recorded from the user's
  feedback:
  ```json
  {"cues":    {"3": "Replacement wording for cue 3", "5": ""},
   "replace": {"old phrase": "new phrase"},
   "match":   [{"match": "words the cue contains", "text": "new wording"},
               {"start": 12.3, "text": "new wording"}]}
  ```
  For a revision, pass the actual SRT the owner reviewed, on the
  pre-card timeline, to `--reference-srt`. Write a different output
  file and keep the reviewed copy. `cues` keys then address its 1-based
  cue numbers before regrouping. An empty text deletes that whole cue.
  A `match` selector can use displayed wording, its start within 0.75 s,
  or both to identify one reviewed cue. An ambiguous or missing match
  fails. `replace` applies a literal phrase change across line breaks or
  regrouped words. Whole-cue edits retain their reviewed times and the
  owner's exact replacement. Without density or size overrides, a
  reference preserves the reviewed layout. Without a reference, cue
  numbers refer to the newly generated cue list. Use the latest
  delivered SRT for the next round.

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
  "captions": {"placement": "bottom", "font_size": 20},
  "punch_ins": [{"start": 12.0, "end": 15.0, "zoom": 1.1}]
}
```
- `logo` is optional; omit it for a text-only card.
- `captions` is optional and styles the burned-in captions (the stage-15
  placement path): `placement` is `bottom` (default), `lower_third`,
  `center` or `top`; `font_size` is the libass size (default 20);
  `margin_v` is an explicit vertical margin in pixels and overrides the
  placement's default.
- All timestamps are on the assembled reel's timeline (before cards);
  the script shifts captions by the intro duration automatically.
- Punch-in zoom: 1.08–1.15 is the tasteful range.
- Captions named in finish.json are mandatory: if the SRT is missing
  or the burn-in fails (for example an FFmpeg build without the
  subtitles filter), the script exits nonzero and produces no output —
  repair the cause and re-run; an uncaptioned file is never produced
  silently.
- Run BEFORE mix_audio.py so the music bed spans the cards.

## analyze_music.py — measured analysis, timing plan, alignment check

```
PY scripts/analyze_music.py analyze <track.mp3> [<track.mp3> ...]
    [--json MUSIC_ANALYSIS.json]
PY scripts/analyze_music.py plan --track <track.mp3>
    --manifest edit_manifest.json [--intro 2.5] [--outro 3.5]
    [--reel-duration <sec>] [--music-start <sec>] [--target-peak <sec>]
    [--exclude-section <start:end> ...] [--out MUSIC_PLAN.json]
PY scripts/analyze_music.py verify --export <mixed_master.mp4>
    --plan MUSIC_PLAN.json --track <track.mp3>
    [--out MUSIC_ALIGNMENT.json] [--tolerance 0.10]
```
Analysis uses FFmpeg. Waveform verification also uses NumPy in the installed environment. `analyze` measures each candidate track: duration,
tempo (autocorrelation BPM with confidence), beat grid (period and phase),
loudness (overall and loudest-minute RMS), crest factor, dynamics spread,
onset density, energy arc and peak-window position, plus a `sizzle`
verdict (tempo, energy, onsets, dynamics — all four must pass). This is
the evidence stage 7 chooses by; library tags are not evidence.
`plan` reads the edit manifest's cut points (shifted onto the finished
timeline by the intro card length) and chooses the music start offset
that best lands beats on the cuts and the track's energy peak on the
reel's peak segment; the plan records the cold-start baseline distances
beside the planned ones, the track's SHA-256, and `peak_ok` — whether
the peak actually landed on the reel's peak segment. Owner-directed
constraints are honored: `--music-start` forces the offset,
`--target-peak <reel-sec>` requires the track's peak within 1.5 s of
that reel time (the plan command fails if no offset can), and
`--exclude-section <start:end>` keeps a track section out of the bed.
`verify` measures the finished mix itself —
cross-correlating the music-dominant card windows against the planned
track section — and writes MUSIC_ALIGNMENT.json with the measured phase
error, the before/after beat-to-cut numbers, and the SHA-256 of the
track, the exact plan file and the measured master. Every measured window must be within
tolerance on its own (errors never average out). Exit 0 only when the
alignment passes.

## mix_audio.py — music bed

```
PY scripts/mix_audio.py <video> <music_file> <output.mp4>
    [--bg-volume 0.12] [--speech-boost 1.8] [--intro-volume 0.7]
    [--intro-duration 5] [--fade-duration 3] [--outro-fade 5] [--bg-end <sec>]
    [--music-start <sec>] [--duck-threshold 0.04] [--duck-ratio 8]
    [--no-ducking] [--project-dir <project>]
```
Preconditions, enforced in code (stage 12): the script refuses with a
nonzero exit and renders nothing unless, in the project directory
(`--project-dir`, or discovered upward from the video), `MUSIC_LICENSE.md`
exists (project root or `exports/`) and documents this exact track by
SHA-256; `MUSIC_STATUS.json` is `SELECTED` or `MIXED_UNVERIFIED` with a
selection record whose `track_sha256` matches the music file and whose
`analysis_passed` is true; and `MUSIC_PLAN.json` exists, names this exact
track by SHA-256, and its `music_start_s` matches `--music-start`.
On success the mixer records the mixed master (`mixed_master.file` /
`mixed_master.sha256`) in `MUSIC_STATUS.json`; candidate exports must
be rendered from exactly that file.
Sidechain-ducks the music under speech (a true sidechain compressor
keyed on the dialogue, on top of the intro/background/outro envelope;
`--no-ducking` turns it off), loops/trims it to the video
length, fades both ends. `--bg-end` defaults to the end of the video —
leave it unset for a full-length bed. `--music-start` is the offset from
the analyze_music.py timing plan (stage 12): the bed starts that far into
the track, and the track loops if the remaining length cannot cover the
video. Never mix without it when a plan exists. Exit code is nonzero
when the mix fails.

## verify_music.py — pre-delivery music gate

```
PY scripts/verify_music.py --project-dir <project> --finalize
    --master <mixed_master.mp4> --dialogue-only <finished_premix_with_cards.mp4>
    --export <youtube.mp4> --export <instagram.mp4>
```

Use both standard exports to finalize. The initial state must be
`MIXED_UNVERIFIED` or `VERIFIED`. Only a passing pair may promote a pending
run to `VERIFIED`. Omit `--finalize` to recheck a verified run. A successful
single-file diagnostic does not set `delivery_ready`. Deliver only when
`MUSIC_VERIFICATION.json` has both `pass` and `delivery_ready` true and the
export hashes still match. Any failed check requires repair and a fresh run.

The gate hashes and remeasures the selected file, checks its analysis and
active style and tempo preferences, and reproduces both timing windows on
the current master. It checks each export receipt, both audio channels
against the master, and the selected waveform on the intro, outro, and in
successive dialogue-body windows after fitting out the premix dialogue.
The plan, master, and each export must fit `project_state.json.target_duration_s`.
For each file the gate measures the container playing time, the span from
the earliest stream start to the latest stream end, and both stream lengths.
Each must be within the smaller of 5 seconds and 5% of the chosen target.
The two streams must start within 0.10 seconds and end within 0.15 seconds
of each other. The container time and the stream span must agree within
0.15 seconds. The report records the start and end of each stream.
A project record without a target stops verification: the gate refuses
a missing `target_duration_s` — the length is never silently assumed —
and it also refuses a record whose `target_duration_source` is not
`"asked"` or `"defaulted"`. A missing
project record stops verification. A target that is present must be a positive
finite JSON number.

Record `track.title`, `track.file`, and `selection.method` (`agent`,
`generated`, or `user_supplied`), plus `selection.analysis_file`,
`selection.analysis_passed: true` and `selection.track_sha256`. Use
`selection.applied_profile` for one active profile or `applied_profiles`
for a list. Stage 7 reads the active styles and directions in
`project_state.json.music_preferences`.

**Profile vocabulary — the only values `applied_profile` /
`applied_profiles` (and the `styles` / `directions` lists in
`music_preferences`) may take.** These are the canonical names exactly
as `analyze_music.py` accepts them; anything else fails the gate with
`unknown music profile`. Matching is case-insensitive and treats
hyphens, slashes and commas as spaces.

- Default: `default` (alias: `sizzle`)
- Styles: `dance`, `hip hop`, `electronic`, `electro`, `cinematic`,
  `rock`, `pop`, `country`, `funk`, `jazz`, `ambient`, `acoustic`,
  `soul`, `classical`
- Directions: `more upbeat dance`, `more energy bigger`,
  `calmer lighter`, `more cinematic`, `funkier groovier`,
  `more modern electronic`, `more classic organic`

Accepted aliases (normalized to the canonical name): `hiphop` →
`hip hop`; `soul r&b`, `r&b` → `soul`; `more upbeat`,
`more upbeat dance style` → `more upbeat dance`; `more energy`,
`bigger` → `more energy bigger`; `calmer`, `lighter` →
`calmer lighter`; `funkier`, `groovier` → `funkier groovier`;
`more modern` → `more modern electronic`; `more classic` →
`more classic organic`. A profile entry may also be an object
`{"name": <canonical name>}`; `jazz` additionally accepts a
`swing_review` listening note and `hip hop` a `trap_review` note,
which the reference's exceptions require. Record canonical names in
the state files so the gate, the docs and the code agree. For a relative tempo request,
save the rejected audio before replacing it and record the comparison in
`relative_tempo`. Set `direction` to `faster` or `slower`, `previous_bpm`
to the rejected file’s measured tempo, `previous_track_file` to its saved
path, and `previous_track_sha256` to its digest from the prior verified
selection. The gate remeasures both files and compares their full-precision
BPMs. The recorded prior BPM may be rounded to one decimal place. For an
older comparison containing only a number, recover the prior audio and digest
from the project before rechecking it.

**Owner-supplied license record.** Write these five fields to
`exports/MUSIC_LICENSE.md`, each on its own line. Fill in the actual
title, file digest and date. `Rights` is the only rights field for this
source. An optional heading, artist name or credit (`Artist`, `Credit`,
`Attribution`) may be included. Keep other notes outside this record.
Omit license, clearance and platform-permission claims. A track title
can contain any of those words.

```text
Track: <same title as track.title>
Track SHA-256: <64-character digest of selected audio file>
Source: user-supplied at her direction
Rights: not verified
Date: <YYYY-MM-DD>
```

For an agent-sourced track, use `Track`, `Track SHA-256`, `Artist`,
`Source`, `Track URL`, `License`, `License URL`, `Date checked`
(YYYY-MM-DD), `Attribution`, `Monetization`, `Content ID` and
`Restrictions`. Include a separate field for each of `Synchronization`,
`Trimming`, `Commercial promotional use`, `YouTube` and `Instagram`
with value `permitted` only after verifying that use. For generated
tracks also record `Service`, `Plan tier` and `Generation prompt`.
A provider `Generation ID` may replace the track URL. The operator checks
the underlying grant and credit terms. The gate validates the written record.

## export_platforms.py — platform exports

```
PY scripts/export_platforms.py <input_video> <platform> --candidates [--output-dir .]
    [--project-dir <project>]
PY scripts/export_platforms.py <input_video> <platform> [--output-dir .]
    [--project-dir <project>]
PY scripts/export_platforms.py --list
```
Delivery is gated in code; both modes require the production project
(`--project-dir`, or discovered upward from the input video via
`MUSIC_STATUS.json`) and refuse outside one.

- `--candidates` (stage 13): renders candidate exports for the
  stage-14 gate. Requires `MUSIC_STATUS.json` state `MIXED_UNVERIFIED`
  or `VERIFIED` — a dialogue-only or unmixed reel cannot be exported
  at all. Receipts are stamped `"candidate": true`; candidates are not
  deliverables.
- Default (delivery): produces the deliverable export only when
  `MUSIC_VERIFICATION.json` shows `pass` and `delivery_ready` true,
  `MUSIC_STATUS.json` is `VERIFIED`, and the record's `master_sha256`
  matches the input video. The file delivered is the exact
  gate-verified candidate bytes for that platform, hash-checked
  against the verification record — never a fresh unchecked render —
  and its receipt is re-stamped `"candidate": false`. Delivery also
  re-measures those exact bytes before placing them: the video and
  audio stream durations, the stream span and the container duration
  must each fit `project_state.json`'s `target_duration_s` within the
  smaller of 5 seconds and 5% of the target (the same tolerance the
  stage-14 gate uses), with the streams starting and ending together;
  an off-length file refuses delivery even against a passing record.
  A platform the passed gate did not verify refuses: render it as a
  candidate and include it in a fresh gate run.

Standard deliverables: `youtube-1080` (1920×1080) and `instagram-reels`
(1080×1920, full chosen duration). Other presets (youtube-4k, instagram-feed, tiktok,
linkedin, twitter) only on request. Wide presets letterbox; vertical
presets scale-and-pad — aspect is always preserved, never stretched.
All exports use libx264, AAC, yuv420p and faststart. The exporter writes
`<output.mp4>.source.json` containing the preset, master hash, export hash
and candidate flag.
Preset duration guidance never trims the local master.

## review.py — post-delivery review record (stage 15)

```
PY scripts/review.py begin  --project-dir <project>
PY scripts/review.py record --project-dir <project> --answers <answers.json>
PY scripts/review.py check  --project-dir <project>
```
`begin` opens a review round in `REVIEW.json` — only when
`MUSIC_VERIFICATION.json` shows `pass` and `delivery_ready` true — and
prints the four stage-15 questions (overall, captions, music, music
clipping/placement) exactly as written in SKILL.md. Ask them, wait for
her answers, then `record` them: answers.json is an object keyed by
`overall`, `captions`, `music`, `music_clipping_placement`, each
`{"happy": true|false, "notes": "<her words>"}` — all four required.
The round closes `complete` only when all four are happy, otherwise
`changes_requested`; the music answers are mirrored into
`MUSIC_STATUS.json`'s `verdict` and a summary into `project_state.json`.
`check` is the closure gate: exit 0 only when `REVIEW.json` exists,
its status is `complete`, its final round records her happy on all
four questions, AND every state file that completion relies on is
present and consistent — `MUSIC_VERIFICATION.json` (pass and
delivery_ready true), `MUSIC_STATUS.json` at `VERIFIED`, the project
state's review summary agreeing with `REVIEW.json`, and a delivered
(non-candidate) export on disk for every gate-verified platform whose
receipt and actual bytes still match the verification record's hash.
Deleting or corrupting any of those after delivery fails the check. A
production cannot be marked complete without it.

**Resuming an interrupted production.** Read `project_state.json` and
`MUSIC_STATUS.json` first and re-enter at the first incomplete stage,
reusing verified artifacts. The later-stage scripts check their
prerequisite state before working: `extract_clips.py` requires the
stage-1 project state (with the recorded target and its source),
`mix_audio.py` requires the stage-7 music state, license record and
stage-12 timing plan, and `export_platforms.py` requires the project
state for its delivery measurement. A missing prerequisite refuses
with a message naming the stage whose state is missing and the stage
to resume from — follow it instead of reconstructing state by hand.
