#!/usr/bin/env python3
"""Build an SRT caption file from a Whisper transcript.json.

Usage: python scripts/make_captions.py <transcript.json> [--output captions.srt]
       python scripts/make_captions.py --manifest edit_manifest.json [options]

Reads the transcript.json produced by transcribe.py (Whisper format: segments
with word-level timestamps) and writes readable captions: at most ~84
characters per cue (two lines of ~42), at most ~4.5 seconds per cue, split on
word boundaries. For a reel assembled from several episodes, first build a
reel transcript in the same JSON format with each chosen segment's start/end
shifted to its position on the reel timeline, then run this on that file.

For review, pass --reference-srt with the SRT the owner saw and --output
with a new filename. Targets in --overrides refer to that delivered generation.
Subsequent rounds use their own most recently delivered SRT. A reference with
no explicit density/limits keeps its cue boundaries. Density presets are
sparse (126 chars / 6.5 s), standard (84 / 4.5), and dense (56 / 3.0).
--max-chars and --max-dur override the preset.

Overrides JSON:
  {"replace": {"old phrase": "new phrase"},
   "match": [{"match": "words the owner saw", "start": 12.3, "text": "Exact!"},
             {"start": 22.5, "text": ""}],
   "cues": {"3": "Exact wording for the third cue", "5": ""}}
A phrase rule rewrites literal text. A matcher identifies one reviewed cue by
its displayed words, nearest start within 0.75 seconds, or both. A numbered
cue wins over a matcher. Empty whole-cue text deletes that cue. Exact cue
edits keep the reviewed time range. With no reference the existing numbering
and overrides apply to the freshly generated cues.
"""

import argparse
from collections import defaultdict
from difflib import SequenceMatcher
import json
import math
import os
import re

MAX_CHARS = 84
MAX_DUR = 4.5
MIN_DUR = 0.8

DENSITY_PRESETS = {
    "sparse": {"max_chars": 126, "max_dur": 6.5},
    "standard": {"max_chars": MAX_CHARS, "max_dur": MAX_DUR},
    "dense": {"max_chars": 56, "max_dur": 3.0},
}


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


def group_words(words, max_chars, max_dur, stop_at=math.inf):
    """Pack one contiguous speech passage, using its word timestamps."""
    cues = []
    tokens = []
    for word in words:
        token = word.get("word", "").strip()
        if not token:
            continue
        if tokens and (len(" ".join([*tokens, token])) > max_chars
                       or word["end"] - start > max_dur):
            display_end = max(end, start + 0.001, min(start + MIN_DUR, word["start"]))
            cues.append((start, display_end, wrap(" ".join(tokens))))
            tokens = []
        if not tokens:
            start = word["start"]
        tokens.append(token)
        end = word["end"]
    if tokens:
        display_end = max(end, start + 0.001, min(start + MIN_DUR, stop_at))
        cues.append((start, display_end, wrap(" ".join(tokens))))
    return cues


def build_cues(result, max_chars=MAX_CHARS, max_dur=MAX_DUR):
    cues = []
    segments = result.get("segments", [])
    for i, seg in enumerate(segments):
        next_start = segments[i + 1].get("start", math.inf) if i + 1 < len(segments) else math.inf
        stop_at = min(seg.get("end", math.inf), next_start)
        if seg.get("words"):
            cues.extend(group_words(seg["words"], max_chars, max_dur, stop_at))
        else:
            text = seg.get("text", "").strip()
            if text:
                cues.append((seg["start"], max(seg["end"], seg["start"] + 0.001), wrap(text)))
    return cues


def load_overrides(path):
    """Load wording overrides. Returns (cue_map, replace_map, matchers).

    Shapes:
      {"cues": {"3": "new text"}, "replace": {"old": "new"}}
      {"match": [{"match": "words the cue contains", "text": "new text"},
                 {"start": 12.3, "text": "new text"}]}
    A flat object also works: digit keys are per-cue replacements, any
    other key is a substring replacement.

    In a post-delivery round use --reference-srt so these selectors apply
    to exactly the captions the reviewer saw.
    """
    with open(path, encoding="utf-8-sig") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError("overrides must be a JSON object")
    cue_map = {int(key): value for key, value in (data.get("cues") or {}).items()}
    replace_map = dict(data.get("replace") or {})
    matchers = data.get("match") or []
    for key, value in data.items():
        if key in ("cues", "replace", "match"):
            continue
        if key.isdigit():
            cue_map[int(key)] = value
        else:
            replace_map[key] = value
    if any(key < 1 for key in cue_map):
        raise ValueError("cue numbers must be positive integers")
    if any(not isinstance(value, str) for value in [*cue_map.values(), *replace_map.values()]):
        raise ValueError("wording overrides must contain strings")
    if "" in replace_map:
        raise ValueError("a phrase to replace cannot be empty")
    for entry in matchers:
        if (not isinstance(entry, dict) or not isinstance(entry.get("text"), str)
                or not isinstance(entry.get("match", ""), str)
                or not (entry.get("match", "").strip() or entry.get("start") is not None)):
            raise ValueError("each match needs a phrase or start time and a text string")
    return cue_map, replace_map, matchers


def apply_overrides(cues, cue_map, replace_map, matchers=None):
    """Apply substring replacements, then matchers, then per-cue
    replacements (later stages win).

    A replacement of "" deletes the cue. Returns (cues, stats).
    Cue numbers always refer to the cue list as built, before deletions.
    """
    texts, phrase_count = replace_reviewed_phrases(cues, replace_map)
    matched = 0
    for entry in matchers or []:
        phrase = " ".join(entry.get("match", "").split())
        indices = [i for i, text in enumerate(texts) if phrase in " ".join(text.split())]
        if entry.get("start") is not None:
            # Backward-compatible cue numbering, but one time edit belongs to
            # only one cue even when neighboring starts are closer than 0.75 s.
            indices = nearest_starts(cues, indices, float(entry["start"]))
            if len(indices) > 1:
                raise ValueError(f"ambiguous cue start {entry['start']!r}; give a cue number")
        for i in indices:
            texts[i] = entry["text"]
            matched += 1
    out = []
    numbered = 0
    for i, (start, end, _) in enumerate(cues, 1):
        if i in cue_map:
            numbered += 1
        text = cue_map.get(i, texts[i - 1])
        if text.strip():
            out.append((start, end, wrap(text)))
    return out, {"matched_cues": matched, "replaced_cues": numbered,
                 "replaced_phrases": phrase_count, "deleted_cues": len(cues) - len(out)}


_STAMP = r"(\d{2,}):([0-5]\d):([0-5]\d)[,.](\d{3})"
_TIMING = re.compile(_STAMP + r"\s*-->\s*" + _STAMP)


def read_reviewed_srt(path):
    """Read the numbered cues, times and actual wording of a delivered SRT."""
    with open(path, encoding="utf-8-sig") as f:
        content = f.read().strip()
    cues = []
    for number, block in enumerate(re.split(r"\n[ \t]*\n+", content) if content else [], 1):
        lines = block.splitlines()
        if len(lines) < 3 or lines[0].strip() != str(number):
            raise ValueError(f"invalid reviewed SRT cue {number} (expected its 1-based number)")
        timing = _TIMING.fullmatch(lines[1].strip())
        if not timing:
            raise ValueError(f"invalid reviewed time range on cue {number}")
        values = list(map(int, timing.groups()))
        times = [h*3600 + m*60 + s + ms/1000 for h, m, s, ms in (values[:4], values[4:])]
        if times[1] <= times[0]:
            raise ValueError(f"reviewed cue {number} must have a positive duration")
        cues.append((*times, "\n".join(lines[2:])))
    return cues


def nearest_starts(cues, indices, start):
    distances = [(abs(cues[i][0] - start), i) for i in indices]
    nearest = min((d for d, _ in distances), default=math.inf)
    return [i for d, i in distances
            if d <= 0.750000001 and math.isclose(d, nearest, abs_tol=1e-9)]


def one_reviewed_match(cues, entry):
    phrase = " ".join(entry.get("match", "").split())
    candidates = [i for i, (_, _, text) in enumerate(cues)
                  if not phrase or phrase in " ".join(text.split())]
    if entry.get("start") is not None:
        candidates = nearest_starts(cues, candidates, float(entry["start"]))
    if len(candidates) != 1:
        reason = "ambiguous" if candidates else "unmatched"
        raise ValueError(f"{reason} reviewed cue for match={phrase!r}, start={entry.get('start')!r}; "
                         "use its delivered cue number or a more specific phrase/time")
    return candidates[0]


def replace_reviewed_phrases(cues, rules):
    """Apply literal rules to the displayed wording, including across line/cue breaks."""
    texts = [" ".join(text.split()) for _, _, text in cues]
    total = 0
    for key, value in rules.items():
        # Track which cue supplied each character. A rule can span an SRT
        # boundary or replace just part of a word on either side of it.
        pieces, owners = [], []
        for i, text in enumerate(texts):
            if text:
                piece = (" " if pieces else "") + text
                pieces.append(piece)
                owners.extend([i] * len(piece))
        joined = "".join(pieces)
        old = re.sub(r"\s+", " ", key)
        new = re.sub(r"\s+", " ", value)
        hits = list(re.finditer(re.escape(old), joined))
        if not hits:
            continue
        total += len(hits)
        pieces, dest = [], []
        pos = 0
        for hit in hits:
            pieces.extend((joined[pos:hit.start()], new))
            dest.extend(owners[pos:hit.start()])
            dest.extend([owners[hit.start()]] * len(new))
            pos = hit.end()
        pieces.append(joined[pos:])
        dest.extend(owners[pos:])
        slots = [[] for _ in texts]
        for token in re.finditer(r"\S+", "".join(pieces)):
            slots[dest[token.start()]].append(token.group())
        texts = [" ".join(slot) for slot in slots]
    return texts, total


def index_source_words(result):
    segments, starts = [], defaultdict(list)
    for seg in result.get("segments", []):
        words = seg.get("words") or [{"word": seg.get("text", ""),
                                      "start": seg["start"], "end": seg["end"]}]
        words = [w for w in words if w.get("word", "").strip()]
        for i, word in enumerate(words):
            starts[round(word["start"] * 1000)].append((len(segments), i))
        segments.append(words)
    return segments, starts


def source_span(cue, segments, starts):
    """Only reflow source words if their delivered text AND time range agree."""
    start, end, text = cue
    if text != wrap(text):
        return None  # The reviewed caption contains a deliberate line or space edit.
    target = " ".join(text.split())
    for seg, first in starts.get(round(start * 1000), []):
        words = segments[seg]
        spoken = []
        for last in range(first, len(words)):
            word = words[last]
            spoken.extend(word["word"].split())
            phrase = " ".join(spoken)
            if not target.startswith(phrase):
                break
            if phrase == target:
                # Old generations may have extended short cues to the minimum
                # display duration. Never include the next word just for overlap.
                latest = max(word["end"], words[first]["start"] + MIN_DUR)
                if word["end"] - 0.00051 <= end <= latest + 0.00051:
                    return seg, first, last + 1
                break
    return None


def distribute_words(tokens, start, end):
    duration = end - start
    return [{"word": token, "start": start + duration * i / len(tokens),
             "end": start + duration * (i+1) / len(tokens)}
            for i, token in enumerate(tokens)]


def changed_words(raw, text):
    """Keep timestamps for unchanged words and distribute new words inside the edit."""
    words = [part for w in raw
             for part in distribute_words(w["word"].split(), w["start"], w["end"])]
    tokens = text.split()
    original = [w["word"] for w in words]
    if tokens == original:
        return words
    out = []
    for tag, a, b, c, d in SequenceMatcher(None, original, tokens, autojunk=False).get_opcodes():
        if tag == "equal":
            out.extend(words[a:b])
        elif tag == "replace":
            out.extend(distribute_words(tokens[c:d], words[a]["start"], words[b-1]["end"]))
        elif tag == "insert":
            # A newly requested word has no ASR timestamp of its own. Share
            # its neighbor's measured window so every new word can be timed.
            if a < len(words):
                anchor = words[a]
                parts = distribute_words([*tokens[c:d], anchor["word"]], anchor["start"], anchor["end"])
                out.extend(parts[:-1])
                words[a] = parts[-1]
            else:
                anchor = out.pop()
                out.extend(distribute_words([anchor["word"], *tokens[c:d]], anchor["start"], anchor["end"]))
    return out


def revise_cues(result, reviewed, rules, limits):
    cue_map, replace_map, matchers = rules
    if any(number > len(reviewed) for number in cue_map):
        raise ValueError(f"wording override names a cue outside the {len(reviewed)} reviewed cues")
    exact = {one_reviewed_match(reviewed, m): m["text"] for m in matchers}
    exact.update({number - 1: text for number, text in cue_map.items()})
    revised, phrase_count = replace_reviewed_phrases(reviewed, replace_map)
    if limits:
        segments, starts = index_source_words(result)
    out, pending = [], []
    previous = None
    deleted = 0
    for i, cue in enumerate(reviewed):
        start, end, original = cue
        text = exact.get(i, revised[i])
        span = source_span(cue, segments, starts) if limits and i not in exact and text else None
        if pending and (span is None or (span[0], span[1]) != previous):
            out.extend(group_words(pending, *limits, stop_at=min(pending_end, start)))
            pending.clear()
        if span:
            seg, first, stop = span
            pending.extend(changed_words(segments[seg][first:stop], text))
            previous = (seg, stop)
            pending_end = end
        else:
            if not text.strip():
                deleted += 1
                continue
            if i not in exact:
                text = original if text == " ".join(original.split()) else wrap(text)
            text = text.replace("\r\n", "\n").replace("\r", "\n")
            if re.search(r"\n[ \t]*\n", text.strip()):
                raise ValueError("a cue replacement cannot contain a blank SRT separator line")
            out.append((start, end, text.strip("\n")))
    if pending:
        out.extend(group_words(pending, *limits, stop_at=pending_end))
    return out, {"matched_cues": len(matchers), "replaced_cues": len(cue_map),
                 "replaced_phrases": phrase_count, "deleted_cues": deleted}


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
    parser.add_argument("--reference-srt",
                        help="The SRT from the reviewed delivery. Write this revision to a new output path.")
    parser.add_argument("--output", default="captions.srt", help="Output SRT path (default: captions.srt)")
    parser.add_argument("--density", choices=sorted(DENSITY_PRESETS),
                        help="Caption density preset: sparse = fewer/longer cues, dense = more/shorter cues (default: standard)")
    parser.add_argument("--max-chars", type=int, default=None,
                        help="Max characters per cue; overrides the density preset")
    parser.add_argument("--max-dur", type=float, default=None,
                        help="Max seconds per cue; overrides the density preset")
    parser.add_argument("--overrides", default=None,
                        help="Path to wording-overrides JSON (see module docstring)")
    args = parser.parse_args()

    if args.manifest:
        result = build_from_manifest(args.manifest)
    elif args.transcript:
        with open(args.transcript) as f:
            result = json.load(f)
    else:
        parser.error("give a transcript.json or --manifest edit_manifest.json")

    density = args.density or "standard"
    preset = DENSITY_PRESETS[density]
    max_chars = args.max_chars if args.max_chars is not None else preset["max_chars"]
    max_dur = args.max_dur if args.max_dur is not None else preset["max_dur"]
    if max_chars < 1 or not math.isfinite(max_dur) or max_dur <= 0:
        parser.error("caption character and duration limits must be positive")
    note = f"density={density} (max {max_chars} chars / {max_dur}s per cue)"
    try:
        rules = load_overrides(args.overrides) if args.overrides else ({}, {}, [])
        if args.reference_srt:
            if (os.path.realpath(args.reference_srt) == os.path.realpath(args.output)
                    or os.path.exists(args.output) and os.path.samefile(args.reference_srt, args.output)):
                parser.error("choose a new --output path to preserve the reviewed SRT")
            reviewed = read_reviewed_srt(args.reference_srt)
            regroup = any(v is not None for v in (args.density, args.max_chars, args.max_dur))
            limits = (max_chars, max_dur) if regroup else None
            cues, stats = revise_cues(result, reviewed, rules, limits)
            if not regroup:
                note = "preserved delivered cue boundaries"
        else:
            cues = build_cues(result, max_chars, max_dur)
            if args.overrides:
                cues, stats = apply_overrides(cues, *rules)
    except (OSError, ValueError, TypeError) as exc:
        parser.error(str(exc))
    if args.overrides:
        note += (f"; overrides: {stats['replaced_cues']} numbered, "
                 f"{stats['matched_cues']} matched by words/time, "
                 f"{stats['deleted_cues']} deleted, {stats['replaced_phrases']} phrase(s) replaced")

    with open(args.output, "w", encoding="utf-8") as f:
        for i, (start, end, text) in enumerate(cues, 1):
            f.write(f"{i}\n{fmt_ts(start)} --> {fmt_ts(end)}\n{text}\n\n")

    print(f"Wrote {len(cues)} captions to {args.output} [{note}]")


if __name__ == "__main__":
    main()
