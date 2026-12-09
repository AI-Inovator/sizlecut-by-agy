#!/usr/bin/env python3
"""Analyze video file and report metadata via ffprobe.

Usage: python scripts/analyze_video.py <input_video>

Outputs structured metadata including resolution, codec, framerate,
duration, bitrate, audio channels, and file size.
"""

import argparse
import subprocess
import json
import os


def analyze(path):
    """Extract and display video metadata."""
    if not os.path.exists(path):
        raise ValueError(f"File not found: {path}")

    cmd = [
        "ffprobe", "-v", "error",
        "-print_format", "json",
        "-show_format", "-show_streams",
        path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise ValueError(f"ffprobe failed: {result.stderr.strip()}")

    data = json.loads(result.stdout)
    fmt = data.get("format", {})
    streams = data.get("streams", [])

    video = next((s for s in streams if s["codec_type"] == "video"), None)
    audio = next((s for s in streams if s["codec_type"] == "audio"), None)

    if video is None:
        raise ValueError(f"No video stream in {path}")

    duration = float(fmt.get("duration", 0))
    size_mb = int(fmt.get("size", 0)) / (1024 * 1024)

    print("=" * 60)
    print(f"VIDEO ANALYSIS: {os.path.basename(path)}")
    print("=" * 60)

    print(f"\n  Duration:  {int(duration // 60)}:{int(duration % 60):02d} ({duration:.1f}s)")
    print(f"  File size: {size_mb:.1f} MB")
    print(f"  Bitrate:   {int(int(fmt.get('bit_rate', 0)) / 1000)} kbps")

    if video:
        fps = video.get("r_frame_rate", "0/1")
        if "/" in fps:
            num, den = map(int, fps.split("/"))
            fps_val = num / den if den else 0
        else:
            fps_val = float(fps)

        print(f"\n  Video Stream:")
        print(f"    Resolution: {video['width']}x{video['height']}")
        print(f"    Codec:      {video.get('codec_name', 'unknown')} ({video.get('profile', '')})")
        print(f"    Framerate:  {fps_val:.3f} fps")
        print(f"    Pix format: {video.get('pix_fmt', 'unknown')}")
        print(f"    Bitrate:    {int(int(video.get('bit_rate', 0)) / 1000)} kbps")

        rotation = None
        tags = video.get("tags") or {}
        if tags.get("rotate") is not None:
            try:
                rotation = int(tags["rotate"])
            except (TypeError, ValueError):
                rotation = None
        if rotation is None:
            for sd in video.get("side_data_list") or []:
                if "rotation" in sd:
                    try:
                        rotation = int(sd["rotation"])
                    except (TypeError, ValueError):
                        rotation = None
                    break
        if rotation:
            print(f"    Rotation:   {rotation} degrees (stored in metadata; "
                  f"the coded frame is {video['width']}x{video['height']})")

        else:
            print("    Rotation:   0 degrees")

        color_space = video.get("color_space", "")
        if color_space:
            print(f"    Color:      {color_space} / {video.get('color_transfer', '')} / {video.get('color_primaries', '')}")
            if "bt2020" in color_space:
                print(f"    HDR:        Yes (bt2020 detected)")

    if audio:
        print(f"\n  Audio Stream:")
        print(f"    Codec:      {audio.get('codec_name', 'unknown')} ({audio.get('profile', '')})")
        print(f"    Channels:   {audio.get('channels', 'unknown')} ({audio.get('channel_layout', '')})")
        print(f"    Sample rate: {audio.get('sample_rate', 'unknown')} Hz")
        print(f"    Bitrate:    {int(int(audio.get('bit_rate', 0)) / 1000)} kbps")

    print()
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Analyze episode video and audio metadata")
    parser.add_argument("input_video", help="Source video file")
    args = parser.parse_args()
    try:
        analyze(args.input_video)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.exit(1, f"[ERROR] {exc}\n")
