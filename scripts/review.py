#!/usr/bin/env python3
"""Record the stage-15 post-delivery review and gate production closure.

Usage:
  python scripts/review.py begin  --project-dir <project>
  python scripts/review.py record --project-dir <project> --answers <answers.json>
  python scripts/review.py check  --project-dir <project>

The review is a mechanism, not a suggestion. `begin` opens a review
round in REVIEW.json — only after the stage-14 gate has passed
(MUSIC_VERIFICATION.json shows pass and delivery_ready true) — and
records the four questions from SKILL.md stage 15 exactly as they must
be asked. `record` files the owner's answers for the open round: each
of the four areas is {"happy": true|false, "notes": "..."}; the round
closes as "complete" only when she is happy with all four — and only
once the delivered exports validate exactly as `check` validates
them, so a round cannot be closed complete before delivery ran —
otherwise
"changes_requested" and the loop continues (apply the feedback,
re-deliver, `begin` the next round). The music answers are mirrored
into MUSIC_STATUS.json's verdict and a review summary into
project_state.json. `check` is the closure gate: it exits 0 only when
REVIEW.json exists, its latest status is "complete" with a final round
recording her happy on all four questions, AND every state file that
completion relies on is present and consistent — MUSIC_VERIFICATION.json
(pass, delivery_ready), MUSIC_STATUS.json (VERIFIED), the project
state's review summary, and a delivered export on disk for every
gate-verified platform whose receipt and actual bytes still match the
verification record. A production cannot be marked complete without a
recorded review in which she said she was happy, and not on the word
of any single file.
"""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

import analyze_music as music


QUESTIONS = [
    ("overall", "Are you happy with the reel?"),
    ("captions", "Do you want any changes to the captions at all? If you do: "
                 "where should they sit, how many of them should there be, "
                 "and what should they say? If you give me exact words, your "
                 "words go in — they win over the transcript."),
    ("music", "Is the music right — the track itself, its style and its tempo?"),
    ("music_clipping_placement", "And where the music is cut and placed in the "
                                 "reel — where it starts, which part of the "
                                 "track plays, where it peaks — does that work "
                                 "for you?"),
]
QUESTION_KEYS = [key for key, _ in QUESTIONS]


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_json(path, title):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError(f"cannot read {title} ({path}): {error}")
    if not isinstance(data, dict):
        raise ValueError(f"{title} must be a JSON object: {path}")
    return data


def review_path(project):
    return Path(project) / "REVIEW.json"


def read_review(project):
    path = review_path(project)
    if not path.is_file():
        return None
    return load_json(path, "review record")


def require_delivered(project):
    verification_path = Path(project) / "MUSIC_VERIFICATION.json"
    if not verification_path.is_file():
        raise ValueError(
            "review gate: MUSIC_VERIFICATION.json is missing — the review "
            "runs after a gate-passed delivery; run the stage-14 gate first")
    verification = load_json(verification_path, "music verification")
    if verification.get("pass") is not True or verification.get("delivery_ready") is not True:
        raise ValueError(
            "review gate: MUSIC_VERIFICATION.json does not show pass and "
            "delivery_ready true — nothing has been delivered to review")


def begin(args):
    project = Path(args.project_dir).resolve()
    require_delivered(project)
    review = read_review(project)
    if review is None:
        review = {"review": "post-delivery", "status": "not_started", "rounds": []}
    if review.get("status") == "awaiting_answers":
        raise ValueError(
            f"review gate: round {review.get('current_round')} is already open "
            "and awaiting her answers — record them before opening another")
    if review.get("status") == "complete":
        raise ValueError(
            "review gate: the review is already complete — she said she was "
            "happy; this production's review loop is closed")
    number = len(review.get("rounds", [])) + 1
    review.setdefault("rounds", []).append({
        "round": number,
        "asked_at": now(),
        "questions": [{"key": key, "question": text} for key, text in QUESTIONS],
        "answers": None,
        "recorded_at": None,
        "status": "awaiting_answers",
    })
    review["status"] = "awaiting_answers"
    review["current_round"] = number
    music.write_record(review_path(project), review)
    print(f"Review round {number} opened in {review_path(project)}. Ask her, in plain words:")
    for key, text in QUESTIONS:
        print(f"  {key}: {text}")
    return 0


def validate_answers(raw):
    if not isinstance(raw, dict):
        raise ValueError("answers must be a JSON object keyed by the four review areas")
    unknown = sorted(set(raw) - set(QUESTION_KEYS))
    if unknown:
        raise ValueError(f"unknown review areas: {', '.join(unknown)} "
                         f"(expected {', '.join(QUESTION_KEYS)})")
    answers = {}
    for key in QUESTION_KEYS:
        entry = raw.get(key)
        if not isinstance(entry, dict) or not isinstance(entry.get("happy"), bool):
            raise ValueError(
                f"answers.{key} must be an object with \"happy\": true or false "
                "— every one of the four questions needs her answer")
        notes = entry.get("notes", "")
        if not isinstance(notes, str):
            raise ValueError(f"answers.{key}.notes must be a string")
        answers[key] = {"happy": entry["happy"], "notes": notes}
    return answers


def record(args):
    project = Path(args.project_dir).resolve()
    require_delivered(project)
    review = read_review(project)
    if review is None or review.get("status") != "awaiting_answers":
        raise ValueError(
            "review gate: no review round is open — run `review.py begin` and "
            "ask the four questions before recording answers")
    answers = validate_answers(load_json(Path(args.answers), "answers"))
    current = review["rounds"][-1]
    complete = all(entry["happy"] for entry in answers.values())
    if complete:
        # Closing a round as complete must mean the same thing here as
        # it does in `check`: the gate-verified exports must actually
        # have been delivered, with receipts and bytes still matching
        # the verification record. Validate before writing anything —
        # a refusal here leaves REVIEW.json, MUSIC_STATUS.json and
        # project_state.json exactly as they were.
        verification = load_json(project / "MUSIC_VERIFICATION.json",
                                 "music verification")
        problems = delivered_export_problems(project, verification)
        if problems:
            raise ValueError(
                "review gate: cannot record this production as complete — "
                + "; ".join(problems)
                + " — run delivery mode first (export_platforms.py "
                "without --candidates, once per verified platform) so "
                "the delivered exports exist, then record her answers")
    current["answers"] = answers
    current["recorded_at"] = now()
    current["status"] = "complete" if complete else "changes_requested"
    review["status"] = current["status"]

    status_path = project / "MUSIC_STATUS.json"
    if status_path.is_file():
        status = load_json(status_path, "music status")
        status["verdict"] = {
            "round": current["round"],
            "recorded_at": current["recorded_at"],
            "overall_happy": answers["overall"]["happy"],
            "music_happy": answers["music"]["happy"],
            "music_notes": answers["music"]["notes"],
            "music_clipping_placement_happy": answers["music_clipping_placement"]["happy"],
            "music_clipping_placement_notes": answers["music_clipping_placement"]["notes"],
        }
        music.write_record(status_path, status)

    state_path = project / "project_state.json"
    if state_path.is_file():
        state = load_json(state_path, "project state")
        state["review"] = {
            "status": review["status"],
            "rounds_recorded": len(review["rounds"]),
            "last_round": current["round"],
            "last_recorded_at": current["recorded_at"],
        }
        state["production_status"] = "complete" if complete else "in_review"
        music.write_record(state_path, state)

    music.write_record(review_path(project), review)
    if complete:
        print(f"Review round {current['round']} recorded: she is happy with all "
              "four areas. The production may be marked complete.")
    else:
        unhappy = [key for key, entry in answers.items() if not entry["happy"]]
        print(f"Review round {current['round']} recorded: changes requested on "
              f"{', '.join(unhappy)}. Apply the feedback, re-deliver, and begin "
              "the next round — the production is NOT complete.")
    return 0


def find_delivered(project, platform, export_sha256, master_sha256):
    """Locate the delivered (non-candidate) export for a platform whose
    receipt and actual bytes both match the gate-verified record."""
    for receipt_path in sorted(project.rglob("*.mp4.source.json")):
        try:
            receipt = load_json(receipt_path, "export receipt")
        except ValueError:
            continue
        if receipt.get("candidate") is not False:
            continue
        if receipt.get("platform") != platform:
            continue
        if receipt.get("export_sha256") != export_sha256:
            continue
        if receipt.get("master_sha256") != master_sha256:
            continue
        video = Path(str(receipt_path)[: -len(".source.json")])
        if video.is_file() and music.sha256_of(video) == export_sha256:
            return video
    return None


def delivered_export_problems(project, verification):
    """Problems with the delivered exports a completion relies on.

    Shared by `record` (which must not close a round as complete
    before delivery) and `check` (which re-validates the same chain
    afterwards), so the two can never disagree about what "complete"
    requires: for every platform in the gate record, a delivered
    (non-candidate) export on disk whose receipt agrees with the
    record and whose actual bytes still hash to the verified value.
    """
    problems = []
    entries = [entry for entry in verification.get("exports", [])
               if isinstance(entry, dict) and entry.get("platform")
               and entry.get("sha256")]
    if not entries:
        problems.append("MUSIC_VERIFICATION.json records no verified exports")
    for entry in entries:
        if find_delivered(project, entry["platform"], entry["sha256"],
                          verification.get("master_sha256")) is None:
            problems.append(
                f"no delivered {entry['platform']} export on disk "
                "matches the gate-verified bytes — it is missing, was "
                "replaced, or its receipt no longer agrees with the "
                "verification record")
    return problems


def check(args):
    project = Path(args.project_dir).resolve()
    try:
        review = read_review(project)
    except ValueError as error:
        print(f"FAIL review closure — {error}")
        return 1
    if review is None:
        print("FAIL review closure — REVIEW.json does not exist: the stage-15 "
              "post-delivery review was never run, so this production cannot "
              "be marked complete")
        return 1
    if review.get("status") != "complete":
        print(f"FAIL review closure — review status is {review.get('status')!r}, "
              "not \"complete\": the production cannot be marked complete until "
              "a recorded review round ends with her happy on all four questions")
        return 1
    # A "complete" review is only as good as the records it relies on.
    # Validate the whole chain before the production may be marked
    # complete: the review record itself, the gate record, the music
    # state, the delivered files' actual bytes, and the project state's
    # summary of all of it.
    problems = []
    rounds = review.get("rounds")
    if not isinstance(rounds, list) or not rounds:
        problems.append("REVIEW.json says complete but records no rounds")
        rounds = []
    else:
        final = rounds[-1]
        if not isinstance(final, dict) or final.get("status") != "complete":
            problems.append("the final review round is not recorded as complete")
        else:
            answers = final.get("answers")
            if not isinstance(answers, dict):
                problems.append("the final review round has no recorded answers")
            else:
                for key in QUESTION_KEYS:
                    entry = answers.get(key)
                    if not isinstance(entry, dict) or entry.get("happy") is not True:
                        problems.append(
                            f"the final round's {key} answer is missing or "
                            "not happy — the review record is inconsistent")
    verification = None
    verification_path = project / "MUSIC_VERIFICATION.json"
    if not verification_path.is_file():
        problems.append(
            "MUSIC_VERIFICATION.json does not exist — the stage-14 gate "
            "record this completion relies on is missing; re-run the gate "
            "and the delivery before marking the production complete")
    else:
        try:
            verification = load_json(verification_path, "music verification")
        except ValueError as error:
            problems.append(str(error))
        else:
            if verification.get("pass") is not True or \
                    verification.get("delivery_ready") is not True:
                problems.append(
                    "MUSIC_VERIFICATION.json does not show pass and "
                    "delivery_ready true")
                verification = None
    status_path = project / "MUSIC_STATUS.json"
    if not status_path.is_file():
        problems.append("MUSIC_STATUS.json does not exist — the music "
                        "state this completion relies on is missing")
    else:
        try:
            status = load_json(status_path, "music status")
            if status.get("state") != "VERIFIED":
                problems.append(
                    f"MUSIC_STATUS.json state is {status.get('state')!r}, "
                    "not VERIFIED")
        except ValueError as error:
            problems.append(str(error))
    if verification is not None:
        problems.extend(delivered_export_problems(project, verification))
    state_path = project / "project_state.json"
    if not state_path.is_file():
        problems.append("project_state.json does not exist — the stage-1 "
                        "state this completion relies on is missing")
    else:
        try:
            state = load_json(state_path, "project state")
        except ValueError as error:
            problems.append(str(error))
        else:
            summary = state.get("review")
            if isinstance(summary, dict):
                if summary.get("status") != "complete":
                    problems.append(
                        "project_state.json's review summary disagrees "
                        "with REVIEW.json (its status is not complete)")
                if rounds and summary.get("rounds_recorded") != len(rounds):
                    problems.append(
                        "project_state.json's review summary disagrees "
                        "with REVIEW.json (the round count differs)")
    if problems:
        for problem in problems:
            print(f"FAIL review closure — {problem}")
        print("The production cannot be marked complete until every state "
              "file it relies on is present and consistent.")
        return 1
    print(f"PASS review closure — REVIEW.json records {len(rounds)} "
          "round(s) ending with her happy on all four questions, and "
          "MUSIC_VERIFICATION.json, MUSIC_STATUS.json (VERIFIED), the "
          "project-state summary and the delivered exports' bytes all "
          "match the records they rely on")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("begin", "record", "check"))
    parser.add_argument("--project-dir", required=True)
    parser.add_argument("--answers", help="Answers JSON file (record only)")
    args = parser.parse_args()
    try:
        if args.command == "begin":
            return begin(args)
        if args.command == "record":
            if not args.answers:
                parser.error("record requires --answers <answers.json>")
            return record(args)
        return check(args)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"[ERROR] {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
