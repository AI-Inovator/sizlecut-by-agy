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

import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def fit(width, height):
    # dar includes the source sample aspect ratio. Round to chroma-safe
    # dimensions before padding onto the square-pixel platform canvas.
    return (f"scale=w='max(2,2*round(min({width},{height}*dar)/2))':"
            f"h='max(2,2*round(min({height},{width}/dar)/2))':flags=lanczos,"
            f"setsar=1,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black")



PRESETS = {
    "youtube-4k": {
        "label": "YouTube 4K",
        "vf": fit(3840, 2160),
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
        "vf": fit(1920, 1080),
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
        "vf": fit(1920, 1080),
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
        "vf": fit(1080, 1080),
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
        "vf": fit(1080, 1920),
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
        "vf": fit(1080, 1920),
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
        "vf": fit(1080, 1920),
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
        "vf": fit(1080, 1080),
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
        "vf": fit(1920, 1080),
        "crf": "23",
        "preset": "medium",
        "profile": "baseline",
        "level": "4.2",
        "audio_br": "128k",
        "audio_sr": "44100",
        "max_duration": 140,
        "suffix": "_twitter",
    },
}


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def publish(video, receipt, target):
    # Cooperating writers serialize the pair. Readers always verify both hashes.
    # Restore a previous video if publishing the new receipt fails.
    directory = os.open(target.parent, os.O_RDONLY)
    try:
        fcntl.flock(directory, fcntl.LOCK_EX)
        backup = video.parent / "prior-video"
        if target.exists():
            try:
                os.link(target, backup)
            except OSError:
                shutil.copy2(target, backup)
        os.replace(video, target)
        try:
            os.replace(receipt, Path(str(target) + ".source.json"))
        except OSError:
            if backup.exists():
                os.replace(backup, target)
            else:
                target.unlink()
            raise
    finally:
        os.close(directory)


def export(input_path, platform, output_dir):
    if platform not in PRESETS:
        raise ValueError(f"Unknown platform {platform!r}. Available: {', '.join(PRESETS)}")
    source = Path(input_path).resolve(strict=True)
    preset = PRESETS[platform]
    target = Path(output_dir).resolve() / f"{source.stem}{preset['suffix']}.mp4"
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".sizlecut-export-", dir=target.parent) as tmp:
        video, receipt = Path(tmp) / "video.mp4", Path(tmp) / "receipt.json"
        initial = source.stat()
        source_hash = sha256(source)
        cmd = ["ffmpeg", "-v", "error", "-xerror", "-y", "-i", str(source),
               "-map", "0:v:0", "-map", "0:a:0", "-vf", preset["vf"], "-c:v", "libx264",
               "-preset", preset["preset"], "-crf", preset["crf"], "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-b:a", preset["audio_br"], "-ar", preset["audio_sr"]]
        if preset["profile"]:
            cmd += ["-profile:v", preset["profile"]]
        if preset["level"]:
            cmd += ["-level:v", preset["level"]]
        print(f"Exporting for {preset['label']}...")
        if preset["max_duration"]:
            print(f"  Preset duration guidance: {preset['max_duration']}s. Rendering the full master.")
        result = subprocess.run(cmd + ["-movflags", "+faststart", str(video)], capture_output=True, text=True)
        if result.returncode:
            raise ValueError(f"FFmpeg failed: {result.stderr[-1000:]}")
        if not video.is_file() or not video.stat().st_size:
            raise ValueError("FFmpeg produced an empty export")
        if sha256(source) != source_hash:
            raise ValueError("Master changed during export")
        current = source.stat()
        if (current.st_dev, current.st_ino, current.st_size, current.st_mtime_ns, current.st_ctime_ns) != (
            initial.st_dev, initial.st_ino, initial.st_size, initial.st_mtime_ns, initial.st_ctime_ns
        ):
            raise ValueError("Master changed during export")
        receipt.write_text(json.dumps({"master_sha256": source_hash, "export_sha256": sha256(video),
                                       "platform": platform}, indent=2) + "\n", encoding="utf-8")
        publish(video, receipt, target)
    print(f"[done] {target} ({target.stat().st_size / (1024 * 1024):.1f} MB)")
    return str(target)


def main():
    parser = argparse.ArgumentParser(description="Export video for specific platform")
    parser.add_argument("video", nargs="?", default=None,
                        help="Path to input video")
    parser.add_argument("platform", nargs="?", default=None,
                        help=f"Target platform: {', '.join(PRESETS.keys())}")
    parser.add_argument("--output-dir", default=".",
                        help="Output directory (default: current)")
    parser.add_argument("--list", action="store_true",
                        help="List available platforms")
    args = parser.parse_args()

    if args.list or not args.platform:
        print("Available platforms:")
        for name, preset in PRESETS.items():
            print(f"  {name:20s} {preset['label']}")
        sys.exit(0 if args.list else 2)

    if not args.video:
        print("Error: an input video is required")
        sys.exit(2)

    try:
        export(args.video, args.platform, args.output_dir)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"[ERROR] {exc}\n")


if __name__ == "__main__":
    main()
