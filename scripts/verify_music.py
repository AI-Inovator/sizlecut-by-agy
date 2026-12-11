#!/usr/bin/env python3
"""Check the selected track, timing, rights record and actual exported audio.

Run after export_platforms.py. Both standard exports must pass --finalize
to move a production from MIXED_UNVERIFIED to VERIFIED. An ordinary check
accepts only VERIFIED and never changes the production state.
"""
import argparse
from datetime import date
import fcntl
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlsplit

import numpy as np

import analyze_music as music


def mapping(value, title):
    if not isinstance(value, dict):
        raise ValueError(f"{title} must be a JSON object")
    return value


def required_string(value, title):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"missing {title}")
    return value.strip()


class Evidence:
    """Remember exact bytes and detect a concurrent change before reporting."""
    def __init__(self):
        self.hashes = {}

    def digest(self, path):
        path = Path(path).resolve()
        if path not in self.hashes:
            self.hashes[path] = music.sha256_of(path)
        return self.hashes[path]

    def read(self, path):
        data = Path(path).read_bytes()
        if hashlib.sha256(data).hexdigest() != self.digest(path):
            raise ValueError(f"changed during inspection: {path}")
        return data

    def json(self, path):
        return json.loads(self.read(path))

    def unchanged(self):
        return all(p.is_file() and music.sha256_of(p) == digest for p, digest in self.hashes.items())


def documented_license(raw, method, title, track_digest):
    fields = {}
    extra_lines = []
    headings = []
    for line in raw.splitlines():
        clean = line.replace("**", "").strip()
        if not clean or clean in ("```", "```text", "```markdown"):
            continue
        match = re.fullmatch(r"(?:[-*] )?([A-Za-z][A-Za-z _/0-9-]*):\s*(.*?)\s*", clean)
        if match:
            key, value = " ".join(match[1].lower().split()), match[2].strip()
            if key in fields:
                raise ValueError(f"duplicate license field {key}")
            fields[key] = value
        elif clean.startswith("#") and not fields:
            headings.append(clean.lstrip("#").strip())
        else:
            extra_lines.append(clean)
    def field(key):
        value = required_string(fields.get(key), key)
        if value.casefold() in ("tbd", "unknown", "pending", "...", "n/a"):
            raise ValueError(f"unfinished license field {key}")
        return value
    if field("track") != title or field("track sha-256") != track_digest:
        raise ValueError("license record belongs to a different track title or file")
    if method == "user_supplied":
        date.fromisoformat(field("date"))
        if field("source").casefold() != "user-supplied at her direction" or field("rights").casefold() != "not verified":
            raise ValueError("owner-supplied record must state the source and that rights were not verified")
        metadata = {"track", "artist", "track sha-256", "date", "source", "rights", "credit", "attribution"}
        unknown = sorted(fields.keys() - metadata)
        if unknown or extra_lines:
            # A separate template prevents a claim in a new field or an
            # unstructured sentence from contradicting the required declaration.
            raise ValueError("owner-supplied record contains unsupported text or claims rights clearance: "
                             + (", ".join(unknown) if unknown else extra_lines[0]))
        notes = " ".join([*headings, fields.get("credit", ""), fields.get("attribution", "")])
        notes = re.sub(r"\b(?:rights|licen[cs]e)\s*(?:[:=-]\s*)?(?:(?:are|were|is|was)\s+)?not verified\b", "", notes, flags=re.I)
        if re.search(r"\b(?:licen[cs]e|rights|permissions?)\W+(?:(?:is|are|were|was)\s+)?(?:verified|cleared|granted|confirmed|approved)\b|"
                     r"\b(?:verified|cleared|granted|confirmed|approved)\s+(?:(?:the|all)\s+)?(?:licen[cs]e|rights|permissions?)\b|"
                     r"\b(?:cleared|permitted|granted|approved|licensed|authori[sz]ed)\s+(?:for|to|by|on)\b", notes, re.I):
            raise ValueError("owner-supplied record also claims rights clearance")
        return
    date.fromisoformat(field("date checked"))
    for key in ("artist", "source", "license", "attribution", "monetization", "content id", "restrictions"):
        field(key)
    urls = ["license url"]
    if method == "generated":
        for key in ("service", "plan tier", "generation prompt"):
            field(key)
        if not fields.get("track url"):
            field("generation id")
        else:
            urls.append("track url")
    else:
        urls.append("track url")
    for key in urls:
        url = urlsplit(field(key))
        if url.scheme not in ("http","https") or not url.netloc:
            raise ValueError(f"invalid {key}")
    for key in ("synchronization","trimming","commercial promotional use","youtube","instagram"):
        if field(key).casefold() != "permitted":
            raise ValueError(f"record does not affirm {key} permission")


TEMPO_WORDS = {
    "faster": "faster", "speed up": "faster", "increase the tempo": "faster",
    "slower": "slower", "slow it down": "slower", "decrease the tempo": "slower",
}


def relative_tempo(preferences, actual, project, files):
    directions = preferences.get("directions", [])
    words = {TEMPO_WORDS[w.strip().casefold()] for w in directions
             if isinstance(w, str) and w.strip().casefold() in TEMPO_WORDS}
    record = preferences.get("relative_tempo")
    if not words and record is None:
        return None
    record = mapping(record, "relative tempo comparison")
    direction = TEMPO_WORDS.get(required_string(record.get("direction"), "tempo direction").casefold())
    if direction is None or (words and words != {direction}):
        raise ValueError("missing or conflicting relative tempo direction")
    previous_file = project / required_string(record.get("previous_track_file"), "relative tempo previous_track_file")
    previous_hash = files.digest(previous_file)
    if previous_hash != record.get("previous_track_sha256"):
        raise ValueError("relative tempo reference differs from the rejected track hash")
    if previous_hash == actual.get("sha256"):
        raise ValueError("the proposed replacement is the previously rejected track")
    measured = music.analyze_track(str(previous_file))
    if "error" in measured or measured.get("sha256") != previous_hash:
        raise ValueError("could not reproduce analysis of the rejected track")
    old, new, recorded = measured.get("bpm"), actual.get("bpm"), record.get("previous_bpm")
    if any(not music.finite_number(v) or v <= 0 for v in (old, new, recorded)):
        raise ValueError("relative tempo requires positive measured BPMs for the rejected and current tracks")
    # Displayed BPMs may be rounded to one decimal. Compare the two full
    # measurements when deciding whether the requested direction is satisfied.
    if not math.isclose(old, recorded, rel_tol=0.0, abs_tol=0.0500001):
        raise ValueError("recorded previous BPM does not match the rejected track")
    if not (new > old if direction == "faster" else new < old):
        raise ValueError(f"relative tempo request {direction} failed: rejected {old}, current {new}")
    return {"direction": direction, "previous_track_sha256": previous_hash,
            "previous_bpm": old, "current_bpm": new}


def profile_list(selection, preferences):
    profiles = selection.get("applied_profiles", [])
    if not isinstance(profiles, list):
        raise ValueError("applied_profiles must be a list")
    names = list(profiles)
    if "applied_profile" in selection and selection["applied_profile"] is not None:
        applied = selection["applied_profile"]
        names.extend(applied if isinstance(applied, list) else [applied])
    def name(item):
        label = item.get("name") if isinstance(item, dict) else item
        return music.canonical_profile(required_string(label, "profile"))
    selected = {name(item) for item in names}
    for key in ("styles", "directions"):
        requested = preferences.get(key, [])
        if not isinstance(requested, list):
            raise ValueError(f"music_preferences.{key} must be a list")
        for item in requested:
            if key == "directions" and isinstance(item, str) and item.strip().casefold() in TEMPO_WORDS:
                continue
            if name(item) not in selected:
                raise ValueError(f"requested profile absent from selection: {item}")
    return names


def check_analysis(data, actual, selection, method, preferences):
    entries = data if isinstance(data, list) else [data]
    candidates = [x for x in entries if isinstance(x, dict) and actual.get("sha256")
                  and x.get("sha256") == actual["sha256"] and "error" not in x]
    # File paths can move when a winner is copied out of music-candidates.
    # All measurements, including the beat grid and energy arc, must still match.
    keys = set(actual) - {"file"}
    if not any(all(k in e and e[k] == actual[k] for k in keys) for e in candidates):
        raise ValueError("no hash-bound analysis entry reproduces the current track measurements")
    profiles = profile_list(selection, preferences)
    decisions = []
    if method == "user_supplied":
        decisions.append(music.measure_technical(actual))
    if profiles:
        decisions.append(music.measure_selection(actual, profiles))
    elif method != "user_supplied":
        decisions.append(music.measure_selection(actual))
    for ok, why in decisions:
        if not ok:
            raise ValueError(why)
    return " | ".join(str(why) for _, why in decisions)


def dialogue_residual(signal, dialogue):
    """Fit the dialogue gain in short blocks; a louder speech-only render has no independent bed."""
    n = min(len(signal), len(dialogue))
    result = signal.copy()
    block = music.MATCH_RATE // 10
    for lo in range(0, n, block):
        hi = min(n, lo + block)
        d = dialogue[lo:hi]
        energy = float(np.sum(d*d))
        if energy > 1e-10:
            gain = float(np.sum(result[lo:hi]*d)) / energy
            result[lo:hi] -= gain * d
    return result


def bed_evidence(signal, dialogue, reference, plan, tolerance):
    cards = music.measure_cards(signal, reference, plan, tolerance)
    body_start, body_end = plan["intro_s"], plan["reel_duration_s"] - plan["outro_s"]
    if body_end - body_start < 0.25 or abs(len(dialogue)-len(signal))/music.MATCH_RATE > 0.15:
        raise ValueError("finished dialogue reference and export must cover the same timeline, including both cards")
    residual = dialogue_residual(signal, dialogue)
    n = max(1, math.ceil((body_end-body_start)/2.0))
    body = []
    for i in range(n):
        lo = body_start + (body_end-body_start)*i/n
        hi = body_start + (body_end-body_start)*(i+1)/n
        clip = reference[round(lo*music.MATCH_RATE):round(hi*music.MATCH_RATE)]
        ref_db = music.to_db(float(np.sqrt(np.mean(clip*clip))))
        if ref_db < -60:
            body.append({"start_s":round(lo,3),"end_s":round(hi,3),"source_rest":True})
            continue
        measurement = music.match_window(residual, reference, lo, hi, radius=tolerance+0.10)
        measurement["pass"] = (measurement["correlation"] >= 0.22 and measurement["matched_rms_db"] >= -62
                               and abs(measurement["lag_s"]) <= tolerance)
        body.append(measurement)
    active = [m for m in body if "pass" in m]
    return {"pass": bool(active) and cards["pass"] and all(m["pass"] for m in active),
            "cards":cards["measurements"], "body":body}


def audio_matches_master(export, master):
    """Compare both channels throughout the reel, allowing ordinary AAC encoding noise."""
    if abs(len(export) - len(master)) / music.MATCH_RATE > 0.08:
        return False, "audio lengths differ"
    n = min(len(export), len(master))
    step = music.MATCH_RATE
    worst = 100.0
    for start in range(0,n,step):
        source = master[start:min(n,start+step)].astype(np.float64)
        actual = export[start:min(n,start+step)].astype(np.float64)
        rms = np.sqrt(np.mean(source*source,axis=0))
        err = np.sqrt(np.mean((source-actual)**2, axis=0))
        if np.any(err > np.maximum(0.00045, rms*0.125)):
            return False, f"decoded channel differs from master at {start/step:.2f}s"
        active = rms > 0.004
        if np.any(active):
            worst = min(worst, float(np.min(20*np.log10(rms[active]/np.maximum(err[active],1e-12)))))
    return True, f"decoded channels match throughout; weakest active second {worst:.1f} dB signal/error"


def media_streams(path):
    r = subprocess.run(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(path)],capture_output=True,check=True)
    info = json.loads(r.stdout)
    streams = info["streams"]
    videos = [s for s in streams if s["codec_type"] == "video" and not s.get("disposition",{}).get("attached_pic")]
    audios = [s for s in streams if s["codec_type"] == "audio"]
    if len(videos) != 1 or len(audios) != 1:
        raise ValueError("platform export requires exactly one program video and one audio stream")
    return videos[0], audios[0], info["format"]


def runtime_target(project_state):
    if "target_duration_s" not in project_state:
        raise ValueError(
            "project_state.target_duration_s is missing — the target reel "
            "length was never recorded at intake (stage 1); the gate does "
            "not assume a length, so record target_duration_s and "
            "target_duration_source at intake before verifying")
    target = project_state.get("target_duration_s")
    if type(target) not in (int, float) or not math.isfinite(target) or target <= 0:
        raise ValueError("project_state.target_duration_s must be a positive finite number of seconds")
    source = project_state.get("target_duration_source")
    if source not in ("asked", "defaulted"):
        raise ValueError(
            "project_state.target_duration_source must be \"asked\" or "
            f"\"defaulted\" — the recorded length has no valid source "
            f"(found {source!r}); record how the length was set at intake "
            "before verifying")
    return float(target), min(5.0, 0.05 * target)


def measured_runtime(video, audio, container, target, tolerance):
    durations = {}
    starts = {}
    ends = {}
    for name, stream in (("video", video), ("audio", audio)):
        duration = float(stream["duration"])
        start = float(stream["start_time"])
        if not (math.isfinite(duration) and duration > 0 and math.isfinite(start)):
            raise ValueError(f"invalid {name} stream timing")
        durations[name] = duration
        starts[name] = start
        ends[name] = start + duration
    playback = float(container["duration"])
    if not math.isfinite(playback) or playback <= 0:
        raise ValueError("invalid container playback duration")
    span = max(ends.values()) - min(starts.values())
    timeline = {"container_duration_s": playback, "stream_span_s": span,
                "stream_starts_s": starts, "stream_ends_s": ends}
    # The target allows editorial leeway. A displaced audio track or silent
    # tail still violates the mix timing even if the duration is in that range.
    on_target = all(abs(length - target) <= tolerance for length in (*durations.values(), span, playback))
    aligned = (abs(starts["video"] - starts["audio"]) <= music.MAX_TIMING_ERROR
               and abs(ends["video"] - ends["audio"]) <= 0.15
               and abs(playback - span) <= 0.15)
    return durations, timeline, on_target and aligned


def verify(args, result):
    project = Path(args.project_dir).resolve()
    files = Evidence()
    checks, records = result["checks"], result["exports"]
    def check(name, passed, detail):
        checks.append({"check":name, "pass":bool(passed), "detail":str(detail)})
    status_path = project / "MUSIC_STATUS.json"
    status = mapping(files.json(status_path), "music status")
    state = status.get("state")
    result["music_status_state"] = state
    allowed = {"MIXED_UNVERIFIED", "VERIFIED"} if args.finalize else {"VERIFIED"}
    check("state_verified", state in allowed, f"input state {state!r}")
    if state not in allowed:
        return
    selection = mapping(status.get("selection"), "selection")
    method = selection.get("method")
    check("measured_selection", method in ("agent","generated","user_supplied") and
          selection.get("analysis_passed") is True, f"method {method!r}; measured pass required")
    track = mapping(status.get("track"), "track")
    track_path = project / required_string(track.get("file"), "track.file")
    title = required_string(track.get("title"), "track.title")
    track_hash = files.digest(track_path)
    result["track_sha256"] = track_hash
    check("track_hash", selection.get("track_sha256") == track_hash, track_hash)
    analysis_path = project / required_string(selection.get("analysis_file"), "selection.analysis_file")
    data = files.json(analysis_path)
    actual = music.analyze_track(str(track_path))
    prefs_path = project / "project_state.json"
    project_state = mapping(files.json(prefs_path), "project state")
    prefs = project_state.get("music_preferences", {})
    target, length_tolerance = runtime_target(project_state)
    result["target_duration_s"] = target
    result["duration_tolerance_s"] = length_tolerance
    check("analysis_verified", True, check_analysis(data,actual,selection,method,mapping(prefs,"music preferences")))
    tempo = relative_tempo(prefs, actual, project, files)
    if tempo is not None:
        result["relative_tempo"] = tempo
        check("relative_tempo", True, tempo)
    result["analysis_sha256"] = files.digest(analysis_path)
    if "analysis_sha256" in selection:
        check("analysis_hash", result["analysis_sha256"] == selection["analysis_sha256"], result["analysis_sha256"])

    license_paths = list(dict.fromkeys(p.resolve() for p in [project/"MUSIC_LICENSE.md",
                             project/"exports"/"MUSIC_LICENSE.md",
                             *(Path(e).absolute().parent/"MUSIC_LICENSE.md" for e in args.exports)] if p.is_file()))
    if not license_paths:
        raise ValueError("MUSIC_LICENSE.md missing")
    for p in license_paths:
        documented_license(files.read(p).decode("utf-8"),method,title,track_hash)
    check("license_documented", True, f"{method}, {title}; rights basis checked in {len(license_paths)} record(s)")
    if not args.master or not args.dialogue_only:
        raise ValueError("both --master and --dialogue-only (finished premix including cards) are required")
    if Path(args.master).resolve() == Path(args.dialogue_only).resolve():
        raise ValueError("master and finished premix must be distinct")
    plan_path, al_path = project/"MUSIC_PLAN.json", project/"MUSIC_ALIGNMENT.json"
    plan = mapping(files.json(plan_path),"plan")
    music.validate_timing_plan(plan, actual)
    check("plan_targets_requested_length", abs(plan["reel_duration_s"]-target) <= length_tolerance,
          f"plan {plan['reel_duration_s']}s, target {target:g} ± {length_tolerance:g}s")
    streams = media_streams(args.master)
    durations, timeline, on_target = measured_runtime(*streams, target, length_tolerance)
    result["master_stream_durations_s"] = durations
    result["master_timeline"] = timeline
    check("master_runtime", on_target, timeline)
    master_hash, plan_hash = files.digest(args.master), files.digest(plan_path)
    result.update({"master_sha256":master_hash,"plan_sha256":plan_hash,"alignment_sha256":files.digest(al_path),
                   "dialogue_sha256":files.digest(args.dialogue_only)})
    al = mapping(files.json(al_path),"alignment")
    check("alignment_hashes", al.get("pass") is True and plan.get("track_sha256")==track_hash
          and al.get("track_sha256")==track_hash and al.get("plan_sha256")==plan_hash
          and al.get("master_sha256")==master_hash and al.get("export_sha256")==master_hash
          and al.get("music_start_s")==plan["music_start_s"], "track, exact plan bytes, master and offset")
    reference = music.waveform(track_path,start=plan["music_start_s"],duration=plan["reel_duration_s"])
    dialogue, master = music.waveform(args.dialogue_only), music.waveform(args.master)
    tolerance = al.get("tolerance_s", music.MAX_TIMING_ERROR)
    reproduced = music.measure_cards(master,reference,plan,tolerance)
    check("alignment_reproduced", reproduced["pass"] and all(al.get(k)==v for k,v in reproduced.items()),
          "current master; both independent timing windows")
    master_body = bed_evidence(master,dialogue,reference,plan,tolerance)
    result["master_bed"] = master_body
    check("master_has_selected_track", master_body["pass"], "intro, dialogue body and outro")
    master_stereo = music.waveform(args.master,channels=2)
    platforms, seen = set(), set()
    standard = {"youtube-1080":(1920,1080), "instagram-reels":(1080,1920)}
    for exp in args.exports:
        path = Path(exp)
        label = path.name
        rec = {"file": str(path)}
        records.append(rec)
        try:
            exp_hash = files.digest(path)
            rec["sha256"] = exp_hash
            receipt_path = Path(str(path)+".source.json")
            receipt = mapping(files.json(receipt_path),"export receipt")
            rec["receipt_sha256"] = files.digest(receipt_path)
            platform = rec["platform"] = required_string(receipt.get("platform"), "receipt.platform")
            check(f"export_hashes:{label}", receipt.get("master_sha256")==master_hash and
                  receipt.get("export_sha256")==exp_hash and exp_hash not in seen and platform not in platforms,
                  f"{platform}, current master and export hashes")
            platforms.add(platform)
            seen.add(exp_hash)
            video, audio, container = media_streams(path)
            rec["stream_durations_s"], rec["timeline"], on_target = measured_runtime(
                video, audio, container, target, length_tolerance)
            check(f"runtime:{label}", on_target, rec["timeline"])
            shape = (video["width"], video["height"])
            check(f"streams:{label}",video["codec_name"]=="h264" and audio["codec_name"]=="aac" and
                  (platform not in standard or standard[platform]==shape), f"{shape}, {video['codec_name']}/{audio['codec_name']}")
            match, detail = audio_matches_master(music.waveform(path,channels=2), master_stereo)
            check(f"decoded_master_match:{label}",match,detail)
            bed = rec["bed"] = bed_evidence(music.waveform(path), dialogue, reference, plan, tolerance)
            check(f"selected_track_in_export:{label}",bed["pass"],"selected waveform on both cards and through dialogue")
        except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as exc:
            check(f"export:{label}",False,exc)
    complete = set(standard) <= platforms
    if args.finalize:
        check("standard_delivery_pair",complete,"requires distinct YouTube 1080 and Instagram Reels exports")
    check("inputs_unchanged",files.unchanged(),"all inspected files still match their sampled hashes")
    result["pass"] = all(c["pass"] for c in checks)
    result["delivery_ready"] = result["pass"] and complete
    if result["delivery_ready"] and args.finalize and state == "MIXED_UNVERIFIED":
        status["state"] = "VERIFIED"
        music.write_record(status_path,status)
        result["music_status_state"] = "VERIFIED"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--project-dir", required=True)
    p.add_argument("--export",dest="exports",action="append",required=True)
    p.add_argument("--master")
    p.add_argument("--dialogue-only")
    p.add_argument("--finalize",action="store_true")
    args = p.parse_args()
    result = {"gate":"music","pass":False,"delivery_ready":False,"checks":[],"exports":[]}
    project = Path(args.project_dir)
    try:
        with (project/".music-verification.lock").open("a") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            try:
                verify(args,result)
            except (OSError,ValueError,KeyError,TypeError,IndexError,ArithmeticError,subprocess.SubprocessError) as exc:
                result["checks"].append({"check":"required_evidence","pass":False,"detail":str(exc)})
                result["pass"] = result["delivery_ready"] = False
            music.write_record(project/"MUSIC_VERIFICATION.json", result)
    except OSError as exc:
        print(f"FAIL verification report: {exc}",file=sys.stderr)
        return 1
    for c in result["checks"]:
        print(f"{'PASS' if c['pass'] else 'FAIL'} {c['check']} — {c['detail']}")
    return 0 if result["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
