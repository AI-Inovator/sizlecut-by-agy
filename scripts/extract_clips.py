#!/usr/bin/env python3
"""Extract frame-accurate H.264 clips in the order given.

Usage: extract_clips.py <input_video> <clips_json> [--output-dir ./clips]
Accepts {"clips": [...]} or a list of {start, end, name/label, ...}.
The manifest stores paths relative to its own directory. Existing clips
are reused only when the source, exact range and encoded bytes still match.

Intake gate: the cut stage does not proceed until the reel's length is
on record. The project directory (via --project-dir, or discovered by
searching upward from the video, cut list and output dir for
project_state.json) must hold a project_state.json whose
target_duration_s is a positive finite number and whose
target_duration_source is "asked" (the owner was asked and answered,
or accepted the default when asked) or "defaulted" (the ~120s default
was recorded as defaulted because no answer was obtained). A missing
project, a missing target, or a target with no recorded source refuses
(nonzero exit, nothing cut) — the length is never silently assumed.
"""

import argparse
import fcntl
import hashlib
import json
import math
import os
from fractions import Fraction
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def video_info(path):
    cmd = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_streams",
           "-show_format", "-of", "json", str(path)]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode:
        raise ValueError(f"Cannot probe {path}: {result.stderr.strip()}")
    data = json.loads(result.stdout)
    if not data.get("streams"):
        raise ValueError(f"No video stream in {path}")
    video = data["streams"][0]
    duration = float(video.get("duration", data["format"].get("duration", 0)))
    rate = Fraction(video.get("r_frame_rate", "0/1"))
    if not math.isfinite(duration) or duration <= 0 or rate <= 0:
        raise ValueError(f"No usable video duration or frame rate in {path}")
    return duration, rate


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def find_project_dir(*starts):
    """Walk upward from each start (file or directory) for project_state.json."""
    for start in starts:
        here = Path(start).resolve()
        if here.is_file():
            here = here.parent
        for candidate in (here, *here.parents):
            if (candidate / "project_state.json").is_file():
                return candidate
    return None


def check_duration_intake(project_dir, video, clips, output_dir):
    """Refuse to cut until the chosen length and its source are on record."""
    if project_dir:
        project = Path(project_dir).resolve()
        if not (project / "project_state.json").is_file():
            raise ValueError(
                f"intake gate: stage 1 state missing — no project_state.json "
                f"in --project-dir {project}; resume from stage 1 (project "
                "state and intake) before cutting")
    else:
        project = find_project_dir(video, clips, output_dir, Path.cwd())
        if project is None:
            raise ValueError(
                "intake gate: stage 1 state missing — no Sizlecut project "
                "(project_state.json) found above the video, cut list or "
                "output dir; resume from stage 1 (create the project and "
                "record the reel length at intake) before cutting; or pass "
                "--project-dir")
    try:
        state = json.loads((project / "project_state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError(f"intake gate: cannot read project_state.json in {project}: {error}")
    if not isinstance(state, dict):
        raise ValueError("intake gate: project_state.json must be a JSON object")
    target = state.get("target_duration_s")
    if type(target) not in (int, float) or not math.isfinite(target) or target <= 0:
        raise ValueError(
            "intake gate: project_state.json has no valid target_duration_s — "
            "ask the owner how long the reel should be (about two minutes is "
            "the default) and record her answer before cutting")
    source = state.get("target_duration_source")
    if source not in ("asked", "defaulted"):
        raise ValueError(
            "intake gate: project_state.json does not record how the length "
            "was set — set target_duration_source to \"asked\" (she was asked "
            "and answered, or accepted the default when asked) or \"defaulted\" "
            "(the default was recorded because no answer was obtained); the "
            "length is never silently assumed")
    return project


def clip_is_current(path, identity):
    try:
        meta = json.loads(Path(str(path) + ".meta.json").read_text(encoding="utf-8"))
        return (isinstance(meta, dict)
                and all(meta.get(key) == value for key, value in identity.items())
                and path.is_file() and meta.get("clip_sha256") == sha256(path))
    except (OSError, ValueError):
        return False


def read_requests(config, duration):
    data = json.loads(config.read_text(encoding="utf-8-sig"))
    clips = data.get("clips") if isinstance(data, dict) else data
    if not isinstance(clips, list) or not clips:
        raise ValueError('Supply a nonempty list or an object with a "clips" list')
    requests = []
    filenames = set()
    for i, clip in enumerate(clips):
        if not isinstance(clip, dict):
            raise ValueError(f"Clip {i + 1} must be an object")
        label = str(clip.get("label") or clip.get("name") or f"{i:03d}")
        filename = "clip_" + re.sub(r"[^a-zA-Z0-9._-]", "_", label) + ".mp4"
        # Default macOS filesystems are case-insensitive.
        if filename.casefold() in filenames:
            raise ValueError(f"Clip {i + 1} repeats output name {filename}")
        filenames.add(filename.casefold())
        start, end = float(clip["start"]), float(clip["end"])
        if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end <= duration + 1e-6):
            raise ValueError(f"Clip {label}: range {start}–{end} is outside the {duration:g}s video or empty")
        requests.append((clip, label, filename, start, end))
    return requests


def publish(items, output, stage):
    # All renders passed before publication. On a filesystem error midway
    # through a batch, restore the prior files before releasing the lock.
    backups = stage / "previous"
    backups.mkdir()
    updated = []
    try:
        for item in items:
            target = output / item.name
            if target.exists():
                backup = backups / item.name
                try:
                    os.link(target, backup)
                except OSError:
                    shutil.copy2(target, backup)
            os.replace(item, target)
            updated.append(target)
    except OSError:
        for target in reversed(updated):
            backup = backups / target.name
            if backup.exists():
                os.replace(backup, target)
            else:
                target.unlink()
        raise


def extract(source, config, output):
    source = source.resolve(strict=True)
    stat = source.stat()
    duration, rate = video_info(source)
    requests = read_requests(config, duration)
    reserved = {source, config.resolve()}
    targets = [output / "clips_manifest.json"]
    for _, _, filename, _, _ in requests:
        targets.extend((output / filename, output / (filename + ".meta.json")))
    if any(target.resolve() in reserved for target in targets):
        raise ValueError("Clip outputs and the manifest must differ from the source video and cut list")
    signature = {"source": str(source), "source_size": stat.st_size,
                 "source_mtime_ns": stat.st_mtime_ns, "source_sha256": sha256(source)}
    print(f"Source framerate: {rate} fps")
    manifest = []
    with tempfile.TemporaryDirectory(prefix=".sizlecut-extract-", dir=output) as tmp:
        stage = Path(tmp)
        replacements = []
        for clip, label, filename, start, end in requests:
            target = output / filename
            identity = {**signature, "start": start, "end": end}
            if clip_is_current(target, identity):
                print(f"  [skip] {label} matches this request")
                actual_duration = video_info(target)[0]
            else:
                if target.exists():
                    print(f"  [redo] {label} source, timestamps or clip changed")
                print(f"  Extracting {label} ({start:g}–{end:g}s)")
                rendered = stage / filename
                cmd = ["ffmpeg", "-v", "error", "-xerror", "-y", "-ss", str(start), "-i", str(source),
                       "-t", str(end - start), "-map", "0:v:0", "-map", "0:a:0?", "-c:v", "libx264",
                       "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(rate),
                       "-c:a", "aac", "-b:a", "192k", str(rendered)]
                result = subprocess.run(cmd, capture_output=True, text=True)
                if result.returncode:
                    raise ValueError(f"FFmpeg failed for {label}: {result.stderr[-600:]}")
                actual_duration = video_info(rendered)[0]
                if abs(actual_duration - (end - start)) > float(1 / rate) + .002:
                    raise ValueError(f"Clip {label} encoded {actual_duration:g}s, requested {end-start:g}s")
                sidecar = Path(str(rendered) + ".meta.json")
                write_json(sidecar, {**identity, "source_mtime": stat.st_mtime, "label": label,
                                     "clip_sha256": sha256(rendered)})
                replacements.extend((rendered, sidecar))
            manifest.append({**clip, "label": label, "start": start, "end": end,
                             "path": filename, "duration": actual_duration})
        latest = source.stat()
        if (latest.st_dev, latest.st_ino, latest.st_size, latest.st_mtime_ns, latest.st_ctime_ns) != (
            stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns
        ):
            raise ValueError("Source changed during extraction. Run again with a stable source.")
        manifest_path = stage / "clips_manifest.json"
        write_json(manifest_path, manifest)
        # Keep the previous selection intact on an encoder error. Publish the manifest last.
        publish([*replacements, manifest_path], output, stage)
    print(f"Extracted {len(manifest)}/{len(requests)} clips\nManifest: {output / 'clips_manifest.json'}")


def main():
    parser = argparse.ArgumentParser(description="Extract clips from video")
    parser.add_argument("video", type=Path)
    parser.add_argument("clips", type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("./clips"))
    parser.add_argument("--project-dir", type=Path, default=None,
                        help="Sizlecut project directory holding project_state.json "
                             "(default: discovered upward from the video, cut list "
                             "or output dir)")
    args = parser.parse_args()
    try:
        check_duration_intake(args.project_dir, args.video, args.clips, args.output_dir)
        args.output_dir.mkdir(parents=True, exist_ok=True)
        directory = os.open(args.output_dir, os.O_RDONLY)
        try:
            fcntl.flock(directory, fcntl.LOCK_EX)
            extract(args.video, args.clips, args.output_dir)
        finally:
            os.close(directory)
    except (OSError, ValueError, TypeError, KeyError, ZeroDivisionError) as exc:
        parser.exit(1, f"[ERROR] {exc}\n")


if __name__ == "__main__":
    main()
