#!/usr/bin/env python3
"""Measured music analysis, timing plans and alignment verification.

Sizlecut's music decisions are made from measurements of the actual audio,
never from library tags or titles. This script is the measuring tool. It
uses FFmpeg and FFprobe. Waveform verification also uses NumPy.

Usage:
  analyze_music.py analyze <track> [<track> ...] [--json <out.json>]
      Measure each track: duration, tempo (BPM), beat grid, loudness,
      dynamics, onset density, energy arc, and a sizzle-fitness verdict.

  analyze_music.py plan --track <track> --manifest <edit_manifest.json>
      --intro <secs> --outro <secs> [--reel-duration <secs>]
      [--music-start <secs>] [--target-peak <reel-secs>]
      [--exclude-section <start:end> ...] [--out <plan.json>]
      Choose where in the track the reel's music bed should start so the
      track's beats land on the edit's cut points and the track's energy
      peak lands on the reel's peak clips. Prints the before/after
      beat-to-cut distances (cold start at 0:00 vs the planned offset).
      Owner-directed constraints are honored: --music-start forces the
      offset, --target-peak requires the track's peak to land within
      1.5 s of that reel time (the plan fails if no offset can),
      --exclude-section keeps the named track section out of the bed.
      The plan records the track's SHA-256 and whether the peak landed
      on the reel's peak segment (peak_ok).

  analyze_music.py verify --export <mixed_master> --plan <plan.json>
      --track <track> [--out MUSIC_ALIGNMENT.json] [--tolerance 0.10]
      Measure the finished mix itself: cross-correlate the music-dominant
      card windows of the export against the planned track segment and
      report the actual beat-phase error. Exit 0 only if the measured
      error is within tolerance.
"""

import argparse
import array
import hashlib
import json
import math
import os
import subprocess
import sys


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

SR = 16000            # decode sample rate (mono)
WIN = 1024            # onset frame window (samples)
HOP = 512             # onset frame hop (samples) -> 32 ms per frame
DT = HOP / SR         # seconds per onset frame


# --------------------------------------------------------------------------
# Decoding and basic signal helpers (stdlib only)
# --------------------------------------------------------------------------

def decode_pcm(path):
    """Decode audio to mono float samples at SR via ffmpeg."""
    r = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", path,
         "-map", "0:a:0", "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
        capture_output=True)
    if r.returncode != 0 or not r.stdout or len(r.stdout) % 4:
        return None
    a = array.array("f")
    a.frombytes(r.stdout)
    if sys.byteorder != "little":
        a.byteswap()
    return a


def probe_duration(path):
    r = subprocess.run(
        ["ffprobe", "-v", "quiet", "-print_format", "json",
         "-show_format", path],
        capture_output=True, text=True)
    if r.returncode != 0:
        return None
    try:
        return float(json.loads(r.stdout)["format"]["duration"])
    except (json.JSONDecodeError, KeyError, TypeError, ValueError):
        return None


def prefix_squares(samples):
    """Prefix sums of squares: ps[i] = sum of samples[:i] squared."""
    ps = array.array("d", [0.0]) * (len(samples) + 1)
    s = 0.0
    for i, x in enumerate(samples):
        s += x * x
        ps[i + 1] = s
    return ps


def range_rms(ps, start, end):
    n = end - start
    if n <= 0:
        return 0.0
    return math.sqrt(max(ps[end] - ps[start], 0.0) / n)


def to_db(x, floor=-300.0):
    if x <= 0:
        return floor
    return max(20.0 * math.log10(x), floor)


def onset_envelope(samples, ps):
    """Half-wave rectified energy-flux envelope, one value per HOP."""
    n_frames = max(0, (len(samples) - WIN) // HOP + 1)
    env = array.array("f", bytes(4 * n_frames))
    prev = None
    for i in range(n_frames):
        start = i * HOP
        e = math.log1p(range_rms(ps, start, start + WIN) * 10.0)
        # Ignore the small frame-to-frame RMS ripple of sustained tones.
        env[i] = e - prev if prev is not None and e - prev > 0.02 * e else 0.0
        prev = e
    # light smoothing (3-frame moving average) to steady the flux
    out = array.array("f", bytes(4 * n_frames))
    for i in range(n_frames):
        lo = env[i - 1] if i > 0 else env[i]
        hi = env[i + 1] if i < n_frames - 1 else env[i]
        out[i] = (lo + env[i] + hi) / 3.0
    return out


def interp(env, pos):
    """Linear interpolation of the envelope at a fractional frame index."""
    if pos <= 0:
        return env[0]
    if pos >= len(env) - 1:
        return env[-1]
    i = int(pos)
    frac = pos - i
    return env[i] * (1.0 - frac) + env[i + 1] * frac


# --------------------------------------------------------------------------
# Tempo and beat grid
# --------------------------------------------------------------------------

def estimate_tempo(env, onsets=None):
    """Estimate a repeating pulse from normalized onset autocorrelation."""
    n = len(env)
    if onsets is None:
        onsets = count_onsets(env)
    if onsets < 3 or n < 3:
        return 0.0, 0.0, 0.0
    mean = sum(env) / n
    x = [v - mean for v in env]
    power = prefix_squares(x)
    min_lag = int(0.30 / DT)
    max_lag = min(math.ceil(1.20 / DT), n // 3)
    if max_lag < min_lag or power[-1] <= 0:
        return 0.0, 0.0, 0.0
    correlations = {}

    def corr(lag):
        if lag not in correlations:
            denom = math.sqrt(power[n - lag] * (power[n] - power[lag]))
            cross = sum(a * b for a, b in zip(x, x[lag:]))
            correlations[lag] = cross / denom if denom else 0.0
        return correlations[lag]

    def refine(lag):
        a, b, c = corr(lag - 1), corr(lag), corr(lag + 1)
        curvature = 2 * b - a - c
        shift = 0.5 * (c - a) / curvature if curvature > 0 else 0.0
        return lag + max(-0.5, min(shift, 0.5))

    peaks = [lag for lag in range(min_lag, max_lag + 1)
             if corr(lag) >= corr(lag - 1) and corr(lag) >= corr(lag + 1)]
    if not peaks:
        return 0.0, 0.0, 0.0
    strongest = max(corr(lag) for lag in peaks)
    if strongest <= 0:
        return 0.0, 0.0, 0.0
    # An unaccented click at 120 BPM also correlates at 60 BPM. Prefer the
    # earliest strong recurrence. Refine over several beats to avoid grid
    # drift from a 32 ms frame rounding error.
    best = next(lag for lag in peaks if corr(lag) >= 0.85 * strongest)
    if strongest < 0.2:
        # Sparse arrangements may emphasize only alternate beats. Require
        # both a real pulse at this lag and a strong recurrence at two beats.
        double = 2 * best
        if (strongest < 0.03 or double + 1 >= n // 2
                or max(corr(k) for k in range(double - 1, double + 2)) < 0.4):
            return 0.0, 0.0, 0.0
    lag_frames = refine(best)
    for multiple in (2, 4, 8, 16, 32):
        target = round(multiple * lag_frames)
        if target + 3 > n // 3:
            break
        long_lag = max(range(target - 2, target + 3), key=corr)
        if corr(long_lag) >= 0.7 * corr(best):
            lag_frames = refine(long_lag) / multiple
    period = lag_frames * DT
    return 60.0 / period, period, min(1.0, corr(best))


def beat_phase(env, period_s):
    """Phase (seconds into the track of the first beat) maximising the
    onset energy summed along the beat grid."""
    if not math.isfinite(period_s) or period_s <= 0 or not env:
        return 0.0
    period_frames = period_s / DT
    steps = max(4, int(round(period_frames)))
    best_phase, best_score = 0.0, -1.0
    n = len(env)
    for s in range(steps):
        phase = s * (period_frames / steps)
        total = 0.0
        pos = phase
        while pos < n - 1:
            total += interp(env, pos)
            pos += period_frames
        if total > best_score:
            best_score, best_phase = total, phase * DT
    # Each energy difference belongs to the overlap of two adjacent analysis
    # windows. Convert the envelope time back to the audio clock.
    return (best_phase + (WIN - HOP / 2) / SR) % period_s


def count_onsets(env):
    """Onset density: envelope peaks above an adaptive threshold."""
    n = len(env)
    if n < 3:
        return 0
    mean = sum(env) / n
    var = sum((v - mean) ** 2 for v in env) / n
    thr = mean + 0.5 * math.sqrt(var)
    count = 0
    last = -10 ** 9
    min_gap = math.ceil(0.15 / DT)
    for i in range(1, n - 1):
        if env[i] > thr and env[i] >= env[i - 1] and env[i] >= env[i + 1] \
                and i - last >= min_gap:
            count += 1
            last = i
    return count


# --------------------------------------------------------------------------
# Whole-track analysis
# --------------------------------------------------------------------------

# The keys are fields in the analysis JSON. Bounds are inclusive. Style rows
# specify their own numbers; named directions amend the default unless a style
# already sets the starting profile. Non-numeric requirements need an audition.
BPM = "bpm"
LEVEL = "loudest_minute_db"
ONSETS = "onset_density_per_s"
SPREAD = "dynamics_spread_db"
CREST = "crest_db"

DEFAULT_LIMITS = {
    BPM: (100, 160), LEVEL: (-21, None), ONSETS: (1.0, None),
    SPREAD: (1.5, None), CREST: (4, 20),
}
STYLE_LIMITS = {
    "dance": {BPM: (118, 150), LEVEL: (-18, None), ONSETS: (1.5, None)},
    "hip hop": {BPM: (80, 115), LEVEL: (-20, None), ONSETS: (1.0, None)},
    "electronic": {BPM: (110, 140), LEVEL: (-19, None), ONSETS: (1.2, None)},
    "electro": {BPM: (120, 140), LEVEL: (-18, None), ONSETS: (1.4, None)},
    "cinematic": {BPM: (85, 130), SPREAD: (3, None), CREST: (0, 24)},
    "rock": {BPM: (110, 160), LEVEL: (-17, None), ONSETS: (1.3, None)},
    "pop": {BPM: (100, 135), LEVEL: (-19, None), ONSETS: (1.1, None)},
    "country": {BPM: (90, 130), LEVEL: (-20, None), ONSETS: (1.0, None)},
    "funk": {BPM: (95, 125), LEVEL: (-20, None), ONSETS: (1.2, None)},
    "jazz": {BPM: (80, 140), LEVEL: (-22, None), ONSETS: (0.7, 1.3), SPREAD: (2, None)},
    "ambient": {BPM: (60, 100), LEVEL: (-26, -20), ONSETS: (0.2, 0.8)},
    "acoustic": {BPM: (85, 125), LEVEL: (-22, None), ONSETS: (0.7, 1.3)},
    "soul": {BPM: (85, 115), LEVEL: (-21, None), ONSETS: (0.9, None)},
    "classical": {BPM: (70, 140), SPREAD: (3, None)},
}
DIRECTION_LIMITS = {
    "more upbeat dance": STYLE_LIMITS["dance"],
    "more energy bigger": {BPM: (125, 160), LEVEL: (-16, None), SPREAD: (2.5, None)},
    "calmer lighter": {BPM: (85, 115), LEVEL: (-24, -18), ONSETS: (0.6, 1.2)},
    "more cinematic": {BPM: (90, 130), SPREAD: (3, None), CREST: (4, 24)},
    "funkier groovier": {BPM: (95, 125), ONSETS: (1.2, None)},
    "more modern electronic": {BPM: (110, 140), ONSETS: (1.2, None)},
    "more classic organic": {BPM: (85, 120)},
}
PROFILE_ALIASES = {
    "hiphop": "hip hop", "soul r&b": "soul", "r&b": "soul",
    "more upbeat": "more upbeat dance", "more upbeat dance style": "more upbeat dance",
    "more energy": "more energy bigger", "bigger": "more energy bigger",
    "calmer": "calmer lighter", "lighter": "calmer lighter",
    "funkier": "funkier groovier", "groovier": "funkier groovier",
    "more modern": "more modern electronic", "more classic": "more classic organic",
    "sizzle": "default",
}


def canonical_profile(name):
    """Return the canonical spelling used in the profile tables."""
    if not isinstance(name, str):
        return None
    key = " ".join(name.casefold().replace("-", " ").replace("/", " ").replace(",", " ").split())
    return PROFILE_ALIASES.get(key, key)


def finite_number(value):
    """JSON numbers only. bool is an int subclass and is not a measurement."""
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def within(value, limits):
    lo, hi = limits
    return finite_number(value) and (lo is None or lo <= value) and (hi is None or value <= hi)


def measure_technical(entry):
    """Technical evidence for a user-supplied file, independent of genre."""
    if not isinstance(entry, dict) or "error" in entry:
        return False, "audio could not be measured"
    if not finite_number(entry.get("duration_s")) or entry["duration_s"] <= 0:
        return False, "missing or invalid decoded duration"
    if not all(finite_number(entry.get(k)) for k in ("rms_db", "peak_db")):
        return False, "missing or invalid RMS/peak measurement"
    if entry.get("has_signal") is not True:
        return False, "decoded audio is silent or lacks signal evidence"
    return True, "decoded audio has a positive duration and a nonzero signal"


def moving_arc(entry):
    """A measurable change and an in-track peak are necessary for ambient."""
    arc, duration = entry.get("energy_arc"), entry.get("duration_s")
    peak = entry.get("peak_window_center_s")
    if not (isinstance(arc, list) and len(arc) >= 2 and finite_number(duration)
            and finite_number(peak) and 0 <= peak < duration):
        return False
    last_t = -1
    levels = []
    for point in arc:
        if not isinstance(point, dict):
            return False
        t, energy = point.get("t"), point.get("energy")
        if not (finite_number(t) and last_t < t < duration and t >= 0
                and within(energy, (0, 1))):
            return False
        last_t = t
        levels.append(energy)
    return min(levels) < max(levels)


def measure_selection(entry, profile=None):
    """Evaluate actual numbers for one profile or the intersection of several.

    A profile is a name, or {"name": ..., "swing_review"/"trap_review": ...}
    with the operator's listening observation for the reference's exceptions.
    A numeric pass leaves instrumentation, vocals, groove and placement to
    the operator and the edit. A stored sizzle verdict is never an input.
    """
    if not isinstance(entry, dict) or "error" in entry:
        return False, "audio could not be measured"
    items = profile if isinstance(profile, list) else [profile]
    if not items:
        return False, "an empty profile list has no selection criteria"
    profiles = []
    for item in items:
        options = item if isinstance(item, dict) else {}
        name = options.get("name") if isinstance(item, dict) else item
        if profile is None:
            name = "default"
        if not isinstance(name, str):
            return False, "profile must name a documented style or direction"
        name = canonical_profile(name)
        if name not in STYLE_LIMITS and name not in DIRECTION_LIMITS and name != "default":
            return False, "unknown music profile %r" % name
        note_key = {"jazz": "swing_review", "hip hop": "trap_review"}.get(name)
        allowed = {"name", note_key} if note_key else {"name"}
        if set(options) - allowed:
            return False, "unrecognized review field for %s" % name
        note = options.get(note_key)
        if note_key in options and not (isinstance(note, str) and note.strip()):
            return False, "%s requires a written listening observation" % note_key
        profiles.append((name, note))

    # A direction overrides only its named measures. When styles are present,
    # their explicit bounds and the directions' bounds must all be satisfied.
    named_style = any(name in STYLE_LIMITS for name, _ in profiles)
    directions = [DIRECTION_LIMITS[name] for name, _ in profiles if name in DIRECTION_LIMITS]
    checks = []
    if directions and not named_style:
        changed = {key for limits in directions for key in limits}
        checks.append(("default", {k: v for k, v in DEFAULT_LIMITS.items() if k not in changed}, None))
    for name, note in profiles:
        if name in STYLE_LIMITS:
            limits = STYLE_LIMITS[name]
        elif name in DIRECTION_LIMITS:
            limits = DIRECTION_LIMITS[name]
        else:
            limits = DEFAULT_LIMITS
        checks.append((name, limits, note))

    problems = []
    for name, limits, note in checks:
        for key, bounds in limits.items():
            value = entry.get(key)
            if within(value, bounds):
                continue
            if name == "hip hop" and key == BPM and (within(value, (65, 75)) or within(value, (130, 150))):
                if not note:
                    problems.append("hip hop alternate BPM requires a trap_review of the groove")
                continue
            if name == "jazz" and key == ONSETS and within(value, (0, 0.7)):
                if not note:
                    problems.append("jazz below 0.7 onsets/s needs swing_review before rejection or use")
                continue
            problems.append("%s %s=%r outside %s" % (name, key, value, bounds))
        if name == "ambient" and not moving_arc(entry):
            problems.append("ambient requires a moving measured energy arc and a peak within the track")
    if problems:
        return False, "; ".join(problems)
    names = ", ".join(name for name, _ in profiles)
    return True, "%s measurements pass; operator judges instrumentation, groove and edit fit" % names


def strongest_window(ps, seconds):
    """RMS and center time of the loudest contiguous fixed-length window."""
    total = len(ps) - 1
    width = min(total, round(seconds * SR))
    best_start = 0
    best_energy = ps[width]
    for start in range(1, total - width + 1):
        energy = ps[start + width] - ps[start]
        # Treat sub-nanodecibel roundoff as tied, choosing the earlier peak.
        if energy > best_energy * (1 + 1e-10):
            best_start, best_energy = start, energy
    return math.sqrt(best_energy / width), (best_start + width / 2) / SR


def analyze_track(path):
    path = os.fsdecode(path)
    result = {"file": path}
    try:
        result["sha256"] = sha256_of(path)
        samples = decode_pcm(path)
        if not samples:
            return dict(result, error="could not decode audio")
        if sha256_of(path) != result["sha256"]:
            return dict(result, error="file changed during analysis")
    except OSError as exc:
        return dict(result, error=str(exc))

    n = len(samples)
    duration = n / SR
    ps = prefix_squares(samples)
    if not math.isfinite(ps[-1]):
        return dict(result, error="decoded audio contains non-finite samples")
    overall_rms = range_rms(ps, 0, n)
    peak = max(max(samples), -min(samples))
    sec_rms = [range_rms(ps, i, min(i + SR, n)) for i in range(0, n, SR)]
    # Two-second RMS windows include the fractional tail, weighted by its
    # actual sample count in the loudness-spread statistic.
    windows = [(i, min(i + 2 * SR, n)) for i in range(0, n, 2 * SR)]
    rms2 = [range_rms(ps, lo, hi) for lo, hi in windows]
    loudest2 = max(rms2)
    arc = [{"t": lo // SR, "energy": round(v / loudest2, 4) if loudest2 else 0.0}
           for (lo, _), v in zip(windows, rms2)]
    db2 = [to_db(v) for v in rms2]
    mean = sum((hi - lo) * db for (lo, hi), db in zip(windows, db2)) / n
    spread = math.sqrt(sum((hi - lo) * (db - mean) ** 2
                           for (lo, hi), db in zip(windows, db2)) / n)

    minute_rms, _ = strongest_window(ps, 60)
    _, peak_t = strongest_window(ps, 10)
    env = onset_envelope(samples, ps)
    onsets = count_onsets(env)
    bpm, period, confidence = estimate_tempo(env, onsets)
    phase = beat_phase(env, period)
    first_strong = None
    if period > 0:
        loudest_second = max(sec_rms)
        t = phase
        while t < duration:
            if sec_rms[int(t)] >= 0.7 * loudest_second:
                first_strong = t
                break
            t += period

    result.update({
        "duration_s": duration, "has_signal": peak > 0.0 and overall_rms > 0.0,
        "bpm": bpm, "bpm_confidence": confidence,
        "beat_period_s": period, "beat_phase_s": phase,
        "rms_db": to_db(overall_rms), "loudest_minute_db": to_db(minute_rms),
        "peak_db": to_db(peak), "crest_db": to_db(peak / overall_rms) if overall_rms else 0.0,
        "dynamics_spread_db": spread, "onset_density_per_s": onsets / duration,
        "peak_window_center_s": peak_t, "first_strong_beat_s": first_strong,
        "energy_arc": arc,
    })
    sizzle = {
        "tempo_ok": within(result[BPM], DEFAULT_LIMITS[BPM]),
        "energy_ok": within(result[LEVEL], DEFAULT_LIMITS[LEVEL]),
        "onset_ok": within(result[ONSETS], DEFAULT_LIMITS[ONSETS]),
        "dynamics_ok": within(result[SPREAD], DEFAULT_LIMITS[SPREAD])
                       and within(result[CREST], DEFAULT_LIMITS[CREST]),
    }
    sizzle["pass"] = all(sizzle.values())
    result["sizzle"] = sizzle
    return result


def beat_times(analysis, start, end):
    """Beat times of a measurable track grid inside [start, end]."""
    period = analysis["beat_period_s"]
    phase = analysis["beat_phase_s"]
    if (not all(finite_number(v) for v in (start, end, period, phase))
            or period <= 0 or start > end):
        return []
    first = max(0, math.ceil((start - phase) / period))
    last = math.floor((end - phase) / period)
    return [phase + i * period for i in range(first, last + 1)]


# --------------------------------------------------------------------------
# Timing plan: fit the track to the edit
# --------------------------------------------------------------------------

# Small tolerance for binary arithmetic at touching time boundaries.
_TIME_EPS = 1e-9
_TRACK_FIELDS = ("duration_s", "bpm", "beat_period_s", "beat_phase_s",
                 "peak_window_center_s", "first_strong_beat_s")


def _number(value, label):
    if isinstance(value, bool) or not isinstance(value, (float, int)):
        raise ValueError("%s must be a finite number" % label)
    try:
        if math.isfinite(value):
            return value
    except OverflowError:
        pass
    raise ValueError("%s must be a finite number" % label)


def _manifest_seconds(value, label):
    # Older manifests can contain numeric strings.
    if isinstance(value, str):
        value = float(value)
    return _number(value, label)


def load_cuts(manifest_path, intro, outro):
    """Return cut times and clip segments on the finished reel timeline."""
    with open(manifest_path, encoding="utf-8") as f:
        manifest = json.load(f)
    clips = manifest.get("clips") if isinstance(manifest, dict) else None
    if not isinstance(clips, list) or not clips:
        raise ValueError("manifest must contain an ordered, nonempty clips list")
    segments = []
    cuts = {intro}
    for i, clip in enumerate(clips):
        if not isinstance(clip, dict):
            raise ValueError("manifest clip %d must be an object" % (i + 1))
        start = _manifest_seconds(clip.get("timeline_start"), "timeline_start")
        source_start = _manifest_seconds(clip.get("start"), "clip start")
        source_end = _manifest_seconds(clip.get("end"), "clip end")
        if start < 0 or source_start < 0 or source_end <= source_start:
            raise ValueError("manifest clip %d has an invalid time range" % (i + 1))
        left = intro + start
        right = _number(left + (source_end - source_start), "clip end on reel")
        if segments and (left < segments[-1][0] or right < segments[-1][1]):
            raise ValueError("manifest clips must occur in timeline order")
        role = "peak" if i == len(clips) - 1 else ("hook" if i == 0 else "middle")
        segments.append((left, right, role))
        cuts.update((left, right))
    return sorted(cuts), segments[-1][1] - intro, segments


def reel_template(segments, intro, outro, reel_dur):
    """Desired energy at each sampled second of the reel."""
    weights = {"hook": 0.95, "peak": 1.0, "middle": 0.75}
    tmpl = [0.75] * math.ceil(reel_dur)
    for second in range(min(math.ceil(intro), len(tmpl))):
        tmpl[second] = 0.85
    for start, end, role in segments:
        for second in range(math.ceil(start), min(math.ceil(end), len(tmpl))):
            tmpl[second] = max(tmpl[second], weights[role])
    for second in range(math.ceil(reel_dur - outro), len(tmpl)):
        tmpl[second] = max(tmpl[second], 0.9)
    return tmpl


def pearson(a, b):
    n = min(len(a), len(b))
    if n < 3:
        return 0.0
    ma = sum(a[:n]) / n
    mb = sum(b[:n]) / n
    num = sum((a[i] - ma) * (b[i] - mb) for i in range(n))
    da = math.sqrt(sum((v - ma) ** 2 for v in a[:n]))
    db = math.sqrt(sum((v - mb) ** 2 for v in b[:n]))
    return num / (da * db) if da and db else 0.0


def section_energy(analysis, offset, reel_dur):
    """Per-second energy with the same wrap as the mixer."""
    arc = {p["t"]: p["energy"] for p in analysis["energy_arc"]}
    dur = analysis["duration_s"]
    return [arc.get(int((offset + s) % dur) // 2 * 2, 0.0)
            for s in range(math.ceil(reel_dur))]


def cut_distances(analysis, offset, cuts, reel_dur):
    """Nearest audible grid beat to each cut, including across loop joins."""
    dur, period = analysis["duration_s"], analysis["beat_period_s"]
    phase = analysis["beat_phase_s"]
    last_beat = math.ceil((dur - phase) / period) - 1
    per_cut = []
    for cut in cuts:
        position = offset + cut
        loop = math.floor(position / dur)
        distances = []
        # The nearest beat can straddle the cut or the track's loop join.
        for cycle in range(max(0, loop - 1), loop + 2):
            first = cycle * dur + phase
            before = math.floor((position - first) / period)
            for index in (before, before + 1):
                index = max(0, min(index, last_beat))
                beat = first + index * period - offset
                if -_TIME_EPS <= beat < reel_dur:
                    distances.append(abs(cut - beat))
        if not distances:
            raise ValueError("this bed contains no measured beat")
        per_cut.append({"cut_s": cut, "nearest_beat_offset_s": round(min(distances), 3)})
    distances = [item["nearest_beat_offset_s"] for item in per_cut]
    return sum(distances) / len(distances), max(distances), per_cut


def _check_track_grid(analysis):
    duration = _number(analysis["duration_s"], "track duration")
    period = _number(analysis["beat_period_s"], "beat period")
    phase = _number(analysis["beat_phase_s"], "beat phase")
    bpm = _number(analysis["bpm"], "tempo")
    peak = _number(analysis["peak_window_center_s"], "measured track peak")
    if duration <= 0 or period <= 0 or bpm <= 0 or not 0 <= phase < min(period, duration):
        raise ValueError("the track has no measurable beat grid")
    if not 0 <= peak < duration:
        raise ValueError("the measured peak must be inside the track")
    first_strong = analysis["first_strong_beat_s"]
    if first_strong is not None and not 0 <= _number(first_strong, "first strong beat") <= duration:
        raise ValueError("first strong beat is outside the track")


def _check_constraints(forced, target, exclusions, duration, reel):
    if forced is not None and not 0 <= _number(forced, "forced music start") < duration:
        raise ValueError("forced music start must be inside the track")
    if target is not None and not 0 <= _number(target, "target peak") <= reel:
        raise ValueError("target peak must be on the reel timeline")
    if not isinstance(exclusions, (list, tuple)):
        raise ValueError("excluded sections must be a list of track time ranges")
    for pair in exclusions:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ValueError("each excluded section needs a start and an end")
        start = _number(pair[0], "excluded section start")
        end = _number(pair[1], "excluded section end")
        if not 0 <= start < end <= duration:
            raise ValueError("excluded section must satisfy 0 <= start < end <= track duration")


def _excluded_hit(offset, reel, duration, exclusions):
    if reel >= duration:
        return bool(exclusions)
    for start, end in exclusions:
        # If the exclusion already ended, its next appearance is after the join.
        next_start = start if offset < end - _TIME_EPS else start + duration
        if next_start < offset + reel - _TIME_EPS:
            return True
    return False


def _peak_bounds(segment, target, reel):
    if target is None:
        return segment[0], segment[1], (segment[0] + segment[1]) / 2
    return max(0.0, target - 1.5), min(reel, target + 1.5), target


def _placed_peak(offset, track_peak, duration, reel, bounds):
    """Pick the audible occurrence nearest the target or final clip centre."""
    lower, upper, preferred = bounds
    first = track_peak - offset
    nearest_cycle = math.floor((preferred - first) / duration)
    options = []
    for cycle in range(max(0, nearest_cycle - 1), nearest_cycle + 2):
        t = first + cycle * duration
        if -_TIME_EPS <= t < reel and lower - _TIME_EPS <= t <= upper + _TIME_EPS:
            options.append(max(0.0, t))
    return min(options, key=lambda t: (abs(t - preferred), t)) if options else None


def _offsets(duration, reel, period, peak, bounds, forced, exclusions):
    if forced is not None:
        return [forced]
    # Feasibility changes only when a peak or an exclusion meets a boundary.
    # Test those exact contacts as well as one point inside every interval.
    edges = {0.0, duration, (-reel) % duration}
    edges.update((peak - t) % duration for t in bounds)
    for start, end in exclusions:
        edges.update((end % duration, (start - reel) % duration))
    ordered = sorted(edges)
    offsets = {value for value in ordered if value < duration}
    offsets.update((a + b) / 2 for a, b in zip(ordered, ordered[1:]))
    # Within feasible intervals, sample the beat phase to fit the cuts.
    step = period / 8
    offsets.update(i * step for i in range(math.ceil(duration / step)))
    return sorted(o for o in offsets if 0 <= o < duration)


def _check_plan_fields(plan, measured):
    version = plan.get("timing_version", 1)
    if type(version) is not int or version not in (1, 2):
        raise ValueError("unknown timing plan version")
    legacy = version == 1

    def recorded(value, actual, label, legacy_places=None):
        number = _number(value, label)
        tolerance = _TIME_EPS
        if legacy and legacy_places is not None:
            # Older plans rounded the offset, reel and presentation fields.
            tolerance = 0.5 * 10 ** -legacy_places + 0.00051
        if abs(number - actual) > tolerance:
            raise ValueError("%s disagrees with the timing plan" % label)

    if not isinstance(plan["track"], str) or not plan["track"].strip():
        raise ValueError("plan must name the track")
    digest = plan["track_sha256"]
    if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        raise ValueError("plan must contain the track's SHA-256")
    analysis = plan["track_analysis"]
    _check_track_grid(analysis)
    if measured is not None:
        _check_track_grid(measured)
        for key in _TRACK_FIELDS:
            a, b = analysis[key], measured[key]
            if a is None or b is None:
                if a is not b:
                    raise ValueError("recorded %s differs from track measurement" % key)
            else:
                recorded(a, b, "measured " + key, 2 if key == "duration_s" else None)

    duration = analysis["duration_s"]
    reel = _number(plan["reel_duration_s"], "reel duration")
    intro = _number(plan["intro_s"], "intro duration")
    outro = _number(plan["outro_s"], "outro duration")
    if reel <= 0 or intro < 0 or outro < 0 or intro + outro >= reel:
        raise ValueError("the reel must contain an edit between its cards")
    offset = _number(plan["music_start_s"], "music start")
    if not 0 <= offset < duration:
        raise ValueError("music start must be inside the track")

    cuts = plan["cuts_s"]
    if not isinstance(cuts, list) or not cuts:
        raise ValueError("the plan needs ordered cut points")
    for cut in cuts:
        _number(cut, "cut time")
    if any(a >= b for a, b in zip(cuts, cuts[1:])):
        raise ValueError("cut points must be strictly increasing")
    recorded(cuts[0], intro, "first cut", 3)
    if cuts[-1] > reel - outro + (0.00551 if legacy else _TIME_EPS):
        raise ValueError("a cut falls outside the edited portion of the reel")

    segment = plan["reel_peak_segment_s"]
    if not isinstance(segment, list) or len(segment) != 2:
        raise ValueError("final clip bounds must be a pair")
    left, right = (_number(t, "final clip boundary") for t in segment)
    if left >= right:
        raise ValueError("the final clip must have positive duration")
    # Resolve old one-decimal display values against the recorded edit cuts.
    left_cut = min(cuts, key=lambda c: abs(c - left))
    recorded(left, left_cut, "final clip start", 1)
    recorded(right, cuts[-1], "final clip end", 1)
    if left_cut >= cuts[-1]:
        raise ValueError("the final clip must span two cut points")

    constraints = plan["constraints"]
    forced, target = constraints["music_start_forced"], constraints["target_peak_s"]
    exclusions = constraints["excluded_sections"]
    _check_constraints(forced, target, exclusions, duration, reel)
    if forced is not None:
        recorded(offset, forced, "forced music start", 3)
    if _excluded_hit(offset, reel, duration, exclusions):
        raise ValueError("the played bed intersects an excluded section")
    bounds = _peak_bounds((left_cut, cuts[-1]), target, reel)
    peak = _placed_peak(offset, analysis["peak_window_center_s"], duration, reel, bounds)
    if peak is None or plan["peak_ok"] is not True:
        raise ValueError("the measured peak misses the required reel position")
    recorded(plan["track_peak_at_reel_s"], peak, "peak on reel", 1)

    section = plan["section"]
    recorded(section["track_start_s"], offset, "section start", 2)
    recorded(section["track_end_s"], offset + reel, "section end", 2)
    if section["loops"] is not (offset + reel > duration + _TIME_EPS):
        raise ValueError("the loop flag disagrees with the section boundaries")
    if abs(_number(plan["arc_correlation"], "arc correlation")) > 1 + _TIME_EPS:
        raise ValueError("arc correlation must be between -1 and 1")

    baseline, planned = plan["baseline_cold_start"], plan["planned"]
    recorded(baseline["music_start_s"], 0, "baseline start")
    for summary, start in ((baseline, 0.0), (planned, offset)):
        mean, largest, rows = cut_distances(analysis, start, cuts, reel)
        recorded(summary["mean_cut_to_beat_s"], round(mean, 3), "mean beat distance", 3)
        recorded(summary["max_cut_to_beat_s"], round(largest, 3), "maximum beat distance", 3)
        if summary is planned:
            data = summary["per_cut"]
            if not isinstance(data, list) or len(data) != len(cuts):
                raise ValueError("the plan needs one beat measurement per cut")
            for item, expected in zip(data, rows):
                recorded(item["cut_s"], expected["cut_s"], "per-cut time", 2)
                recorded(item["nearest_beat_offset_s"], expected["nearest_beat_offset_s"],
                         "per-cut beat distance", 3)


def validate_timing_plan(plan, measured_analysis=None):
    """Raise ValueError for a malformed or infeasible plan, or stale measurements."""
    if not isinstance(plan, dict):
        raise ValueError("timing plan must be an object")
    try:
        _check_plan_fields(plan, measured_analysis)
    except (KeyError, TypeError, IndexError, ArithmeticError) as exc:
        raise ValueError("invalid timing plan field: %s" % exc) from exc


def make_plan(track, manifest, intro, outro, reel_dur=None,
              music_start=None, target_peak=None, exclude_sections=None):
    if _number(intro, "intro duration") < 0 or _number(outro, "outro duration") < 0:
        raise ValueError("card durations must be nonnegative")
    cuts, assembled, segments = load_cuts(manifest, intro, outro)
    if reel_dur is None:
        reel_dur = intro + assembled + outro
    _number(reel_dur, "reel duration")
    if reel_dur < cuts[-1] + outro - _TIME_EPS:
        raise ValueError("the reel duration cannot contain the edit and both cards")
    analysis = analyze_track(track)
    if "error" in analysis:
        raise ValueError(analysis["error"])
    _check_track_grid(analysis)
    dur, period = analysis["duration_s"], analysis["beat_period_s"]
    peak = analysis["peak_window_center_s"]
    peak_seg = list(segments[-1][:2])
    exclusions = [] if exclude_sections is None else exclude_sections
    _check_constraints(music_start, target_peak, exclusions, dur, reel_dur)
    if exclusions and reel_dur >= dur:
        raise ValueError("a full track loop plays every excluded section")
    bounds = _peak_bounds(peak_seg, target_peak, reel_dur)
    tmpl = reel_template(segments, intro, outro, reel_dur)
    best = None
    for offset in _offsets(dur, reel_dur, period, peak, bounds, music_start, exclusions):
        if _excluded_hit(offset, reel_dur, dur, exclusions):
            continue
        peak_reel = _placed_peak(offset, peak, dur, reel_dur, bounds)
        if peak_reel is None:
            continue
        try:
            mean, largest, rows = cut_distances(analysis, offset, cuts, reel_dur)
        except ValueError:
            continue
        corr = pearson(section_energy(analysis, offset, reel_dur), tmpl)
        align = max(0.0, 1.0 - mean / (period / 2.0))
        score = 0.6 * align + 0.4 * (corr + 1.0) / 2.0
        if best is None or score > best[0]:
            best = (score, offset, peak_reel, mean, largest, rows, corr)
    if best is None:
        raise ValueError("no start offset satisfies the required peak, beat grid and excluded sections")
    _, offset, peak_reel, mean, largest, rows, corr = best
    mean0, max0, _ = cut_distances(analysis, 0.0, cuts, reel_dur)
    plan = {
        "timing_version": 2,
        "track": os.fspath(track),
        "track_sha256": sha256_of(track),
        "track_analysis": {k: analysis[k] for k in _TRACK_FIELDS},
        "reel_duration_s": reel_dur,
        "intro_s": intro,
        "outro_s": outro,
        "cuts_s": cuts,
        "music_start_s": offset,
        "section": {"track_start_s": offset, "track_end_s": offset + reel_dur,
                    "loops": offset + reel_dur > dur + _TIME_EPS},
        "arc_correlation": round(corr, 3),
        "track_peak_at_reel_s": peak_reel,
        "reel_peak_segment_s": peak_seg,
        "peak_ok": True,
        "constraints": {"music_start_forced": music_start, "target_peak_s": target_peak,
                        "excluded_sections": [list(x) for x in exclusions]},
        "baseline_cold_start": {"music_start_s": 0.0, "mean_cut_to_beat_s": round(mean0, 3),
                                "max_cut_to_beat_s": round(max0, 3)},
        "planned": {"mean_cut_to_beat_s": round(mean, 3), "max_cut_to_beat_s": round(largest, 3),
                    "per_cut": rows},
    }
    validate_timing_plan(plan, analysis)
    return plan


# --------------------------------------------------------------------------
# Verify: measure the finished mix against the plan
# --------------------------------------------------------------------------

# Decode the program audio explicitly. The first audio stream is the stream
# mapped by the mixer and by the standard platform exporter.
MATCH_RATE = 16000
MAX_TIMING_ERROR = 0.10


def waveform(path, *, start=None, duration=None, channels=1):
    import numpy as np
    import tempfile
    base = ["ffmpeg", "-nostdin", "-v", "error", "-xerror"]
    output = ["-vn", "-ac", str(channels), "-ar", str(MATCH_RATE), "-f", "f32le", "-"]
    if start is None:
        result = subprocess.run(base + ["-i", str(path), "-map", "0:a:0"] + output, capture_output=True)
    else:
        # Reopening a compressed container on every loop can replay codec
        # padding. Use the same decoded 48 kHz sample clock as mix_audio.
        with tempfile.TemporaryDirectory(prefix="sizlecut-reference-") as tmp:
            pcm = os.path.join(tmp, "track.f32le")
            decode = subprocess.run(base + ["-i", str(path), "-map", "0:a:0", "-af", "aresample=48000",
                                            "-ac", "2", "-ar", "48000", "-f", "f32le", pcm], capture_output=True)
            if decode.returncode or not os.path.getsize(pcm):
                raise ValueError(f"cannot decode selected track {path}")
            first = round(start * 48000) % (os.path.getsize(pcm) // 8)
            count = round(duration * 48000)
            result = subprocess.run(base + ["-stream_loop", "-1", "-f", "f32le", "-ar", "48000",
                                            "-ac", "2", "-i", pcm, "-af",
                                            f"atrim=start_sample={first}:end_sample={first+count},asetpts=N/SR/TB"]
                                    + output, capture_output=True)
    if result.returncode or not result.stdout:
        raise ValueError(f"cannot decode audio in {path}: {result.stderr.decode(errors='replace')[-300:]}")
    samples = np.frombuffer(result.stdout, dtype="<f4")
    if not np.isfinite(samples).all():
        raise ValueError(f"nonfinite audio samples in {path}")
    return samples if channels == 1 else samples.reshape(-1, channels)


def match_window(signal, reference, start, end, radius=0.35):
    """Normalized waveform correlation at sample resolution, including lag sign.

    Positive lag means the mix plays later than the reference. Center and
    normalize each possible reference slice so gain changes do not set timing.
    """
    import numpy as np
    lo, hi = round(start * MATCH_RATE), round(end * MATCH_RATE)
    if hi - lo < 0.12 * MATCH_RATE or lo < 0 or hi > min(len(signal), len(reference)):
        raise ValueError("measurement window outside decoded audio or too short")
    a = signal[lo:hi].astype(np.float64)
    a -= a.mean()
    n = len(a)
    margin = round(MATCH_RATE * radius)
    first, last = max(0, lo - margin), min(len(reference), hi + margin)
    b = reference[first:last].astype(np.float64)
    fft_n = 1 << (len(b) + n - 2).bit_length()
    dot = np.fft.irfft(np.fft.rfft(b, fft_n) * np.fft.rfft(a[::-1], fft_n), fft_n)[n-1:len(b)]
    sums = np.r_[0.0, b.cumsum()]
    squares = np.r_[0.0, (b*b).cumsum()]
    energy = np.maximum(0.0, squares[n:] - squares[:-n] - (sums[n:] - sums[:-n])**2 / n)
    a_energy = np.sum(a*a)
    scores = dot / np.sqrt(np.maximum(energy * a_energy, 1e-22))
    # An exact repetition has several indistinguishable maxima. Prefer the
    # closest lag only when its score is numerically tied with the maximum.
    candidates = np.flatnonzero(scores >= scores.max() - 1e-5)
    best = candidates[np.argmin(np.abs(first + candidates - lo))]
    return {
        "start_s": round(start, 5), "end_s": round(end, 5),
        "lag_s": round((lo - first - int(best)) / MATCH_RATE, 6),
        "correlation": round(float(scores[best]), 5),
        "matched_rms_db": round(to_db(max(0.0, float(dot[best])) /
                                      math.sqrt(max(float(energy[best]) * n, 1e-22))), 2),
    }


def measure_cards(samples, reference, plan, tolerance=MAX_TIMING_ERROR):
    if not 0 < tolerance <= MAX_TIMING_ERROR:
        raise ValueError(f"timing tolerance must be greater than zero and at most {MAX_TIMING_ERROR} s")
    reel, intro, outro = (plan[k] for k in ("reel_duration_s", "intro_s", "outro_s"))
    if abs(len(samples)/MATCH_RATE - reel) > 0.15:
        raise ValueError("program audio duration differs from the planned reel")
    if min(intro, outro) < 0.25:
        raise ValueError("both branded cards need at least 0.25 s of measurable audio")
    spans = {"intro": (intro*0.12, intro*0.88),
             "outro": (reel-outro+outro*0.09, reel-outro+outro*0.78)}
    measurements = {}
    for name, (lo, hi) in spans.items():
        m = match_window(samples, reference, lo, hi)
        m["pass"] = m["correlation"] >= 0.55 and m["matched_rms_db"] >= -62 and abs(m["lag_s"]) <= tolerance
        measurements[name] = m
    return {"pass": all(m["pass"] for m in measurements.values()),
            "tolerance_s": tolerance, "measurements": measurements,
            "measured_phase_error_s": max(abs(m["lag_s"]) for m in measurements.values())}


def verify_alignment(export, plan, track, tolerance=MAX_TIMING_ERROR):
    try:
        analysis = analyze_track(track)
        validate_timing_plan(plan, analysis)
        if plan["track_sha256"] != sha256_of(track):
            raise ValueError("plan track hash differs from selected file")
        samples = waveform(export)
        reference = waveform(track, start=plan["music_start_s"], duration=plan["reel_duration_s"])
        result = measure_cards(samples, reference, plan, tolerance)
        master_hash = sha256_of(export)
        result.update({
            "track_sha256": plan["track_sha256"], "master_sha256": master_hash,
            "export_sha256": master_hash, "music_start_s": plan["music_start_s"],
            "mean_cut_to_beat_before_s": plan["baseline_cold_start"]["mean_cut_to_beat_s"],
            "mean_cut_to_beat_after_s": plan["planned"]["mean_cut_to_beat_s"],
            "max_cut_to_beat_after_s": plan["planned"]["max_cut_to_beat_s"],
            "per_cut": plan["planned"]["per_cut"],
            "track_peak_at_reel_s": plan["track_peak_at_reel_s"],
            "reel_peak_segment_s": plan["reel_peak_segment_s"],
            "export": str(export), "track": str(track),
        })
        if not result["pass"]:
            result["detail"] = "both card windows must identify the track at the planned time"
        return result
    except (OSError, ValueError, TypeError, KeyError, IndexError) as exc:
        return {"pass": False, "detail": str(exc)}


def write_record(path, data):
    import tempfile
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=os.path.dirname(os.path.abspath(path)),
                                     delete=False) as out:
        name = out.name
        try:
            json.dump(data, out, indent=2, allow_nan=False)
            out.write("\n")
            out.flush()
            os.fsync(out.fileno())
        except BaseException:
            os.unlink(name)
            raise
    try:
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="Sizlecut music analysis, "
                                             "timing plans and verification")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_an = sub.add_parser("analyze", help="measure one or more tracks")
    p_an.add_argument("tracks", nargs="+")
    p_an.add_argument("--json", default=None, help="write results JSON here")

    p_pl = sub.add_parser("plan", help="choose the music start offset")
    p_pl.add_argument("--track", required=True)
    p_pl.add_argument("--manifest", required=True)
    p_pl.add_argument("--intro", type=float, default=2.5)
    p_pl.add_argument("--outro", type=float, default=3.5)
    p_pl.add_argument("--reel-duration", type=float, default=None)
    p_pl.add_argument("--music-start", type=float, default=None,
                      help="force this start offset (owner-directed)")
    p_pl.add_argument("--target-peak", type=float, default=None,
                      help="require the track peak within 1.5s of this "
                           "reel time (owner-directed)")
    p_pl.add_argument("--exclude-section", action="append", default=[],
                      metavar="START:END",
                      help="keep this track section out of the bed "
                           "(repeatable)")
    p_pl.add_argument("--out", default=None)

    p_vf = sub.add_parser("verify", help="measure a finished mix")
    p_vf.add_argument("--export", required=True)
    p_vf.add_argument("--plan", required=True)
    p_vf.add_argument("--track", required=True)
    p_vf.add_argument("--out", default=None)
    p_vf.add_argument("--tolerance", type=float, default=0.10)

    args = ap.parse_args()

    if args.cmd == "analyze":
        results = [analyze_track(t) for t in args.tracks]
        for r in results:
            if "error" in r:
                print("ERROR %s — %s" % (r["file"], r["error"]))
                continue
            sz = r["sizzle"]
            print("%s\n  %ss | %.1f BPM (conf %.2f) | RMS %s dB | crest %s dB"
                  " | onsets %s/s | dynamics %s dB | peak at %ss"
                  "\n  sizzle: %s (tempo %s, energy %s, onsets %s, "
                  "dynamics %s)"
                  % (r["file"], r["duration_s"], r["bpm"],
                     r["bpm_confidence"], r["rms_db"], r["crest_db"],
                     r["onset_density_per_s"], r["dynamics_spread_db"],
                     r["peak_window_center_s"],
                     "PASS" if sz["pass"] else "FAIL",
                     sz["tempo_ok"], sz["energy_ok"], sz["onset_ok"],
                     sz["dynamics_ok"]))
        if args.json:
            write_record(args.json, results)
        return 0 if all("error" not in r for r in results) else 1

    if args.cmd == "plan":
        exclude = []
        for spec in args.exclude_section:
            try:
                a, b = spec.split(":")
                exclude.append((float(a), float(b)))
            except ValueError:
                print("ERROR bad --exclude-section %r (want START:END)"
                      % spec)
                return 2
        try:
            plan = make_plan(args.track, args.manifest, args.intro,
                             args.outro, args.reel_duration,
                             music_start=args.music_start,
                             target_peak=args.target_peak,
                             exclude_sections=exclude)
        except ValueError as e:
            print("ERROR %s" % e)
            return 1
        print("Track: %s (%.1f BPM, peak at %ss)"
              % (plan["track"], plan["track_analysis"]["bpm"],
                 plan["track_analysis"]["peak_window_center_s"]))
        print("Start the music at %ss into the track (section %s–%ss%s)"
              % (plan["music_start_s"], plan["section"]["track_start_s"],
                 plan["section"]["track_end_s"],
                 ", loops" if plan["section"]["loops"] else ""))
        print("Beat-to-cut distance: cold start mean %ss -> planned mean "
              "%ss (max %ss)"
              % (plan["baseline_cold_start"]["mean_cut_to_beat_s"],
                 plan["planned"]["mean_cut_to_beat_s"],
                 plan["planned"]["max_cut_to_beat_s"]))
        print("Track peak lands at %ss in the reel; reel peak segment is "
              "%s; peak on segment: %s; energy-arc correlation %.3f"
              % (plan["track_peak_at_reel_s"], plan["reel_peak_segment_s"],
                 plan["peak_ok"], plan["arc_correlation"]))
        if args.out:
            write_record(args.out, plan)
        return 0

    if args.cmd == "verify":
        try:
            with open(args.plan, "rb") as f:
                plan_bytes = f.read()
            track_digest = sha256_of(args.track)
            master_digest = sha256_of(args.export)
            result = verify_alignment(args.export, json.loads(plan_bytes), args.track, args.tolerance)
            result["plan_sha256"] = hashlib.sha256(plan_bytes).hexdigest()
            if (sha256_of(args.plan) != result["plan_sha256"] or
                    sha256_of(args.track) != track_digest or sha256_of(args.export) != master_digest):
                raise ValueError("input changed during alignment measurement")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            result = {"pass": False, "detail": str(exc)}
        print("Alignment: %s — phase error %s (tolerance %ss)"
              % ("PASS" if result["pass"] else "FAIL",
                 result.get("measured_phase_error_s", "n/a"),
                 result.get("tolerance_s", args.tolerance)))
        if "detail" in result:
            print("  %s" % result["detail"])
        if args.out:
            write_record(args.out, result)
        return 0 if result["pass"] else 1

    return 2


if __name__ == "__main__":
    sys.exit(main())
