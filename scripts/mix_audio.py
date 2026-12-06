#!/usr/bin/env python3
"""Mix background music with video audio using volume envelopes.

Usage: python scripts/mix_audio.py <video> <music> <output> [options]

Options:
  --intro-duration SECS   Music at full volume (default: 5)
  --fade-duration SECS    Fade-down duration (default: 3)
  --bg-volume FLOAT       Background volume 0.0-1.0 (default: 0.12)
  --bg-end SECS           When background fades out (default: end of video)
  --outro-fade SECS       Final fade-out duration (default: 5)
  --intro-volume FLOAT    Intro music volume (default: 0.7)
  --speech-boost FLOAT    Speech volume boost for amix compensation (default: 1.8)

Example:
  python scripts/mix_audio.py highlight.mp4 music.wav output.mp4
  python scripts/mix_audio.py highlight.mp4 music.wav output.mp4 --intro-duration 8 --bg-volume 0.2
"""

import subprocess
import json
import sys
import os
import argparse


def get_duration(path):
    """Get media duration via ffprobe."""
    cmd = [
        "ffprobe", "-v", "quiet",
        "-print_format", "json",
        "-show_format", path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    data = json.loads(result.stdout)
    return float(data["format"]["duration"])


def build_volume_expression(intro_vol, intro_dur, fade_dur, bg_vol, bg_end, outro_fade):
    """Build FFmpeg volume expression for music envelope."""
    fade_end = intro_dur + fade_dur
    fade_range = intro_vol - bg_vol

    # Build the nested if expression
    expr = (
        f"if(lt(t\\,{intro_dur})\\,{intro_vol}\\,"
        f"if(lt(t\\,{fade_end})\\,{intro_vol}-{fade_range}*(t-{intro_dur})/{fade_dur}\\,"
        f"if(lt(t\\,{bg_end})\\,{bg_vol}\\,"
        f"if(lt(t\\,{bg_end + outro_fade})\\,{bg_vol}*(1-(t-{bg_end})/{outro_fade})\\,"
        f"0))))"
    )
    return expr


def mix_audio(video_path, music_path, output_path,
              intro_vol=0.7, intro_dur=5, fade_dur=3,
              bg_vol=0.12, bg_end=None, outro_fade=5,
              speech_boost=1.8):
    """Mix background music into video with volume envelope."""
    video_duration = get_duration(video_path)
    if bg_end is None:
        # Default: the music bed runs under the whole video and fades out at
        # the end, instead of dying at a fixed early timestamp.
        bg_end = max(intro_dur + fade_dur + 1, video_duration - outro_fade)
    music_trim = min(bg_end + outro_fade, get_duration(music_path))

    vol_expr = build_volume_expression(intro_vol, intro_dur, fade_dur, bg_vol, bg_end, outro_fade)

    filter_complex = (
        f"[0:a]volume={speech_boost}[speech];"
        f"[1:a]atrim=0:{music_trim},asetpts=PTS-STARTPTS,"
        f"volume={vol_expr}:eval=frame,"
        f"aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
        f"apad=whole_dur={video_duration}[music];"
        f"[speech][music]amix=inputs=2:duration=first[aout]"
    )

    cmd = [
        "ffmpeg", "-y",
        "-i", video_path,
        "-i", music_path,
        "-filter_complex", filter_complex,
        "-map", "0:v",
        "-map", "[aout]",
        "-c:v", "copy",
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart",
        output_path
    ]

    print(f"Mixing audio...")
    print(f"  Video:    {os.path.basename(video_path)} ({video_duration:.1f}s)")
    print(f"  Music:    {os.path.basename(music_path)}")
    print(f"  Envelope: {intro_vol*100:.0f}% for {intro_dur}s → fade {fade_dur}s → {bg_vol*100:.0f}% until {bg_end}s → out by {bg_end+outro_fade}s")

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"[ERROR] ffmpeg failed:\n{result.stderr[-500:]}")
        return False

    size_mb = os.path.getsize(output_path) / (1024 * 1024)
    print(f"[done] {os.path.basename(output_path)} ({size_mb:.1f} MB)")
    return True


def main():
    parser = argparse.ArgumentParser(description="Mix background music with video")
    parser.add_argument("video", help="Path to video file")
    parser.add_argument("music", help="Path to music file (WAV, MP3, etc.)")
    parser.add_argument("output", help="Output video path")
    parser.add_argument("--intro-volume", type=float, default=0.7)
    parser.add_argument("--intro-duration", type=float, default=5)
    parser.add_argument("--fade-duration", type=float, default=3)
    parser.add_argument("--bg-volume", type=float, default=0.12)
    parser.add_argument("--bg-end", type=float, default=None)
    parser.add_argument("--outro-fade", type=float, default=5)
    parser.add_argument("--speech-boost", type=float, default=1.8)
    args = parser.parse_args()

    mix_audio(
        args.video, args.music, args.output,
        intro_vol=args.intro_volume,
        intro_dur=args.intro_duration,
        fade_dur=args.fade_duration,
        bg_vol=args.bg_volume,
        bg_end=args.bg_end,
        outro_fade=args.outro_fade,
        speech_boost=args.speech_boost
    )


if __name__ == "__main__":
    main()
