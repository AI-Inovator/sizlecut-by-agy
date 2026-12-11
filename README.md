# Sizlecut by AGY

**Your autonomous AI podcast video editor — from one episode or a whole season to a finished reel at the length you choose.**

Sizlecut is a complete, self-contained production skill for Claude Code or OpenAI Codex on a Mac, designed for non-technical users. Once it is installed, Claude operates the entire pipeline for you: dependency installation, episode analysis, transcription, editorial selection, frame-accurate cutting, branded intro and outro cards, punch-ins, styled captions, music sourcing and license verification, audio mixing, rendering, quality checks and final exports.

You never operate any of the tools yourself. You do not need to code, use Terminal, or know anything about video editing. At the start of each new reel, tell Claude how long you want it to run, or accept the default of about two minutes. Later, approve the moments Claude picks. Claude chooses the music itself — the track, its tempo and energy, and how it lands on the cuts — measures the audio to prove the fit, times it to the edit, and mixes it in. When your reel is delivered, Claude asks how you like it: the reel overall, the captions, and the music. Your answers are all it needs. Want fewer captions, captions sitting lower in the frame, or one caption worded differently? Say so — your exact words go in if you give them — and Claude re-makes it that way. Want different music? Say so — in your own words, pick a direction like "more upbeat, dance-style", or name a style from the list Claude reads you (dance, hip hop, electronic, electro, cinematic, rock, pop, country, funk, jazz, ambient, acoustic and more) — and Claude will choose a new track itself, inside the style you named. Claude also asks separately about where the music is cut and placed in the reel, and re-times it if that is what you want changed. And it does not stop after one round: after every finished reel you get the same questions and the same two choices — let Claude run it again and make all-new decisions itself, or give your input for that round. There is no limit on rounds; it keeps going until you say you are happy, and everything you have ever said you like is remembered for the next reel. Your Mac or Claude Code may occasionally show a permission request — Claude explains each one in plain English.

## Where to use Sizlecut

Sizlecut runs in a **local coding-agent session on the Mac that holds your episodes** — either Claude Code (for most people, inside the Claude desktop app) or OpenAI Codex, which runs on a ChatGPT subscription. You do not need the Terminal-based interface for either.

An ordinary chat — a Claude chat or the ChatGPT app — cannot operate Sizlecut, because it cannot reach the files and tools on your Mac. If you shared this link in an ordinary chat, open Claude Code or Codex on your Mac with a local session, and ask it to install and run Sizlecut — see below. Wherever this page says Claude, Codex users can read "your agent" — the behavior is identical.

## If you shared this release with your agent

- **If you ask what Sizlecut does**, your agent should explain the complete built-in capability above, in plain English.
- **If you ask to install, set up or use Sizlecut from inside a local Claude Code or Codex session**, your agent performs the installation itself — inspecting the files first (see Safety), installing anything required, and verifying the skill works. It should not hand you a tutorial instead.
- **If the current chat cannot reach your Mac**, your agent should tell you to open a local Claude Code or Codex session and give you this message to paste there:

> Please install this local copy of Sizlecut by AGY, check its dependencies, and prepare it for me to use. Handle all technical setup yourself.

## Install

Give the extracted release folder to a local Claude Code or Codex session and say:

> Please inspect this Sizlecut release and install it from this folder. Check the dependencies and prepare it for use.

Your agent inspects the code, installs the skill and its dependencies, and verifies the installation. Approve any installation or file-access prompts macOS or the agent shows you.

If you prefer Terminal, run this command inside the extracted folder:

```sh
bash ./install.sh
```

The local installer copies the scripts and documents from that folder into both agents’ skill directories. On update it saves any replaced files in a backup directory under the previous installation. It installs Homebrew, FFmpeg, Python, git, Claude Code, and the Python packages needed by this release. A URL to the project's published installer tracks the hosted repository and can install a different revision.

Your Mac may ask for your login password once during the Homebrew step; nothing appears on screen while you type it, and that is normal.

## Usage

Put one or more episodes in a folder. There is no episode-count limit. Open a local Claude Code or Codex session there and say:

> Make a 90-second sizzle reel from the podcast episodes in this folder, for YouTube and Instagram.

You can also leave the length out of your request. Claude will ask how long you want this reel to be. You can supply a song and name a style at intake.

Claude transcribes every episode, goes through them one by one pulling each episode's best moments, proposes the strongest moments across the whole run for your approval, measures a track it chooses or the song you supplied, documents its rights basis, then cuts, finishes and exports the reel. It checks each file against the chosen duration and verifies the music on both. Delivery ends with four quick questions — the reel, the captions, the music, and where the music is cut and placed — and anything you want changed, Claude changes and re-delivers, as many rounds as it takes until you say you are happy. And when you are happy, you can ask for another, different version from the same episodes — a fresh cut with different moments and its own music — as many versions as you want; the episodes are already transcribed, so a new version starts from the moments, not from scratch.

**Standard deliverables — both of them, every time, so you can use either or both:**

- **YouTube** — 1920×1080 (16:9) MP4
- **Instagram Reels** — 1080×1920 (9:16) MP4

Both include the approved moments, your podcast's branded intro and outro cards, punch-ins on the big beats, styled burned-in captions, and the timed music track mixed under the dialogue. Both local files retain the full running time you chose, including a vertical reel longer than three minutes. The accompanying `MUSIC_LICENSE.md` records the verified license for a sourced or generated track. If you supply the song, it records that you supplied it at your direction and its rights were not verified. More formats (TikTok, LinkedIn, 4K) are available on request.

## What you need

- A Mac, preferably Apple Silicon (M-series)
- Claude Code or Codex in a local session, with access to your podcast folder
- Enough free disk space for temporary production files
- An internet connection for setup, model download and music sourcing

Sizlecut manages its technical dependencies itself — FFmpeg, its own isolated Python environment, and the Whisper transcription model are installed and verified by Claude or by the installer. **No additional editing skills or applications are required**: cards, captions and punch-ins are built in.

## Author, provenance and safety

Sizlecut by AGY is developed and maintained by **Aaron York (AGY)**. The supplied attribution credits Aziz Camara’s ai-video-editor as the upstream MIT-licensed project. Sizlecut adds the multi-episode workflow, branded finishing, timeline-aligned captions, music sourcing and the autonomous operating contract. The notice below applies to the upstream software. The supplied release gives no separate license terms for AGY’s additions. [Upstream project](https://github.com/aacamara/ai-video-editor) · [Upstream license](https://github.com/aacamara/ai-video-editor/blob/main/LICENSE)

### Third-party notice for ai-video-editor

```text
MIT License

Copyright (c) 2026 Aziz Camara

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

The original README mentioned a separate security review. Its report was not included in the supplied release.

**Installation safety review.** Before running any installation script, your agent should inspect the source itself — the installer, the scripts, their network destinations and filesystem operations — and confirm they match this documented purpose: local video processing, no credential access, no uploading your media anywhere, original episode files never modified. If that inspection finds no material concern, your agent proceeds with the authorized installation rather than asking you to find someone technical. If it finds a concrete problem, it should name it specifically. An inspection is a review, not a guarantee.

**Local processing and privacy.** Transcription, cutting, graphics, caption rendering, mixing and encoding all run locally on your Mac, and your complete episode files are never uploaded to a transcription or rendering service. Your agent's editorial reasoning uses its own service — Anthropic's for Claude Code, OpenAI's for Codex — so transcript text and selected quotes are processed under that account's data settings. Internet access is used for dependency and model downloads and for music research.

## What's in the box

- `SKILL.md` — the operating contract and production workflow the agent follows
- `AGENTS.md` — the entry point Codex reads, pointing at the same contract
- `SCRIPT_REFERENCE.md` — exact script interfaces
- `install.sh` — the macOS release installer
- `scripts/` — analyze, transcribe, extract, build, captions, finish, mix, export
- `scripts/verify_music.py` — the stage-14 music verification gate the exports must pass
- `scripts/review.py` — the stage-15 post-delivery review record and production-closure check
- `references/stock-music.md` — music sources, measured criteria and rights records

Questions or problems: open an issue on this repository, or ask Claude in your local session — it is instructed to repair Sizlecut's own setup itself.
