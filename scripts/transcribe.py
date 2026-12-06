#!/usr/bin/env python3
"""Extract audio and transcribe with Whisper.

Usage: python scripts/transcribe.py <input_video> [--model large-v3-turbo] [--output-dir .]

Produces:
  - transcript.json (word-level timestamps, confidence scores)
  - transcript.txt  (human-readable [MM:SS - MM:SS] format)
"""

import subprocess
import json
import sys
import os
import argparse


def extract_audio(video_path, output_dir):
    """Extract audio at 16kHz mono WAV (optimal for Whisper)."""
    audio_path = os.path.join(output_dir, "audio.wav")
    cmd = [
        "ffmpeg", "-y",
        "-i", video_path,
        "-vn", "-ac", "1", "-ar", "16000",
        "-acodec", "pcm_s16le",
        audio_path
    ]
    print(f"Extracting audio to {audio_path}...")
    subprocess.run(cmd, capture_output=True, check=True)
    print("Audio extraction complete.")
    return audio_path


def transcribe_mlx(audio_path, model, output_dir):
    """Transcribe using mlx-whisper (Apple Silicon)."""
    import mlx_whisper

    repo = f"mlx-community/whisper-{model}"
    print(f"Transcribing with mlx-whisper ({repo})...")

    result = mlx_whisper.transcribe(
        audio_path,
        path_or_hf_repo=repo,
        word_timestamps=True,
        verbose=False
    )
    return result


def transcribe_openai(audio_path, model, output_dir):
    """Transcribe using openai-whisper (NVIDIA GPU / CPU)."""
    import whisper

    print(f"Transcribing with openai-whisper ({model})...")
    whisper_model = whisper.load_model(model)
    result = whisper_model.transcribe(audio_path, word_timestamps=True)
    return result


def save_results(result, output_dir):
    """Save transcript as JSON and human-readable text."""
    json_path = os.path.join(output_dir, "transcript.json")
    txt_path = os.path.join(output_dir, "transcript.txt")

    with open(json_path, "w") as f:
        json.dump(result, f, indent=2)

    with open(txt_path, "w") as f:
        for seg in result.get("segments", []):
            start = seg["start"]
            end = seg["end"]
            text = seg["text"].strip()
            m_s, s_s = int(start // 60), int(start % 60)
            m_e, s_e = int(end // 60), int(end % 60)
            f.write(f"[{m_s:02d}:{s_s:02d} - {m_e:02d}:{s_e:02d}] {text}\n")

    segments = len(result.get("segments", []))
    lang = result.get("language", "unknown")
    print(f"\nTranscription complete:")
    print(f"  Segments: {segments}")
    print(f"  Language: {lang}")
    print(f"  JSON:     {json_path}")
    print(f"  Text:     {txt_path}")


def main():
    parser = argparse.ArgumentParser(description="Transcribe video audio with Whisper")
    parser.add_argument("video", help="Path to input video file")
    parser.add_argument("--model", default="large-v3-turbo",
                       help="Whisper model name (default: large-v3-turbo)")
    parser.add_argument("--output-dir", default=".",
                       help="Output directory for transcript files")
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    audio_path = extract_audio(args.video, args.output_dir)

    # Try mlx-whisper first, fall back to openai-whisper
    try:
        result = transcribe_mlx(audio_path, args.model, args.output_dir)
    except ImportError:
        try:
            result = transcribe_openai(audio_path, args.model, args.output_dir)
        except ImportError:
            print("Error: No Whisper library found.")
            print("Install one of:")
            print("  pip install mlx-whisper     # Apple Silicon")
            print("  pip install openai-whisper  # NVIDIA GPU / CPU")
            sys.exit(1)

    save_results(result, args.output_dir)


if __name__ == "__main__":
    main()
