#!/usr/bin/env python3
"""Export video optimized for specific platforms.

Usage: python scripts/export_platforms.py <input_video> <platform> [--output-dir .]

Platforms:
  youtube-4k, youtube-1080, linkedin, linkedin-square,
  tiktok, tiktok-letterbox, instagram-reels, instagram-feed, twitter

Example:
  python scripts/export_platforms.py reel.mp4 linkedin
  python scripts/export_platforms.py reel.mp4 tiktok --output-dir ./exports
"""

import subprocess
import sys
import os
import argparse


PRESETS = {
    "youtube-4k": {
        "label": "YouTube 4K",
        "vf": None,
        "crf": "18",
        "preset": "slow",
        "profile": None,
        "level": None,
        "audio_br": "192k",
        "audio_sr": "48000",
        "max_duration": None,
        "suffix": "_youtube_4k",
    },
    "youtube-1080": {
        "label": "YouTube 1080p",
        "vf": "scale=1920:1080:force_original_aspect_ratio=decrease:flags=lanczos,pad=1920:1080:(ow-iw)/2:(oh-ih)/2",
        "crf": "20",
        "preset": "slow",
        "profile": None,
        "level": None,
        "audio_br": "192k",
        "audio_sr": "48000",
        "max_duration": None,
        "suffix": "_youtube_1080p",
    },
    "linkedin": {
        "label": "LinkedIn 1080p",
        "vf": "scale=1920:1080:force_original_aspect_ratio=decrease:flags=lanczos,pad=1920:1080:(ow-iw)/2:(oh-ih)/2",
        "crf": "22",
        "preset": "medium",
        "profile": "main",
        "level": "4.0",
        "audio_br": "128k",
        "audio_sr": "44100",
        "max_duration": 600,
        "suffix": "_linkedin",
    },
    "linkedin-square": {
        "label": "LinkedIn Square",
        "vf": "scale=1080:1080:force_original_aspect_ratio=decrease,pad=1080:1080:(ow-iw)/2:(oh-ih)/2:black",
        "crf": "22",
        "preset": "medium",
        "profile": "main",
        "level": "4.0",
        "audio_br": "128k",
        "audio_sr": "44100",
        "max_duration": 600,
        "suffix": "_linkedin_sq",
    },
    "tiktok": {
        "label": "TikTok Vertical",
        "vf": "crop=ih*9/16:ih,scale=1080:1920:flags=lanczos",
        "crf": "22",
        "preset": "medium",
        "profile": None,
        "level": None,
        "audio_br": "128k",
        "audio_sr": "44100",
        "max_duration": 600,
        "suffix": "_tiktok",
    },
    "tiktok-letterbox": {
        "label": "TikTok Letterboxed",
        "vf": "scale=1080:-2,pad=1080:1920:(ow-iw)/2:(oh-ih)/2:black",
        "crf": "22",
        "preset": "medium",
        "profile": None,
        "level": None,
        "audio_br": "128k",
        "audio_sr": "44100",
        "max_duration": 600,
        "suffix": "_tiktok_lb",
    },
    "instagram-reels": {
        "label": "Instagram Reels",
        "vf": "crop=ih*9/16:ih,scale=1080:1920:flags=lanczos",
        "crf": "22",
        "preset": "medium",
        "profile": None,
        "level": None,
        "audio_br": "128k",
        "audio_sr": "44100",
        "max_duration": 180,
        "suffix": "_ig_reels",
    },
    "instagram-feed": {
        "label": "Instagram Feed Square",
        "vf": "scale=1080:1080:force_original_aspect_ratio=decrease,pad=1080:1080:(ow-iw)/2:(oh-ih)/2:black",
        "crf": "22",
        "preset": "medium",
        "profile": None,
        "level": None,
        "audio_br": "128k",
        "audio_sr": "44100",
        "max_duration": 60,
        "suffix": "_ig_feed",
    },
    "twitter": {
        "label": "Twitter / X",
        "vf": "scale=1920:1080:force_original_aspect_ratio=decrease:flags=lanczos,pad=1920:1080:(ow-iw)/2:(oh-ih)/2",
        "crf": "23",
        "preset": "medium",
        "profile": "baseline",
        "level": "3.1",
        "audio_br": "128k",
        "audio_sr": "44100",
        "max_duration": 140,
        "suffix": "_twitter",
    },
}


def export(input_path, platform, output_dir):
    """Export video for a specific platform."""
    if platform not in PRESETS:
        print(f"Error: Unknown platform '{platform}'")
        print(f"Available: {', '.join(PRESETS.keys())}")
        sys.exit(1)

    preset = PRESETS[platform]
    base = os.path.splitext(os.path.basename(input_path))[0]
    output_path = os.path.join(output_dir, f"{base}{preset['suffix']}.mp4")

    cmd = ["ffmpeg", "-y", "-i", input_path]

    # Video filters
    if preset["vf"]:
        cmd.extend(["-vf", preset["vf"]])

    # Video codec
    cmd.extend(["-c:v", "libx264", "-preset", preset["preset"], "-crf", preset["crf"]])

    if preset["profile"]:
        cmd.extend(["-profile:v", preset["profile"]])
    if preset["level"]:
        cmd.extend(["-level", preset["level"]])

    cmd.extend(["-pix_fmt", "yuv420p"])

    # Audio
    cmd.extend(["-c:a", "aac", "-b:a", preset["audio_br"], "-ar", preset["audio_sr"]])

    # Duration limit
    if preset["max_duration"]:
        cmd.extend(["-t", str(preset["max_duration"])])

    cmd.extend(["-movflags", "+faststart", output_path])

    print(f"Exporting for {preset['label']}...")
    if preset["vf"]:
        print(f"  Filter: {preset['vf']}")
    if preset["max_duration"]:
        print(f"  Max duration: {preset['max_duration']}s")

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"[ERROR] {result.stderr[-500:]}")
        return None

    size_mb = os.path.getsize(output_path) / (1024 * 1024)
    print(f"[done] {os.path.basename(output_path)} ({size_mb:.1f} MB)")
    return output_path


def main():
    parser = argparse.ArgumentParser(description="Export video for specific platform")
    parser.add_argument("video", help="Path to input video")
    parser.add_argument("platform", help=f"Target platform: {', '.join(PRESETS.keys())}")
    parser.add_argument("--output-dir", default=".",
                       help="Output directory (default: current)")
    parser.add_argument("--list", action="store_true",
                       help="List available platforms")
    args = parser.parse_args()

    if args.list:
        print("Available platforms:")
        for name, preset in PRESETS.items():
            print(f"  {name:20s} {preset['label']}")
        sys.exit(0)

    os.makedirs(args.output_dir, exist_ok=True)
    export(args.video, args.platform, args.output_dir)


if __name__ == "__main__":
    main()
