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
  --music-start SECS      Start this far into the music track (default: 0).
                          Set from the analyze_music.py timing plan so the
                          track's beats and energy peak land on the edit.
                          The track loops if the remaining length cannot
                          cover the video.
  --duck-threshold FLOAT  Sidechain ducking threshold (default: 0.04)
  --duck-ratio FLOAT      Sidechain ducking ratio (default: 8)
  --no-ducking            Disable speech-responsive sidechain ducking
  --project-dir DIR       Sizlecut project directory (default: discovered
                          by searching upward from the video for
                          MUSIC_STATUS.json)

Music fails closed. Before mixing, this script enforces the stage-12
preconditions in code and refuses (nonzero exit, nothing rendered)
unless all of these hold in the project directory: MUSIC_LICENSE.md
exists (project root or exports/) and documents this exact track by
SHA-256; MUSIC_STATUS.json is SELECTED or MIXED_UNVERIFIED with a
selection record whose track_sha256 matches this music file and whose
analysis_passed is true; and MUSIC_PLAN.json exists, names this exact
track by SHA-256, and its music_start_s matches --music-start.

The music is ducked under the dialogue by a true sidechain compressor
keyed on the speech signal: it dips while someone is talking and comes
back up in the pauses, on top of the intro/background/outro envelope.

Example:
  python scripts/mix_audio.py highlight.mp4 music.wav output.mp4
  python scripts/mix_audio.py highlight.mp4 music.wav output.mp4 --intro-duration 8 --bg-volume 0.2
"""

import subprocess
import json
import sys
import os
import argparse
import hashlib
import math
from pathlib import Path
import tempfile


SAMPLE_RATE = 48000

# States in which a mix (or a corrective re-mix) may run. Stage 7 ends at
# SELECTED; a mix that passed alignment verification sits at
# MIXED_UNVERIFIED until the stage-14 gate promotes it to VERIFIED.
MIXABLE_STATES = ("SELECTED", "MIXED_UNVERIFIED")


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def find_project_dir(start):
    """Walk upward from a file or directory looking for MUSIC_STATUS.json."""
    here = Path(start).resolve()
    if here.is_file():
        here = here.parent
    for candidate in (here, *here.parents):
        if (candidate / "MUSIC_STATUS.json").is_file():
            return candidate
    return None


def check_music_preconditions(project_dir, music_path, music_start):
    """Enforce the stage-12 preconditions. Raise ValueError on any failure."""
    if project_dir is None:
        raise ValueError(
            "music fails closed: stage 7 state missing — no Sizlecut "
            "project (MUSIC_STATUS.json) found above the video file; "
            "resume from stage 7 (music selection) to rebuild the music "
            "state, or pass --project-dir for the production")
    project = Path(project_dir)
    music_hash = sha256_of(music_path)

    status_path = project / "MUSIC_STATUS.json"
    if not status_path.is_file():
        raise ValueError(
            f"music fails closed: stage 7 state missing — {status_path} "
            "does not exist; resume from stage 7 (music selection) before "
            "mixing")
    try:
        status = json.loads(status_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError(f"music fails closed: cannot read {status_path}: {error}")
    state = status.get("state")
    if state not in MIXABLE_STATES:
        raise ValueError(
            f"music fails closed: MUSIC_STATUS.json state is {state!r}, "
            f"must be one of {MIXABLE_STATES} before mixing")
    selection = status.get("selection")
    if not isinstance(selection, dict):
        raise ValueError("music fails closed: MUSIC_STATUS.json has no selection record")
    if selection.get("track_sha256") != music_hash:
        raise ValueError(
            "music fails closed: the selection record in MUSIC_STATUS.json is "
            "for a different track (track_sha256 does not match this music file)")
    if selection.get("analysis_passed") is not True:
        raise ValueError(
            "music fails closed: the selection record does not show a passed "
            "measured analysis (selection.analysis_passed is not true)")

    license_paths = [project / "MUSIC_LICENSE.md", project / "exports" / "MUSIC_LICENSE.md"]
    license_found = False
    for candidate in license_paths:
        if not candidate.is_file():
            continue
        # The hash must appear on a line that labels it as the track's
        # SHA-256 (e.g. "Track SHA-256: <hash>") — a bare mention of the
        # hash anywhere in the file's prose is not a license record for
        # this track.
        for line in candidate.read_text(
                encoding="utf-8", errors="replace").splitlines():
            normalized = line.lower().replace("_", "-")
            if ("sha-256" in normalized or "sha256" in normalized) \
                    and music_hash in normalized:
                license_found = True
                break
        if license_found:
            break
    if not license_found:
        raise ValueError(
            "music fails closed: MUSIC_LICENSE.md documenting this exact track "
            "(a line labelling its SHA-256, e.g. \"Track SHA-256: <hash>\") "
            "was not found in the project root or exports/ — "
            "document the license under stage 7 before mixing")

    plan_path = project / "MUSIC_PLAN.json"
    if not plan_path.is_file():
        raise ValueError(
            f"music fails closed: stage 12 state missing — {plan_path} "
            "does not exist; resume from stage 12 (run the analyze_music.py "
            "timing plan) before mixing")
    try:
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError(f"music fails closed: cannot read {plan_path}: {error}")
    if plan.get("track_sha256") != music_hash:
        raise ValueError(
            "music fails closed: MUSIC_PLAN.json is for a different track "
            "(track_sha256 does not match this music file)")
    planned_start = plan.get("music_start_s")
    if not isinstance(planned_start, (int, float)) or isinstance(planned_start, bool):
        raise ValueError("music fails closed: MUSIC_PLAN.json has no numeric music_start_s")
    if abs(float(planned_start) - float(music_start)) > 0.05:
        raise ValueError(
            f"music fails closed: --music-start {music_start} does not match the "
            f"timing plan's music_start_s {planned_start} — mix with the planned "
            "offset, or re-run the plan with the new constraint")
    return project


def probe_input(path):
    """Return the source duration and demuxer name."""
    cmd = [
        "ffprobe", "-v", "quiet",
        "-print_format", "json",
        "-show_format", path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    data = json.loads(result.stdout)
    return float(data["format"]["duration"]), data["format"]["format_name"]


def build_volume_expression(intro_vol, intro_dur, fade_dur, bg_vol, bg_end, outro_fade):
    """Build FFmpeg volume expression for music envelope."""
    # A short reel can reach its final fade before the intro ramp has finished.
    # Apply the two gains independently and allow either ramp to have zero length.
    if fade_dur > 0:
        body = (f"{intro_vol}+({bg_vol}-{intro_vol})*"
                f"clip((t-{intro_dur})/{fade_dur},0,1)")
    else:
        body = f"if(lt(t,{intro_dur}),{intro_vol},{bg_vol})"
    if outro_fade > 0:
        end = f"clip(({bg_end + outro_fade}-t)/{outro_fade},0,1)"
    else:
        end = f"lt(t,{bg_end})"
    return f"({body})*({end})".replace(",", "\\,")


def run_ffmpeg(args):
    result = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-y", *map(str, args)],
        capture_output=True, text=True)
    if result.returncode:
        raise ValueError(f"FFmpeg exited {result.returncode}: {result.stderr[-800:].strip()}")


def mix_audio(video_path, music_path, output_path,
              intro_vol=0.7, intro_dur=5, fade_dur=3,
              bg_vol=0.12, bg_end=None, outro_fade=5,
              speech_boost=1.8, music_start=0.0,
              duck_threshold=0.04, duck_ratio=8.0, ducking=True,
              project_dir=None):
    """Mix a planned, sample-accurate music bed on the finished reel's timeline."""
    output = Path(output_path)
    try:
        for path in (video_path, music_path):
            if not Path(path).is_file():
                raise ValueError(f"input file not found: {path}")
            if output.exists() and output.samefile(path):
                raise ValueError("the output would overwrite an input")
        resolved_project = (Path(project_dir) if project_dir
                            else find_project_dir(video_path))
        check_music_preconditions(resolved_project, music_path, music_start)
        settings = (intro_vol, intro_dur, fade_dur, bg_vol, outro_fade,
                    speech_boost, music_start, duck_threshold, duck_ratio)
        if bg_end is not None:
            settings += (bg_end,)
        if any(not math.isfinite(x) or x < 0 for x in settings):
            raise ValueError("mix settings must be finite and nonnegative")
        seconds, container = probe_input(video_path)
        if not math.isfinite(seconds) or seconds <= 0:
            raise ValueError("could not measure the finished reel duration")
        samples = round(seconds * SAMPLE_RATE)
        if bg_end is None:
            outro_fade = min(outro_fade, seconds)
            bg_end = seconds - outro_fade
        end_sample = min(samples, round((bg_end + outro_fade) * SAMPLE_RATE))
        start_sample = round(music_start * SAMPLE_RATE)
        expression = build_volume_expression(intro_vol, intro_dur, fade_dur,
                                             bg_vol, bg_end, outro_fade)
        # Decode once before looping. Reopening a compressed stream can replay
        # encoder delay on each wrap. Raw stereo PCM has no codec priming or
        # container timestamps. A disk spool bounds RAM even for long tracks.
        with tempfile.TemporaryDirectory(prefix=".sizlecut-mix-", dir=output.parent) as tmp:
            pcm = Path(tmp) / "music.f32le"
            # A silent, explicitly zero-length envelope still needs a valid source.
            needed = max(1, start_sample + end_sample)
            run_ffmpeg(["-i", music_path, "-map", "0:a:0", "-af",
                        f"aresample={SAMPLE_RATE},atrim=end_sample={needed}",
                        "-ac", "2", "-ar", SAMPLE_RATE, "-f", "f32le", pcm])
            available = pcm.stat().st_size // 8  # two float32 channels
            if available == 0:
                raise ValueError("music stream contains no decoded samples")
            start_sample %= available
            speech = (f"[0:a:0]aresample={SAMPLE_RATE}:async=1:first_pts=0,"
                      f"aformat=sample_fmts=fltp:channel_layouts=stereo,"
                      f"apad=whole_len={samples},atrim=end_sample={samples},"
                      f"volume={speech_boost}")
            music = (f"[1:a:0]atrim=start_sample={start_sample}:end_sample={start_sample + end_sample},"
                     f"asetpts=N/SR/TB,afade=t=in:d=0.05,"
                     f"volume={expression}:eval=frame,apad=whole_len={samples},"
                     f"atrim=end_sample={samples}[bed]")
            if ducking:
                speech += ",asplit=2[speech][key]"
                music += (f";[bed][key]sidechaincompress=threshold={duck_threshold}:"
                          f"ratio={duck_ratio}:attack=20:release=350:makeup=1[music]")
                bed = "[music]"
            else:
                speech += "[speech]"
                bed = "[bed]"
            # Keep the historical 1/2 amix gain, including during padded pauses.
            # Oversampled, latency-compensated limiting preserves the planned
            # alignment while leaving headroom for the final AAC transcode.
            mixed = (f"[speech]{bed}amix=inputs=2:duration=first:normalize=1,"
                     f"aresample=192000,alimiter=limit=0.86:level=0:latency=1,"
                     f"aresample={SAMPLE_RATE},atrim=end_sample={samples}[aout]")
            staged = Path(tmp) / ("render" + output.suffix)
            print(f"Mixing {seconds:.3f}s of {Path(video_path).name} with "
                  f"{Path(music_path).name} from {music_start:.3f}s.")
            # Matroska can omit DTS on reordered frames. Encode those frames
            # on their presentation clock before writing an MP4 master.
            video_codec = (["-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p"]
                           if "matroska" in container.split(",") else ["-c:v", "copy"])
            run_ffmpeg(["-i", video_path, "-stream_loop", "-1", "-f", "f32le",
                        "-ar", SAMPLE_RATE, "-ac", "2", "-i", pcm,
                        "-filter_complex", ";".join((speech, music, mixed)),
                        "-map", "0:v:0", "-map", "[aout]", *video_codec,
                        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", staged])
            if staged.stat().st_size == 0:
                raise ValueError("FFmpeg did not produce a master")
            os.replace(staged, output)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print(f"[ERROR] {error}", file=sys.stderr)
        return False
    # Bind the export path to this exact master: candidate exports must
    # be rendered from the file recorded here, never from the premix.
    try:
        status_path = resolved_project / "MUSIC_STATUS.json"
        status = json.loads(status_path.read_text(encoding="utf-8"))
        status["mixed_master"] = {"file": str(output), "sha256": sha256_of(output)}
        status_path.write_text(json.dumps(status, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError) as error:
        print(f"[WARN] mixed, but could not record the master in "
              f"MUSIC_STATUS.json: {error}", file=sys.stderr)
    print(f"[done] {output.name} ({output.stat().st_size / (1024 * 1024):.1f} MB)")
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
    parser.add_argument("--music-start", type=float, default=0.0,
                        help="Start this far into the music track "
                             "(from the analyze_music.py timing plan)")
    parser.add_argument("--duck-threshold", type=float, default=0.04,
                        help="Sidechain ducking threshold (default: 0.04)")
    parser.add_argument("--duck-ratio", type=float, default=8.0,
                        help="Sidechain ducking ratio (default: 8)")
    parser.add_argument("--no-ducking", action="store_true",
                        help="Disable speech-responsive sidechain ducking")
    parser.add_argument("--project-dir", default=None,
                        help="Sizlecut project directory holding MUSIC_STATUS.json, "
                             "MUSIC_LICENSE.md and MUSIC_PLAN.json (default: "
                             "discovered upward from the video file)")
    args = parser.parse_args()

    ok = mix_audio(
        args.video, args.music, args.output,
        intro_vol=args.intro_volume,
        intro_dur=args.intro_duration,
        fade_dur=args.fade_duration,
        bg_vol=args.bg_volume,
        bg_end=args.bg_end,
        outro_fade=args.outro_fade,
        speech_boost=args.speech_boost,
        music_start=args.music_start,
        duck_threshold=args.duck_threshold,
        duck_ratio=args.duck_ratio,
        ducking=not args.no_ducking,
        project_dir=args.project_dir
    )
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
