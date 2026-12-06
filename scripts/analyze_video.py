#!/usr/bin/env python3
"""Analyze video file and report metadata via ffprobe.

Usage: python scripts/analyze_video.py <input_video>

Outputs structured metadata including resolution, codec, framerate,
duration, bitrate, audio channels, and file size.
"""

import subprocess
import json
import sys
import os


def analyze(path):
    """Extract and display video metadata."""
    if not os.path.exists(path):
        print(f"Error: File not found: {path}")
        sys.exit(1)

    cmd = [
        "ffprobe", "-v", "quiet",
        "-print_format", "json",
        "-show_format", "-show_streams",
        path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"Error: ffprobe failed: {result.stderr}")
        sys.exit(1)

    data = json.loads(result.stdout)
    fmt = data.get("format", {})
    streams = data.get("streams", [])

    video = next((s for s in streams if s["codec_type"] == "video"), None)
    audio = next((s for s in streams if s["codec_type"] == "audio"), None)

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
    if len(sys.argv) < 2:
        print("Usage: python analyze_video.py <input_video>")
        sys.exit(1)
    analyze(sys.argv[1])
