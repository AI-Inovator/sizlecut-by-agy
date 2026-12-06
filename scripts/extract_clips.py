#!/usr/bin/env python3
"""Extract clips from video with frame-accurate re-encoding.

Usage: python scripts/extract_clips.py <input_video> <clips_json> [--output-dir ./clips]

clips_json format:
[
  {"start": 26, "end": 48, "label": "credentials"},
  {"start": 133, "end": 155, "label": "key-statistic"}
]
"""

import subprocess
import json
import sys
import os
import argparse
import re


def get_framerate(video_path):
    """Detect source video framerate via ffprobe."""
    cmd = [
        "ffprobe", "-v", "quiet",
        "-print_format", "json",
        "-show_streams", video_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    data = json.loads(result.stdout)

    for stream in data.get("streams", []):
        if stream["codec_type"] == "video":
            fps = stream.get("r_frame_rate", "24000/1001")
            if "/" in fps:
                num, den = map(int, fps.split("/"))
                return f"{num / den:.3f}" if den else "23.976"
            return fps
    return "23.976"


def extract_clip(source, start, end, label, output_dir, fps):
    """Extract a single clip with re-encoding for frame accuracy."""
    # Sanitize the label: it becomes a filename, so strip anything that could
    # escape the output directory (path separators, traversal, spaces).
    label = re.sub(r"[^A-Za-z0-9._-]", "_", str(label))
    duration = end - start
    outfile = os.path.join(output_dir, f"clip_{label}.mp4")

    if os.path.exists(outfile):
        print(f"  [skip] {label} already exists")
        return outfile

    cmd = [
        "ffmpeg", "-y",
        "-ss", str(start),
        "-i", source,
        "-t", str(duration),
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-c:a", "aac", "-b:a", "192k",
        "-pix_fmt", "yuv420p",
        "-r", fps,
        outfile
    ]

    print(f"  Extracting {label} ({duration}s: {int(start//60)}:{int(start%60):02d} - {int(end//60)}:{int(end%60):02d})...")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"  [ERROR] {label}: {result.stderr[-200:]}")
        return None

    size_mb = os.path.getsize(outfile) / (1024 * 1024)
    print(f"  [done] {label} ({size_mb:.1f} MB)")
    return outfile


def main():
    parser = argparse.ArgumentParser(description="Extract clips from video")
    parser.add_argument("video", help="Path to source video")
    parser.add_argument("clips", help="Path to clips JSON config")
    parser.add_argument("--output-dir", default="./clips",
                       help="Output directory for clips (default: ./clips)")
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    with open(args.clips) as f:
        clips = json.load(f)

    fps = get_framerate(args.video)
    print(f"Source framerate: {fps} fps")
    print(f"Extracting {len(clips)} clips...\n")

    extracted = []
    for clip in clips:
        path = extract_clip(
            args.video,
            clip["start"], clip["end"], clip["label"],
            args.output_dir, fps
        )
        if path:
            extracted.append({"path": path, "duration": clip["end"] - clip["start"], **clip})

    # Save manifest for build_reel.py
    manifest_path = os.path.join(args.output_dir, "clips_manifest.json")
    with open(manifest_path, "w") as f:
        json.dump(extracted, f, indent=2)

    print(f"\nExtracted {len(extracted)}/{len(clips)} clips")
    print(f"Manifest: {manifest_path}")
    total_dur = sum(c["duration"] for c in extracted)
    print(f"Total duration: {int(total_dur//60)}:{int(total_dur%60):02d}")


if __name__ == "__main__":
    main()
