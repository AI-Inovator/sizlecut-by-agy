#!/usr/bin/env python3
"""Build an SRT caption file from a Whisper transcript.json.

Usage: python scripts/make_captions.py <transcript.json> [--output captions.srt]

Reads the transcript.json produced by transcribe.py (Whisper format: segments
with word-level timestamps) and writes readable captions: at most ~84
characters per cue (two lines of ~42), at most ~4.5 seconds per cue, split on
word boundaries. For a reel assembled from several episodes, first build a
reel transcript in the same JSON format with each chosen segment's start/end
shifted to its position on the reel timeline, then run this on that file.
"""

import json
import sys
import os
import argparse

MAX_CHARS = 84
MAX_DUR = 4.5
MIN_DUR = 0.8


def fmt_ts(seconds):
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def wrap(text):
    words = text.split()
    lines, cur = [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > 42:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    return "\n".join(lines)


def build_cues(result):
    cues = []
    for seg in result.get("segments", []):
        words = seg.get("words") or []
        if not words:
            text = seg.get("text", "").strip()
            if text:
                cues.append((seg["start"], seg["end"], wrap(text)))
            continue
        cur_words, cur_start = [], None
        for w in words:
            wtext = w.get("word", "").strip()
            if not wtext:
                continue
            if cur_start is None:
                cur_start = w["start"]
            candidate = " ".join(x.get("word", "").strip() for x in cur_words + [w])
            if cur_words and (len(candidate) > MAX_CHARS or w["end"] - cur_start > MAX_DUR):
                cues.append((cur_start, cur_words[-1]["end"], wrap(" ".join(x.get("word", "").strip() for x in cur_words))))
                cur_words, cur_start = [w], w["start"]
            else:
                cur_words.append(w)
        if cur_words:
            cues.append((cur_start, cur_words[-1]["end"], wrap(" ".join(x.get("word", "").strip() for x in cur_words))))
    fixed = []
    for start, end, text in cues:
        if end - start < MIN_DUR:
            end = start + MIN_DUR
        fixed.append((start, end, text))
    return fixed


def build_from_manifest(manifest_path):
    """Build a reel-timeline transcript from an edit manifest.

    Manifest format:
      {"clips": [{"transcript": "ep03/transcript.json",
                  "start": 372.0, "end": 381.5, "timeline_start": 12.0}, ...]}

    For each clip, the words spoken between start and end in that episode's
    transcript are shifted onto the reel timeline at timeline_start. The
    result is a transcript in the same format transcribe.py produces, with
    all timestamps on the FINAL reel timeline — feed it to build_cues.
    """
    base = os.path.dirname(os.path.abspath(manifest_path))
    with open(manifest_path) as f:
        manifest = json.load(f)
    segments = []
    for clip in manifest.get("clips", []):
        tpath = clip["transcript"]
        if not os.path.isabs(tpath):
            tpath = os.path.join(base, tpath)
        with open(tpath) as f:
            episode = json.load(f)
        start, end = float(clip["start"]), float(clip["end"])
        shift = float(clip["timeline_start"]) - start
        words = []
        for seg in episode.get("segments", []):
            seg_words = seg.get("words") or []
            if seg_words:
                for w in seg_words:
                    if w["end"] > start and w["start"] < end:
                        words.append({
                            "word": w["word"],
                            "start": max(float(w["start"]), start) + shift,
                            "end": min(float(w["end"]), end) + shift,
                        })
            elif seg["end"] > start and seg["start"] < end:
                words.append({
                    "word": " " + seg["text"].strip(),
                    "start": max(float(seg["start"]), start) + shift,
                    "end": min(float(seg["end"]), end) + shift,
                })
        words.sort(key=lambda w: w["start"])
        if words:
            segments.append({
                "start": words[0]["start"], "end": words[-1]["end"],
                "text": "".join(w["word"] for w in words), "words": words,
            })
    segments.sort(key=lambda s: s["start"])
    return {"segments": segments}


def main():
    parser = argparse.ArgumentParser(description="Convert Whisper transcript JSON to SRT captions")
    parser.add_argument("transcript", nargs="?", help="Path to transcript.json (single file, already on the target timeline)")
    parser.add_argument("--manifest", help="Path to an edit manifest JSON — builds reel-timeline captions from per-episode transcripts")
    parser.add_argument("--output", default="captions.srt", help="Output SRT path (default: captions.srt)")
    args = parser.parse_args()

    if args.manifest:
        result = build_from_manifest(args.manifest)
    elif args.transcript:
        with open(args.transcript) as f:
            result = json.load(f)
    else:
        parser.error("give a transcript.json or --manifest edit_manifest.json")

    cues = build_cues(result)
    with open(args.output, "w") as f:
        for i, (start, end, text) in enumerate(cues, 1):
            f.write(f"{i}\n{fmt_ts(start)} --> {fmt_ts(end)}\n{text}\n\n")

    print(f"Wrote {len(cues)} captions to {args.output}")


if __name__ == "__main__":
    main()
