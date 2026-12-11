#!/usr/bin/env python3
"""Export video optimized for specific platforms.

Usage: python scripts/export_platforms.py <input_video> <platform> [--output-dir .]
       python scripts/export_platforms.py <input_video> <platform> --candidates [--output-dir .]

Platforms:
  youtube-4k, youtube-1080, linkedin, linkedin-square,
  tiktok, tiktok-letterbox, instagram-reels, instagram-feed, twitter

Delivery is gated in code. A Sizlecut production always runs inside a
project directory (found via --project-dir, or by searching upward from
the input video for MUSIC_STATUS.json); without one this script
refuses. Two modes:

  --candidates  Render stage-13 candidate exports for the stage-14
                gate. Requires MUSIC_STATUS.json state
                MIXED_UNVERIFIED or VERIFIED (a contract mix exists).
                Receipts are stamped "candidate": true. Candidates are
                not deliverables.
  (default)     Deliverable export. Requires MUSIC_VERIFICATION.json
                with pass and delivery_ready true, MUSIC_STATUS.json
                state VERIFIED, and the verification's master_sha256
                matching the input video. The delivered file is the
                exact gate-verified candidate bytes for that platform
                (hash-checked against the verification record) — never
                a fresh, unchecked render. Delivery also re-measures
                those bytes: the video and audio stream durations, the
                stream span and the container duration must each fit
                project_state.json's target_duration_s within the
                smaller of 5 seconds and 5% of the target, or delivery
                refuses. Without a passed gate there is no deliverable,
                so a music-less or unverified reel cannot be exported
                as finished.

Example:
  python scripts/export_platforms.py master.mp4 youtube-1080 --candidates --output-dir work/candidates
  python scripts/export_platforms.py master.mp4 youtube-1080 --output-dir exports
"""

import argparse
import fcntl
import hashlib
import json
import math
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


def find_project_dir(*starts):
    """Walk upward from each start (file or directory) for MUSIC_STATUS.json."""
    for start in starts:
        here = Path(start).resolve()
        if here.is_file():
            here = here.parent
        for candidate in (here, *here.parents):
            if (candidate / "MUSIC_STATUS.json").is_file():
                return candidate
    return None


def load_json(path, title):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError(f"cannot read {title} ({path}): {error}")
    if not isinstance(data, dict):
        raise ValueError(f"{title} must be a JSON object: {path}")
    return data


def music_status(project):
    status_path = project / "MUSIC_STATUS.json"
    if not status_path.is_file():
        raise ValueError(
            f"delivery gate: stage 7 state missing — {status_path} does not "
            "exist; resume from stage 7 (music selection) and rebuild the "
            "music state before exporting")
    return load_json(status_path, "music status")


def check_delivery_duration(path, project):
    """Measure the file about to be delivered against the recorded target.

    The stage-14 gate measured the candidates it was handed; delivery
    re-measures the exact bytes it places, so a stale, hand-edited or
    mismatched verification record cannot deliver an off-length reel.
    Tolerance is the skill's convention (SKILL.md stages 4 and 14, and
    verify_music.py): the smaller of 5 seconds and 5% of the target.
    """
    state_path = project / "project_state.json"
    if not state_path.is_file():
        raise ValueError(
            f"delivery gate: stage 1 state missing — {state_path} does not "
            "exist; resume from stage 1 (project state and intake) before "
            "delivering")
    state = load_json(state_path, "project state")
    target = state.get("target_duration_s")
    if type(target) not in (int, float) or not math.isfinite(target) or target <= 0:
        raise ValueError(
            "delivery gate: project_state.json has no valid "
            "target_duration_s — the reel length is not on record; resume "
            "from stage 1 (intake) and record it before delivering")
    target = float(target)
    tolerance = min(5.0, 0.05 * target)
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format",
         "-of", "json", str(path)], capture_output=True, text=True)
    if result.returncode:
        raise ValueError(f"delivery gate: cannot probe the export {path}: "
                         f"{result.stderr.strip()[-400:]}")
    info = json.loads(result.stdout)
    streams = info.get("streams", [])
    videos = [s for s in streams if s.get("codec_type") == "video"
              and not s.get("disposition", {}).get("attached_pic")]
    audios = [s for s in streams if s.get("codec_type") == "audio"]
    if len(videos) != 1 or len(audios) != 1:
        raise ValueError(
            "delivery gate: the export must carry exactly one video and "
            "one audio stream to be measured against the target length")
    durations, starts, ends = {}, {}, {}
    for name, stream in (("video", videos[0]), ("audio", audios[0])):
        try:
            duration = float(stream["duration"])
            start = float(stream["start_time"])
        except (KeyError, TypeError, ValueError):
            raise ValueError(f"delivery gate: the export's {name} stream "
                             "has no usable timing to measure")
        if not (math.isfinite(duration) and duration > 0 and math.isfinite(start)):
            raise ValueError(f"delivery gate: the export's {name} stream "
                             "has invalid timing")
        durations[name], starts[name], ends[name] = duration, start, start + duration
    try:
        playback = float(info["format"]["duration"])
    except (KeyError, TypeError, ValueError):
        raise ValueError("delivery gate: the export has no usable container duration")
    if not math.isfinite(playback) or playback <= 0:
        raise ValueError("delivery gate: the export has an invalid container duration")
    span = max(ends.values()) - min(starts.values())
    measured = {**durations, "stream span": span, "container": playback}
    off = [f"{name} {value:.3f}s" for name, value in measured.items()
           if abs(value - target) > tolerance]
    aligned = (abs(starts["video"] - starts["audio"]) <= 0.10
               and abs(ends["video"] - ends["audio"]) <= 0.15
               and abs(playback - span) <= 0.15)
    if off or not aligned:
        detail = "; ".join(off) if off else "streams not aligned"
        raise ValueError(
            f"delivery gate: the finished reel does not fit the recorded "
            f"target length — target {target:g}s ± {tolerance:g}s "
            f"(the smaller of 5s and 5%); measured {detail}. The export "
            "is not delivered; return to the stage whose output is "
            "off-length and re-run the gate on the repaired files")
    return target, tolerance


def require_project(input_path, output_dir, project_dir):
    if project_dir:
        project = Path(project_dir).resolve()
        if not (project / "MUSIC_STATUS.json").is_file():
            raise ValueError(f"delivery gate: no MUSIC_STATUS.json in --project-dir {project}")
        return project
    project = find_project_dir(input_path, output_dir, Path.cwd())
    if project is None:
        raise ValueError(
            "delivery gate: stage 7 state missing — no Sizlecut project "
            "(MUSIC_STATUS.json) found above the input video; resume from "
            "stage 7 (music selection) to rebuild the production state, "
            "then re-enter at this stage; or pass --project-dir")
    return project


def deliver_verified(source, platform, target, project):
    """Place the exact gate-verified candidate bytes for this platform."""
    verification_path = project / "MUSIC_VERIFICATION.json"
    if not verification_path.is_file():
        raise ValueError(
            "delivery gate: MUSIC_VERIFICATION.json is missing — the stage-14 "
            "music gate has not passed, so there is no deliverable export. "
            "Render candidates with --candidates and run verify_music.py first.")
    verification = load_json(verification_path, "music verification")
    if verification.get("pass") is not True or verification.get("delivery_ready") is not True:
        raise ValueError(
            "delivery gate: MUSIC_VERIFICATION.json does not show pass and "
            "delivery_ready true — no deliverable export until the stage-14 "
            "gate passes on the current files")
    status = music_status(project)
    if status.get("state") != "VERIFIED":
        raise ValueError(
            f"delivery gate: MUSIC_STATUS.json state is {status.get('state')!r}, "
            "not VERIFIED — no deliverable export")
    source_hash = sha256(source)
    if verification.get("master_sha256") != source_hash:
        raise ValueError(
            "delivery gate: the input video is not the master the gate "
            "verified (master_sha256 mismatch) — re-render candidates from "
            "the verified master and re-run the gate")
    record = None
    for entry in verification.get("exports", []):
        if isinstance(entry, dict) and entry.get("platform") == platform:
            record = entry
            break
    if record is None:
        raise ValueError(
            f"delivery gate: the passed gate has no verified export for "
            f"{platform} — render it with --candidates and include it in a "
            "fresh gate run")
    candidate = Path(record.get("file", ""))
    if not candidate.is_absolute():
        candidate = (project / candidate)
    if not candidate.is_file() or sha256(candidate) != record.get("sha256"):
        raise ValueError(
            f"delivery gate: the gate-verified {platform} export at {candidate} "
            "is missing or its bytes changed since the gate — re-render "
            "candidates and re-run the gate")
    candidate_receipt = Path(str(candidate) + ".source.json")
    if not candidate_receipt.is_file():
        raise ValueError(f"delivery gate: export receipt missing: {candidate_receipt}")
    receipt_data = load_json(candidate_receipt, "export receipt")
    if receipt_data.get("master_sha256") != source_hash or \
            receipt_data.get("export_sha256") != record.get("sha256"):
        raise ValueError("delivery gate: candidate receipt does not match the verified hashes")
    check_delivery_duration(candidate, project)
    receipt_data["candidate"] = False
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".sizlecut-deliver-", dir=target.parent) as tmp:
        video, receipt = Path(tmp) / "video.mp4", Path(tmp) / "receipt.json"
        shutil.copyfile(candidate, video)
        if sha256(video) != record.get("sha256"):
            raise ValueError("delivery gate: copied export bytes differ from the verified record")
        receipt.write_text(json.dumps(receipt_data, indent=2) + "\n", encoding="utf-8")
        publish(video, receipt, target)
    print(f"[done] {target} ({target.stat().st_size / (1024 * 1024):.1f} MB) — gate-verified bytes")
    return str(target)


def export(input_path, platform, output_dir, candidates=False, project_dir=None):
    if platform not in PRESETS:
        raise ValueError(f"Unknown platform {platform!r}. Available: {', '.join(PRESETS)}")
    source = Path(input_path).resolve(strict=True)
    preset = PRESETS[platform]
    target = Path(output_dir).resolve() / f"{source.stem}{preset['suffix']}.mp4"
    project = require_project(source, output_dir, project_dir)
    if not candidates:
        return deliver_verified(source, platform, target, project)
    status = music_status(project)
    if status.get("state") not in ("MIXED_UNVERIFIED", "VERIFIED"):
        raise ValueError(
            f"delivery gate: MUSIC_STATUS.json state is {status.get('state')!r} — "
            "candidate exports require a contract mix (MIXED_UNVERIFIED or "
            "VERIFIED); a dialogue-only or unmixed reel cannot be exported")
    master_record = status.get("mixed_master")
    if isinstance(master_record, dict) and master_record.get("sha256"):
        if sha256(source) != master_record["sha256"]:
            raise ValueError(
                "delivery gate: the input video is not the mixed master "
                "recorded in MUSIC_STATUS.json — candidates are rendered "
                "from the mixed master, never from the dialogue-only premix")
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
                                       "platform": platform, "candidate": True}, indent=2) + "\n", encoding="utf-8")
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
    parser.add_argument("--candidates", action="store_true",
                        help="Render stage-13 candidate exports for the stage-14 "
                             "gate instead of a deliverable export")
    parser.add_argument("--project-dir", default=None,
                        help="Sizlecut project directory holding MUSIC_STATUS.json "
                             "and MUSIC_VERIFICATION.json (default: discovered "
                             "upward from the input video)")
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
        export(args.video, args.platform, args.output_dir,
               candidates=args.candidates, project_dir=args.project_dir)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"[ERROR] {exc}\n")


if __name__ == "__main__":
    main()
