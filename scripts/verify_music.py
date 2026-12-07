#!/usr/bin/env python3
"""Pre-delivery music gate for Sizlecut.

Usage: python scripts/verify_music.py --project-dir <dir> --export <file> [--export <file> ...]
       [--dialogue-only <premix_reel>] [--master <mixed_master>]

Verifies, from evidence on disk and in the media itself, that the music
requirement is actually met for every final export:

  1. MUSIC_LICENSE.md exists (project dir or the first export's folder) and
     documents the required fields, including YouTube and Instagram use.
  2. MUSIC_STATUS.json exists, names a track file that exists locally, and
     records explicit approval for that track.
  3. The track file decodes, has an audio stream, and is not silent.
  4. Every export has audio and video streams, carries non-silent audio
     across the intro-card window (the bed must span the cards), and — when
     the pre-mix dialogue-only reel is supplied — its audio measurably
     differs from that dialogue-only audio.

Writes MUSIC_VERIFICATION.json into the project dir with per-check results
and the SHA-256 of every export verified. Exit code 0 only if every check
passes. Any later change to an export invalidates the recorded hashes.
"""

import argparse
import array
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def ffprobe_json(path):
    r = run(["ffprobe", "-v", "quiet", "-print_format", "json",
             "-show_streams", "-show_format", path])
    if r.returncode != 0:
        return None
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError:
        return None


def mean_volume_db(path, start=None, duration=None):
    """Mean volume (dB) of the first audio stream via ffmpeg volumedetect."""
    cmd = ["ffmpeg", "-v", "info"]
    if start is not None:
        cmd += ["-ss", str(start)]
    cmd += ["-i", path]
    if duration is not None:
        cmd += ["-t", str(duration)]
    cmd += ["-af", "volumedetect", "-f", "null", "-"]
    r = run(cmd)
    m = re.search(r"mean_volume:\s*(-?[\d.]+) dB", r.stderr)
    if not m:
        return None
    return float(m.group(1))


def decode_pcm(path):
    """Decode audio to 16 kHz mono float32 samples (stdlib only)."""
    r = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", "16000",
         "-f", "f32le", "-"],
        capture_output=True)
    if r.returncode != 0 or not r.stdout:
        return None
    a = array.array("f")
    a.frombytes(r.stdout[: len(r.stdout) - (len(r.stdout) % 4)])
    return a


def window_rms(samples, sr=16000, win_s=0.5):
    win = int(sr * win_s)
    out = []
    for i in range(0, len(samples) - win + 1, win):
        seg = samples[i:i + win]
        out.append(math.sqrt(sum(x * x for x in seg) / len(seg)))
    return out


def audio_nearly_identical(a, b):
    """True if two decoded audios are effectively the same signal."""
    n = min(len(a), len(b))
    if n == 0:
        return False
    diff = sum(abs(a[i] - b[i]) for i in range(0, n, 7)) / (n // 7 + 1)
    return diff < 0.001


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser(description="Sizlecut pre-delivery music gate")
    ap.add_argument("--project-dir", required=True)
    ap.add_argument("--export", action="append", required=True, dest="exports")
    ap.add_argument("--dialogue-only", default=None,
                    help="Pre-mix assembled reel (dialogue only) for comparison")
    ap.add_argument("--master", default=None,
                    help="Mixed master the exports were rendered from")
    args = ap.parse_args()

    checks = []

    def check(name, ok, detail):
        checks.append({"check": name, "pass": bool(ok), "detail": detail})
        return ok

    # --- 1. MUSIC_LICENSE.md ---------------------------------------------
    license_candidates = [
        os.path.join(args.project_dir, "MUSIC_LICENSE.md"),
        os.path.join(os.path.dirname(os.path.abspath(args.exports[0])),
                     "MUSIC_LICENSE.md"),
    ]
    license_path = next((p for p in license_candidates if os.path.isfile(p)),
                        None)
    license_text = ""
    if license_path:
        with open(license_path, encoding="utf-8", errors="replace") as f:
            license_text = f.read()
    required = {
        "track title": r"track",
        "artist": r"artist",
        "library/source": r"librar|source",
        "license terms/url": r"licen[cs]e",
        "date checked": r"date|checked",
        "YouTube use": r"youtube",
        "Instagram use": r"instagram",
    }
    missing = [k for k, pat in required.items()
               if not re.search(pat, license_text, re.IGNORECASE)]
    check("license_documented",
          license_path is not None and not missing,
          ("MUSIC_LICENSE.md at %s; missing fields: %s"
           % (license_path, ", ".join(missing) or "none"))
          if license_path else "MUSIC_LICENSE.md not found")

    # --- 2. MUSIC_STATUS.json --------------------------------------------
    status_path = os.path.join(args.project_dir, "MUSIC_STATUS.json")
    status = None
    if os.path.isfile(status_path):
        try:
            with open(status_path, encoding="utf-8") as f:
                status = json.load(f)
        except (json.JSONDecodeError, OSError):
            status = None
    track_file = None
    approved = False
    state = None
    if isinstance(status, dict):
        state = status.get("state")
        track = status.get("track") or {}
        track_file = track.get("file") or status.get("track_file")
        appr = status.get("approval") or {}
        approved = (appr.get("approved") is True
                    or status.get("approved") is True)
    check("status_recorded", status is not None,
          "MUSIC_STATUS.json state=%s" % state if status is not None
          else "MUSIC_STATUS.json missing or unreadable")
    check("track_approved", approved,
          "explicit approval recorded for the documented track"
          if approved else "no recorded approval for the track")
    if track_file and not os.path.isabs(track_file):
        track_file = os.path.join(args.project_dir, track_file)
    check("track_file_present",
          bool(track_file) and os.path.isfile(track_file),
          "track file: %s" % track_file)

    # --- 3. Track decodes and is not silent -------------------------------
    if track_file and os.path.isfile(track_file):
        info = ffprobe_json(track_file)
        has_audio = bool(info and any(
            s.get("codec_type") == "audio" for s in info.get("streams", [])))
        mv = mean_volume_db(track_file) if has_audio else None
        check("track_audio_valid",
              has_audio and mv is not None and mv > -50.0,
              "audio stream=%s, mean volume=%s dB" % (has_audio, mv))
    else:
        check("track_audio_valid", False, "no track file to inspect")

    # --- 4. Per-export audio evidence -------------------------------------
    dialogue_pcm = (decode_pcm(args.dialogue_only)
                    if args.dialogue_only else None)
    export_records = []
    for exp in args.exports:
        rec = {"file": exp}
        if not os.path.isfile(exp):
            check("export:%s" % os.path.basename(exp), False, "file missing")
            export_records.append(rec)
            continue
        rec["sha256"] = sha256_of(exp)
        info = ffprobe_json(exp)
        streams = info.get("streams", []) if info else []
        has_audio = any(s.get("codec_type") == "audio" for s in streams)
        has_video = any(s.get("codec_type") == "video" for s in streams)
        check("export_streams:%s" % os.path.basename(exp),
              has_audio and has_video,
              "audio=%s video=%s" % (has_audio, has_video))
        # The bed must span the branded cards: the intro-card window
        # (0.2s-2.0s) carries music and normally no dialogue.
        intro_db = mean_volume_db(exp, start=0.2, duration=1.8) \
            if has_audio else None
        check("music_over_intro_card:%s" % os.path.basename(exp),
              intro_db is not None and intro_db > -45.0,
              "intro-window mean volume=%s dB" % intro_db)
        if dialogue_pcm is not None:
            exp_pcm = decode_pcm(exp)
            same = (audio_nearly_identical(exp_pcm, dialogue_pcm)
                    if exp_pcm is not None else None)
            check("differs_from_dialogue_only:%s" % os.path.basename(exp),
                  same is False,
                  "export audio is indistinguishable from the pre-mix "
                  "dialogue-only reel" if same else
                  "export audio differs from dialogue-only reel")
        export_records.append(rec)

    passed = all(c["pass"] for c in checks)
    result = {
        "gate": "music",
        "pass": passed,
        "checks": checks,
        "exports": export_records,
        "music_status_state": state,
    }
    out_path = os.path.join(args.project_dir, "MUSIC_VERIFICATION.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    for c in checks:
        print("%s %s — %s" % ("PASS" if c["pass"] else "FAIL",
                              c["check"], c["detail"]))
    print("Music gate: %s (record: %s)"
          % ("PASS" if passed else "FAIL", out_path))
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
