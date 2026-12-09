#!/usr/bin/env python3
"""Apply the branded Sizlecut finish to an assembled reel — built in, no
extra skills or installs required.

Adds, using only FFmpeg:
  - an intro title card (podcast name, tagline, optional logo, brand color)
  - an outro card (podcast name, call-to-action lines)
  - punch-ins: brief zooms on chosen beats of the reel
  - burned-in captions from an SRT (see make_captions.py), shifted to match
    the intro card

Usage: python scripts/finish_reel.py <reel.mp4> <finish.json> [--output finished.mp4]

finish.json:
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

The optional "captions" object styles the burned-in captions (used by the
stage-15 caption revision path):
  - "placement": "bottom" (default, just above the lower edge),
    "lower_third" (sitting in the lower third of the frame),
    "center" (middle of the frame), or "top".
  - "font_size": libass font size (default 20).
  - "margin_v": explicit vertical margin in pixels; overrides the
    placement's default margin.

Notes:
  - All timestamps (captions, punch-ins) are on the REEL's timeline, before
    cards are added; this script shifts captions by the intro duration.
  - Run this BEFORE mix_audio.py so the music bed spans the cards too.
  - Captions named in finish.json are mandatory: if the SRT is missing or
    the burn-in fails, the script exits nonzero and produces no output —
    an uncaptioned reel is never silently delivered as finished.
"""

import subprocess
import json
import math
import re
import shutil
from fractions import Fraction
from pathlib import Path
import os
import argparse
import tempfile

FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/Library/Fonts/Arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


# placement -> (alignment, default MarginV as a fraction of height
# or an absolute pixel value when the fraction is None)
# NOTE on the alignment numbers: the subtitles filter converts the SRT
# internally to an SSA-format script, and libass reads alignment in the
# legacy SSA numbering — measured on rendered frames (FFmpeg + libass):
# 2 = bottom-center, 6 = top-center, 10 = middle-center. (In ASS numpad
# numbering those would be 2, 8 and 5; do not "fix" them — with SRT input
# the numpad values land in the wrong places.)
CAPTION_PLACEMENTS = {
    "bottom": (2, None, 36),
    "lower_third": (2, 0.24, None),
    "center": (10, None, 0),
    "top": (6, None, 36),
}


def caption_style(captions_cfg, height):
    """Build the libass force_style string from the finish.json captions config."""
    cfg = captions_cfg or {}
    placement = str(cfg.get("placement", "bottom")).lower()
    if placement not in CAPTION_PLACEMENTS:
        print(f"[WARN] Unknown caption placement '{placement}' — using 'bottom'.")
        placement = "bottom"
    alignment, margin_frac, margin_abs = CAPTION_PLACEMENTS[placement]
    if cfg.get("margin_v") is not None:
        margin_v = int(cfg["margin_v"])
    elif margin_frac is not None:
        margin_v = int(round(height * margin_frac))
    else:
        margin_v = margin_abs
    font_size = int(cfg.get("font_size", 20))
    if font_size <= 0 or margin_v < 0:
        raise ValueError("Caption font size must be positive and margin must be nonnegative")
    # FFmpeg's SRT-to-ASS conversion has PlayResY=288, even for a 1080p video.
    margin_v = round(margin_v * 288 / height)
    return ("FontSize=%d,PrimaryColour=&HFFFFFF,OutlineColour=&H80000000,"
            "BorderStyle=1,Outline=2,Shadow=0,Alignment=%d,MarginV=%d"
            % (font_size, alignment, margin_v))


def find_font():
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            return path
    return None


def probe(path):
    result = subprocess.run(["ffprobe", "-v", "error", "-of", "json", "-show_streams",
                             "-show_format", str(path)], capture_output=True, text=True)
    if result.returncode:
        raise ValueError(f"Cannot probe {path}: {result.stderr.strip()}")
    data = json.loads(result.stdout)
    video = next((s for s in data.get("streams", []) if s["codec_type"] == "video"), None)
    if video is None:
        raise ValueError(f"No video stream in {path}")
    rate = Fraction(video["r_frame_rate"])
    duration = float(video.get("duration", data["format"].get("duration", 0)))
    if not math.isfinite(duration) or duration <= 0 or rate <= 0:
        raise ValueError(f"Invalid video duration or frame rate in {path}")
    return {"w": video["width"], "h": video["height"], "fps": str(rate), "duration": duration,
            "has_audio": any(s["codec_type"] == "audio" for s in data["streams"])}


def run(cmd, what, cwd=None):
    result = subprocess.run([str(x) for x in cmd], cwd=cwd, capture_output=True, text=True)
    if result.returncode:
        raise ValueError(f"{what} failed: {result.stderr[-800:]}")


def write_textfile(text, tmpdir, name):
    path = os.path.join(tmpdir, name)
    with open(path, "w") as f:
        f.write(text)
    return name


def make_card(spec, kind, w, h, fps, tmpdir, font):
    duration = float(spec.get("duration", 2.5 if kind == "intro" else 3.5))
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError(f"Invalid {kind} duration")
    color = spec.get("color", "0x101418")
    out = os.path.join(tmpdir, f"{kind}.mp4")
    title = spec.get("title", "")
    filters = []
    logo = spec.get("logo")
    inputs = ["-f", "lavfi", "-i", f"color=c={color}:s={w}x{h}:r={fps}:d={duration}",
              "-f", "lavfi", "-i", f"anullsrc=r=48000:cl=stereo:d={duration}"]
    title_y = "h*0.44"
    if logo:
        inputs += ["-i", logo]
        filters.append(f"[2:v]scale='min({int(w*0.32)},iw)':-1[logo]")
        filters.append(f"[0:v][logo]overlay=(W-w)/2:H*0.14[base]")
        title_y = "h*0.56"
    else:
        filters.append("[0:v]null[base]")
    font_arg = f":fontfile={font}" if font else ""
    cur = "[base]"
    if title:
        tf = write_textfile(title, tmpdir, f"{kind}_title.txt")
        nxt = f"[{kind}t]"
        filters.append(f"{cur}drawtext=expansion=none:textfile={tf}{font_arg}:fontcolor=white:fontsize={int(h*0.075)}:x=(w-text_w)/2:y={title_y}{nxt}")
        cur = nxt
    sub_lines = []
    if kind == "intro" and spec.get("subtitle"):
        sub_lines = [spec["subtitle"]]
    if kind == "outro":
        sub_lines = spec.get("lines", [])
    y = 0.56 if (logo and title) else 0.44
    for i, line in enumerate(sub_lines):
        tf = write_textfile(line, tmpdir, f"{kind}_sub{i}.txt")
        nxt = f"[{kind}s{i}]"
        yy = f"h*{y + 0.11 + i*0.09:.2f}" if title else f"h*{0.44 + i*0.09:.2f}"
        filters.append(f"{cur}drawtext=expansion=none:textfile={tf}{font_arg}:fontcolor=0xCCCCCC:fontsize={int(h*0.042)}:x=(w-text_w)/2:y={yy}{nxt}")
        cur = nxt
    cmd = ["ffmpeg", "-y"] + inputs + [
        "-filter_complex", ";".join(filters),
        "-map", cur, "-map", "1:a",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-pix_fmt", "yuv420p", "-r", str(fps),
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-t", str(duration), out]
    run(cmd, f"{kind} card", cwd=tmpdir)
    return out


def apply_punch_ins(body, punch_ins, meta, tmpdir):
    rate = float(Fraction(meta["fps"]))
    nframes = round(meta["duration"] * rate)
    boundaries = {0, nframes}
    spans = []
    for p in punch_ins:
        s, e, zoom = float(p["start"]), float(p["end"]), float(p.get("zoom", 1.1))
        if not all(map(math.isfinite, (s, e, zoom))) or zoom < 1 or e <= s:
            raise ValueError("Punch-ins need increasing times and a zoom of at least 1")
        start = max(0, math.ceil(s * rate - 1e-8))
        end = min(nframes, math.ceil(e * rate - 1e-8))
        if start < end:
            spans.append((start, end, zoom))
            boundaries.update((start, end))
    if not spans:
        return body
    boundaries = sorted(boundaries)
    segments = list(zip(boundaries, boundaries[1:]))
    split = "".join(f"[s{i}]" for i in range(len(segments)))
    filters = [f"[0:v:0]split={len(segments)}{split}"]
    for i, (s, e) in enumerate(segments):
        zoom = next((z for start, end, z in spans if start <= s and e <= end), 1)
        transforms = [f"trim=start_frame={s}:end_frame={e}", "setpts=PTS-STARTPTS"]
        if zoom != 1:
            transforms += [f"scale=trunc(iw*{zoom}/2)*2:trunc(ih*{zoom}/2)*2",
                           f"crop={meta['w']}:{meta['h']}"]
        transforms.append("setsar=1")
        filters.append(f"[s{i}]" + ",".join(transforms) + f"[p{i}]")
    parts = "".join(f"[p{i}]" for i in range(len(segments)))
    filters.append(f"{parts}concat=n={len(segments)}:v=1:a=0[v]")
    out = tmpdir / "body_punched.mp4"
    cmd = ["ffmpeg", "-v", "error", "-xerror", "-y", "-i", body, "-filter_complex", ";".join(filters),
           "-map", "[v]", "-map", "0:a:0?", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
           "-pix_fmt", "yuv420p", "-r", meta["fps"], "-c:a", "copy", out]
    run(cmd, "punch-in render")
    return out


TIMES = re.compile(r"(\d+):([0-5]\d):([0-5]\d)[,.](\d{3})")


def millis(stamp):
    match = TIMES.fullmatch(stamp)
    if not match:
        raise ValueError(f"Invalid SRT timestamp {stamp!r}")
    h, m, s, ms = map(int, match.groups())
    return ((h * 60 + m) * 60 + s) * 1000 + ms


def read_srt(path, duration, rate):
    text = path.read_text(encoding="utf-8-sig").strip()
    if not text:
        raise ValueError("The requested captions file is empty")
    cues = []
    for number, block in enumerate(re.split(r"\n[ \t]*\n(?:[ \t]*\n)*", text), 1):
        lines = block.splitlines()
        if lines and lines[0].strip().isdigit():
            lines = lines[1:]
        if not lines or "-->" not in lines[0]:
            raise ValueError(f"Missing timing line in SRT cue {number}")
        left, right = lines[0].split("-->", 1)
        end_fields = right.strip().split(maxsplit=1)
        if not end_fields:
            raise ValueError(f"Missing end time in SRT cue {number}")
        start, end = millis(left.strip()), millis(end_fields[0])
        words = "\n".join(lines[1:]).strip()
        if not words or not re.sub(r"<[^>]*>|\{\\[^}]*\}", "", words).strip():
            raise ValueError(f"SRT cue {number} has no caption text")
        if start >= end or start >= round(duration * 1000) or end > round(duration * 1000 + 1000 / rate):
            raise ValueError(f"SRT cue {number} falls outside the {duration:g}s body or has an empty duration")
        # Every requested cue must have at least one presentation frame before the next card.
        end = min(end, round(duration * 1000))
        if math.ceil(start * rate / 1000 - 1e-8) >= math.ceil(end * rate / 1000 - 1e-8):
            raise ValueError(f"SRT cue {number} has no visible frame")
        suffix = " " + end_fields[1] if len(end_fields) > 1 else ""
        cues.append((start, end, suffix, words))
    return cues


def shift_srt(cues, offset, tmpdir):
    def fmt(t):
        h, t = divmod(t, 3600000)
        m, t = divmod(t, 60000)
        s, ms = divmod(t, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
    intro_ms = round(offset * 1000)
    out = tmpdir / "captions_shifted.srt"
    blocks = [f"{i}\n{fmt(s+intro_ms)} --> {fmt(e+intro_ms)}{suffix}\n{words}\n"
              for i, (s, e, suffix, words) in enumerate(cues, 1)]
    out.write_text("\n".join(blocks), encoding="utf-8")
    return out


def resolve_asset(name, config_dir):
    if not isinstance(name, str) or not name.strip():
        raise ValueError("A named finish asset needs a nonempty path")
    path = Path(name)
    local = config_dir / path
    if local.is_file():
        return local.resolve()
    if path.is_file():  # Older configurations used the invocation directory.
        return path.resolve()
    raise ValueError(f"Required finish asset missing: {local}")


def join_cards(pieces, fps, tmpdir):
    inputs, filters, mapped = [], [], []
    for i, piece in enumerate(pieces):
        meta = probe(piece)
        inputs += ["-i", piece]
        filters.append(f"[{i}:v:0]setsar=1,setpts=PTS-STARTPTS[v{i}]")
        if meta["has_audio"]:
            audio = f"[{i}:a:0]aformat=sample_rates=48000:channel_layouts=stereo,apad,"
        else:
            audio = "anullsrc=r=48000:cl=stereo,"
        filters.append(f"{audio}atrim=duration={meta['duration']:.9f},asetpts=PTS-STARTPTS[a{i}]")
        mapped.append(f"[v{i}][a{i}]")
    filters.append("".join(mapped) + f"concat=n={len(pieces)}:v=1:a=1[v][a]")
    out = tmpdir / "joined.mp4"
    run(["ffmpeg", "-v", "error", "-xerror", "-y", *inputs, "-filter_complex", ";".join(filters),
         "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
         "-pix_fmt", "yuv420p", "-r", fps, "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
         "-movflags", "+faststart", out], "card join")
    return out


def finish(video, config, output):
    cfg = json.loads(config.read_text(encoding="utf-8-sig"))
    meta = probe(video)
    font = find_font()
    rate = float(Fraction(meta["fps"]))
    cues = None
    if "captions_srt" in cfg:
        cues = read_srt(resolve_asset(cfg["captions_srt"], config.parent), meta["duration"], rate)
    for kind in ("intro", "outro"):
        card = cfg.get(kind) or {}
        if card.get("logo"):
            card["logo"] = str(resolve_asset(card["logo"], config.parent))
    if video == output:
        raise ValueError("The finished reel must have a different path from the assembled input")
    with tempfile.TemporaryDirectory(prefix=".sizlecut-finish-", dir=output.parent) as temp:
        tmpdir = Path(temp)
        body = video
        if cfg.get("punch_ins"):
            body = apply_punch_ins(body, cfg["punch_ins"], meta, tmpdir)
        pieces = []
        intro_duration = 0.0
        if cfg.get("intro"):
            intro = make_card(cfg["intro"], "intro", meta["w"], meta["h"], meta["fps"], tmpdir, font)
            intro_duration = probe(intro)["duration"]
            pieces.append(intro)
        pieces.append(body)
        if cfg.get("outro"):
            pieces.append(make_card(cfg["outro"], "outro", meta["w"], meta["h"], meta["fps"], tmpdir, font))
        joined = join_cards(pieces, meta["fps"], tmpdir) if len(pieces) > 1 else body
        staged = tmpdir / "finished.mp4"
        if cues is not None:
            shifted = shift_srt(cues, intro_duration, tmpdir)
            style = caption_style(cfg.get("captions"), meta["h"])
            run(["ffmpeg", "-v", "error", "-xerror", "-y", "-i", joined,
                 "-vf", f"subtitles={shifted.name}:force_style='{style}'",
                 "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
                 "-c:a", "copy", "-movflags", "+faststart", staged], "Caption burn-in", cwd=tmpdir)
        else:
            shutil.copyfile(joined, staged)
        final = probe(staged)
        os.replace(staged, output)
    print(f"[done] {output} — {final['duration']:.1f}s, {final['w']}x{final['h']}")


def main():
    parser = argparse.ArgumentParser(description="Apply the branded Sizlecut finish to a reel")
    parser.add_argument("video", type=Path, help="Assembled reel before music")
    parser.add_argument("finish", type=Path, help="finish.json config")
    parser.add_argument("--output", type=Path, default=Path("finished.mp4"))
    args = parser.parse_args()
    try:
        finish(args.video.resolve(), args.finish.resolve(), args.output.resolve())
    except (OSError, ValueError, TypeError, KeyError, ZeroDivisionError) as exc:
        parser.exit(1, f"[ERROR] {exc}\n")


if __name__ == "__main__":
    main()
