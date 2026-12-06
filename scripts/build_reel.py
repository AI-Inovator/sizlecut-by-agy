#!/usr/bin/env python3
"""Concatenate clips with xfade crossfade transitions.

Usage: python scripts/build_reel.py <clips_dir_or_manifest> <output> [options]

Options:
  --crossfade SECONDS    Crossfade duration (default: 0.5)
  --transition TYPE      xfade transition type (default: fade)
  --audio-curve TYPE     acrossfade curve type (default: tri)
  --scale WxH            Scale output (e.g., 1920:1080)

Examples:
  python scripts/build_reel.py ./clips/ reel.mp4
  python scripts/build_reel.py clips_manifest.json reel.mp4 --crossfade 1.0 --transition dissolve
  python scripts/build_reel.py ./clips/ reel_1080p.mp4 --scale 1920:1080
"""

import subprocess
import json
import sys
import os
import argparse
import glob


def get_duration(path):
    """Get video duration via ffprobe."""
    cmd = [
        "ffprobe", "-v", "quiet",
        "-print_format", "json",
        "-show_format", path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    data = json.loads(result.stdout)
    return float(data["format"]["duration"])


def load_clips(source):
    """Load clip files from manifest JSON or directory."""
    if os.path.isfile(source) and source.endswith(".json"):
        with open(source) as f:
            manifest = json.load(f)
        clips = []
        for entry in manifest:
            path = entry["path"]
            duration = entry.get("duration") or get_duration(path)
            clips.append({"path": path, "duration": duration})
        return clips

    if os.path.isdir(source):
        files = sorted(glob.glob(os.path.join(source, "clip_*.mp4")))
        if not files:
            print(f"Error: No clip_*.mp4 files found in {source}")
            sys.exit(1)
        return [{"path": f, "duration": get_duration(f)} for f in files]

    print(f"Error: {source} is not a valid manifest JSON or directory")
    sys.exit(1)


def build_xfade_reel(clips, output_path, crossfade=0.5,
                     transition="fade", audio_curve="tri", scale=None):
    """Concatenate clips with xfade crossfade transitions."""
    n = len(clips)
    if n < 2:
        print("Error: Need at least 2 clips for transitions")
        sys.exit(1)

    durations = [c["duration"] for c in clips]

    # Build input args
    inputs = []
    for c in clips:
        inputs.extend(["-i", c["path"]])

    # Build video xfade filter chain
    video_filters = []
    audio_filters = []
    cumulative = durations[0]

    for i in range(1, n):
        offset = cumulative - crossfade
        out_v = "[vout]" if i == n - 1 else f"[vfade{i}]"
        out_a = "[aout]" if i == n - 1 else f"[afade{i}]"

        if i == 1:
            video_filters.append(
                f"[0:v][1:v]xfade=transition={transition}:duration={crossfade}:offset={offset}{out_v}"
            )
            audio_filters.append(
                f"[0:a][1:a]acrossfade=d={crossfade}:c1={audio_curve}:c2={audio_curve}{out_a}"
            )
        else:
            video_filters.append(
                f"[vfade{i-1}][{i}:v]xfade=transition={transition}:duration={crossfade}:offset={offset}{out_v}"
            )
            audio_filters.append(
                f"[afade{i-1}][{i}:a]acrossfade=d={crossfade}:c1={audio_curve}:c2={audio_curve}{out_a}"
            )

        cumulative = cumulative + durations[i] - crossfade

    # Optional scale filter
    if scale:
        video_filters.append(f"[vout]scale={scale}:flags=lanczos[vscaled]")
        final_v = "[vscaled]"
    else:
        final_v = "[vout]"

    filter_complex = ";\n".join(video_filters + audio_filters)

    cmd = [
        "ffmpeg", "-y",
        *inputs,
        "-filter_complex", filter_complex,
        "-map", final_v,
        "-map", "[aout]",
        "-c:v", "libx264", "-preset", "slow", "-crf", "18",
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart",
        "-pix_fmt", "yuv420p",
        output_path
    ]

    print(f"Building {os.path.basename(output_path)}...")
    print(f"  Clips: {n}")
    print(f"  Transition: {transition} ({crossfade}s)")
    print(f"  Duration: ~{cumulative:.1f}s ({int(cumulative//60)}:{int(cumulative%60):02d})")
    if scale:
        print(f"  Scale: {scale}")

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"[ERROR] ffmpeg failed:\n{result.stderr[-1000:]}")
        return False

    size_mb = os.path.getsize(output_path) / (1024 * 1024)
    print(f"[done] {os.path.basename(output_path)} ({size_mb:.1f} MB)")
    return True


def main():
    parser = argparse.ArgumentParser(description="Build reel from clips with xfade transitions")
    parser.add_argument("source", help="Clips directory or manifest JSON")
    parser.add_argument("output", help="Output video path")
    parser.add_argument("--crossfade", type=float, default=0.5,
                       help="Crossfade duration in seconds (default: 0.5)")
    parser.add_argument("--transition", default="fade",
                       help="xfade transition type (default: fade)")
    parser.add_argument("--audio-curve", default="tri",
                       help="acrossfade curve type (default: tri)")
    parser.add_argument("--scale", default=None,
                       help="Scale output, e.g., 1920:1080")
    args = parser.parse_args()

    clips = load_clips(args.source)
    print(f"Loaded {len(clips)} clips\n")

    build_xfade_reel(
        clips, args.output,
        crossfade=args.crossfade,
        transition=args.transition,
        audio_curve=args.audio_curve,
        scale=args.scale
    )


if __name__ == "__main__":
    main()
