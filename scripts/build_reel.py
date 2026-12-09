#!/usr/bin/env python3
"""Assemble an ordered clip manifest or directory with crossfades and clean cuts.

Usage: build_reel.py <clips_dir_or_manifest> <output> [--crossfade 0.5]
       [--transition fade] [--audio-curve tri] [--scale 1920:1080]
       [--clean-cuts 2,4]
Transition 1 is the join between clips 1 and 2. A directory containing
clips_manifest.json uses that order; a directory without one uses filename order.
"""

import argparse
from fractions import Fraction
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile


def video_info(path):
    cmd = ["ffprobe", "-v", "error", "-show_streams",
           "-show_format", "-of", "json", str(path)]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode:
        raise ValueError(f"Cannot probe {path}: {result.stderr.strip()}")
    data = json.loads(result.stdout)
    streams = data.get("streams", [])
    video = next((s for s in streams if s["codec_type"] == "video"), None)
    if video is None:
        raise ValueError(f"No video in {path}")
    duration = float(video.get("duration", data["format"].get("duration", 0)))
    rate = Fraction(video.get("r_frame_rate", "0/1"))
    if duration <= 0 or not math.isfinite(duration) or rate <= 0:
        raise ValueError(f"No usable video duration or frame rate in {path}")
    return {"path": path, "duration": duration, "rate": rate,
            "has_audio": any(s["codec_type"] == "audio" for s in streams)}


def resolve_clip(path, manifest):
    target = Path(path)
    if target.is_absolute():
        return target
    local = manifest.parent / target
    if local.is_file():
        return local
    # Older extractors included the output directory in each path, relative to the
    # invocation's working directory. Resolve that form when the directory moved.
    if target.parent.name == manifest.parent.name:
        legacy = manifest.parent / target.name
        if legacy.is_file():
            return legacy
    return target if target.is_file() else local


def load_clips(source):
    source = Path(source).resolve()
    if source.is_dir():
        manifest = source / "clips_manifest.json"
        if manifest.is_file():
            source = manifest
        else:
            paths = sorted(source.glob("clip_*.mp4"))
            if not paths:
                raise ValueError(f"No clips in {source}")
            return [video_info(path) for path in paths]
    if not source.is_file() or source.suffix.lower() != ".json":
        raise ValueError(f"Expected an ordered manifest or clips directory: {source}")
    entries = json.loads(source.read_text(encoding="utf-8-sig"))
    if not isinstance(entries, list) or not entries:
        raise ValueError("The clips manifest must be a nonempty list")
    return [video_info(resolve_clip(entry["path"], source)) for entry in entries]


def build(clips, output, crossfade, transition, curve, scale, clean):
    inputs = []
    for clip in clips:
        inputs.extend(["-i", str(clip["path"])])
    command = ["ffmpeg", "-v", "error", "-xerror", "-y", *inputs]
    if len(clips) == 1:
        command += ["-map", "0:v:0", "-map", "0:a:0?"]
        if scale:
            command += ["-vf", f"scale={scale}:flags=lanczos"]
    else:
        has_audio = clips[0]["has_audio"]
        if any(clip["has_audio"] != has_audio for clip in clips):
            raise ValueError("Normalize audio tracks before assembling clips with and without audio")
        # Set each decoder's local clock to zero. Trim/pad audio to the video
        # boundary so AAC priming and packet rounding do not shift later joins.
        filters = []
        for i, clip in enumerate(clips):
            d = clip["duration"]
            filters.append(f"[{i}:v:0]setpts=PTS-STARTPTS,fps={clip['rate']},settb=AVTB[v{i}]")
            if has_audio:
                filters.append(f"[{i}:a:0]aresample=48000,apad,atrim=duration={d:.9f},asetpts=PTS-STARTPTS[a{i}]")
        video, audio = "v0", "a0"
        duration = clips[0]["duration"]
        rate = clips[0]["rate"]
        for i in range(1, len(clips)):
            next_video, next_audio = f"vj{i}", f"aj{i}"
            if i in clean or crossfade == 0:
                inputs = f"[{video}][{audio}][v{i}][a{i}]" if has_audio else f"[{video}][v{i}]"
                outputs = f"[cut{i}][{next_audio}]" if has_audio else f"[cut{i}]"
                filters.append(f"{inputs}concat=n=2:v=1:a={int(has_audio)}{outputs}")
                filters.append(f"[cut{i}]fps={rate},settb=AVTB[{next_video}]")
                duration += clips[i]["duration"]
            else:
                if crossfade >= min(clips[i-1]["duration"], clips[i]["duration"]):
                    raise ValueError(f"Crossfade at join {i} must be shorter than both adjacent clips")
                offset = duration - crossfade
                filters.append(f"[{video}][v{i}]xfade=transition={transition}:duration={crossfade}:offset={offset:.9f}[{next_video}]")
                if has_audio:
                    filters.append(f"[{audio}][a{i}]acrossfade=d={crossfade}:c1={curve}:c2={curve}[{next_audio}]")
                duration += clips[i]["duration"] - crossfade
            video, audio = next_video, next_audio
        if scale:
            filters.append(f"[{video}]scale={scale}:flags=lanczos[vscaled]")
            video = "vscaled"
        command += ["-filter_complex", ";".join(filters), "-map", f"[{video}]", "-r", str(rate)]
        if has_audio:
            command += ["-map", f"[{audio}]"]
    command += ["-c:v", "libx264", "-preset", "slow", "-crf", "18", "-c:a", "aac",
                "-b:a", "192k", "-movflags", "+faststart", "-pix_fmt", "yuv420p", str(output)]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode:
        raise ValueError(f"FFmpeg failed: {result.stderr[-1000:]}")
    metadata = video_info(output)
    expected = (sum(c["duration"] for c in clips)
                - sum(crossfade for i in range(1, len(clips)) if i not in clean))
    if abs(metadata["duration"]-expected) > float(1 / metadata["rate"]) + .01:
        raise ValueError(f"Encoded video is {metadata['duration']:.3f}s, expected {expected:.3f}s")


def main():
    parser = argparse.ArgumentParser(description="Build a reel from ordered clips")
    parser.add_argument("source", help="Clips directory or manifest JSON")
    parser.add_argument("output", type=Path, help="Output video path")
    parser.add_argument("--crossfade", type=float, default=0.5)
    parser.add_argument("--transition", default="fade")
    parser.add_argument("--audio-curve", default="tri")
    parser.add_argument("--scale", help="Output dimensions, e.g. 1920:1080")
    parser.add_argument("--clean-cuts", help="Comma-separated 1-based join numbers")
    args = parser.parse_args()
    try:
        clips = load_clips(args.source)
        clean = {int(x) for x in args.clean_cuts.split(",")} if args.clean_cuts else set()
        if any(i < 1 or i >= len(clips) for i in clean):
            raise ValueError(f"Clean-cut numbers must be between 1 and {len(clips)-1}")
        if not math.isfinite(args.crossfade) or args.crossfade < 0:
            raise ValueError("Crossfade duration must be finite and nonnegative")
        output = args.output.resolve()
        if any(output == clip["path"].resolve() for clip in clips):
            raise ValueError("The reel output must differ from every source clip")
        with tempfile.TemporaryDirectory(prefix=".sizlecut-build-", dir=output.parent) as tmp:
            staged = Path(tmp) / ("reel" + (output.suffix or ".mp4"))
            build(clips, staged, args.crossfade, args.transition, args.audio_curve, args.scale, clean)
            os.replace(staged, output)
        print(f"[done] {output} ({len(clips)} clips)")
    except (OSError, ValueError, TypeError, KeyError, ZeroDivisionError) as exc:
        parser.exit(1, f"[ERROR] {exc}\n")


if __name__ == "__main__":
    main()
