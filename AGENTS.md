# Sizlecut by AGY — agent entry point

This repository is Sizlecut, an autonomous podcast sizzle-reel production
skill. It runs in a local Claude Code session or a local OpenAI Codex
session on the user's Mac.

**Before doing anything else, read `SKILL.md` in full.** It is the binding
operating contract for every production: the owner's run-length choice
at intake (about two minutes by default), the stages, the one creative
approval, the music rules, the verification gates and the post-delivery
review. Follow it exactly; do not substitute your own workflow.

Process every episode in the named folder, whether it contains one
episode or many. Both local exports must keep the chosen running time.

- Scripts live in `scripts/`; exact interfaces are in `SCRIPT_REFERENCE.md`.
- Background and rules references live in `references/` — the music
  licensing rules in `references/stock-music.md` are part of the contract,
  not optional reading.
- The README records the supplied author attribution, upstream notice
  and installation review procedure.
- Install locations: Claude Code `~/.claude/skills/sizlecut`; Codex
  `~/.agents/skills/sizlecut`. When you install the skill, place this
  folder at the location for your own runtime.
- If the user asks what Sizlecut does, explain it in plain English from
  the README. If they ask to install or use it, do the work yourself —
  never hand them a tutorial.
