# Sizlecut by AGY

**Your autonomous AI podcast video editor — from a whole season of episodes to one professionally finished two-minute sizzle reel.**

Sizlecut is a complete, self-contained production skill for Claude Code on a Mac, designed for non-technical users. Once it is installed, Claude operates the entire pipeline for you: dependency installation, episode analysis, transcription, editorial selection, frame-accurate cutting, branded intro and outro cards, punch-ins, styled captions, music sourcing and license verification, audio mixing, rendering, quality checks and final exports.

You never operate any of the tools yourself. You do not need to code, use Terminal, or know anything about video editing. Your only routine decisions are approving the moments Claude picks and the music track it recommends. Your Mac or Claude Code may occasionally show a permission request — Claude explains each one in plain English.

## Where to use Sizlecut

Sizlecut runs in a **local Claude Code session on the Mac that holds your episodes** — for most people, that's Claude Code inside the Claude desktop app. You do not need the Terminal-based interface.

An ordinary Claude chat (like the one you may be reading this in) cannot operate Sizlecut, because it cannot reach the files and tools on your Mac. If you shared this link in an ordinary chat, open Claude Code in the desktop app with a local session, and ask it to install and run Sizlecut — see below.

## If you shared this GitHub link with Claude

- **If you ask what Sizlecut does**, Claude should explain the complete built-in capability above, in plain English.
- **If you ask to install, set up or use Sizlecut from inside a local Claude Code session**, Claude performs the installation itself — inspecting the files first (see Safety), installing anything required, and verifying the skill works. It should not hand you a tutorial instead.
- **If the current chat cannot reach your Mac**, Claude should tell you to open a local Claude Code session and give you this message to paste there:

> Please install Sizlecut by AGY from https://github.com/AI-Inovator/sizlecut-by-agy, check its dependencies, and prepare it for me to use. Handle all technical setup yourself.

## Install

**The easy way — let Claude do it.** In a local Claude Code session, say:

> Install Sizlecut by AGY from https://github.com/AI-Inovator/sizlecut-by-agy and prepare it for use. Install anything it requires yourself.

Claude inspects the code, installs the skill and its dependencies, and verifies the installation. Approve any installation or file-access prompts macOS or Claude Code shows you.

**The one-paste way.** In Terminal, paste this single line — it installs Homebrew, FFmpeg, Python, Claude Code, the skill, and Whisper, and it is safe to run again:

```
curl -fsSL https://raw.githubusercontent.com/AI-Inovator/sizlecut-by-agy/main/install.sh | bash
```

Your Mac may ask for your login password once during the Homebrew step; nothing appears on screen while you type it, and that is normal.

## Usage

Put your episode MP4s in one folder, open a local Claude Code session there, and say:

> Make a 2-minute sizzle reel from the podcast episodes in this folder, for YouTube and Instagram.

Claude transcribes every episode, proposes the strongest moments across the whole run for your approval, recommends a music track with its license verified, then cuts, finishes and exports the reel — verifying both files before delivering them.

**Standard deliverables, every time:**

- **YouTube** — 1920×1080 (16:9) MP4
- **Instagram Reels** — 1080×1920 (9:16) MP4

Both include the approved moments, your podcast's branded intro and outro cards, punch-ins on the big beats, styled burned-in captions, and the verified music track mixed under the dialogue — plus a `MUSIC_LICENSE.md` file documenting the track's license. More formats (TikTok, LinkedIn, 4K) are available on request.

## What you need

- A Mac, preferably Apple Silicon (M-series)
- Claude Code in a local session, with access to your podcast folder
- Enough free disk space for temporary production files
- An internet connection for setup, model download and music sourcing

Sizlecut manages its technical dependencies itself — FFmpeg, its own isolated Python environment, and the Whisper transcription model are installed and verified by Claude or by the installer. **No additional editing skills or applications are required**: cards, captions and punch-ins are built in.

## Author, provenance and safety

Sizlecut by AGY is developed and maintained by **Aaron York (AGY)**. It is based on the open-source [ai-video-editor](https://github.com/aacamara/ai-video-editor) by Aziz Camara, used under the MIT License (see `LICENSE`), and was extended with the multi-episode workflow, the branded finishing engine, timeline-aligned captions, stock-music sourcing with license verification, and the autonomous operating contract in `SKILL.md`. Before publication, the codebase was reviewed for unsafe operations — see `SECURITY.md` for the review's scope.

**Installation safety review.** Before running any installation script, Claude should inspect the source itself — the installer, the scripts, their network destinations and filesystem operations — and confirm they match this documented purpose: local video processing, no credential access, no uploading your media anywhere, original episode files never modified. If that inspection finds no material concern, Claude proceeds with the authorized installation rather than asking you to find someone technical. If it finds a concrete problem, it should name it specifically. An inspection is a review, not a guarantee.

**Local processing and privacy.** Transcription, cutting, graphics, caption rendering, mixing and encoding all run locally on your Mac, and your complete episode files are never uploaded to a transcription or rendering service. Claude's editorial reasoning uses the Claude service, so transcript text and selected quotes are processed under your Anthropic account's data settings. Internet access is used for dependency and model downloads and for music research.

## What's in the box

- `SKILL.md` — the operating contract and production workflow Claude follows
- `SCRIPT_REFERENCE.md` — exact script interfaces
- `SECURITY.md` — provenance, review scope and safety model
- `install.sh` — the one-paste installer
- `scripts/` — analyze, transcribe, extract, build, captions, finish, mix, export
- `references/` — transcription, music licensing, audio mixing, FFmpeg and platform guides
- `examples/` — a worked sample production

Questions or problems: open an issue on this repository, or ask Claude in your local session — it is instructed to repair Sizlecut's own setup itself.
