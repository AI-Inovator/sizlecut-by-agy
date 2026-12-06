# Security — Sizlecut by AGY

## Provenance

- **Author and maintainer:** Aaron York (AGY)
- **Repository:** https://github.com/AI-Inovator/sizlecut-by-agy
- **Upstream base:** [ai-video-editor](https://github.com/aacamara/ai-video-editor)
  by Aziz Camara, MIT License. The upstream LICENSE file is included
  unmodified in this repository.

## Review performed before publication (December 2026)

Three candidate codebases were audited before Sizlecut was assembled
(line-by-line review of every script, install path and network call).
The two that were rejected — one GPL-3.0 standalone app, one unlicensed
skill — were excluded on license grounds. The selected upstream (MIT) was
adopted only after three fixes were identified and applied:

1. Clip labels are sanitized before use in file paths.
2. Export presets preserve aspect ratio (the upstream stretched video).
3. The music-bed end parameter defaults to the end of the video.

Sizlecut's own additions (finish_reel.py, make_captions.py, install.sh,
the multi-episode workflow and this documentation set) were written for
this repository and production-tested before publication — the finishing
engine was run end to end on sample media and its output frames inspected.

This is an author review, not an independent third-party security audit.
The full source is public precisely so that Claude — or any reviewer —
can inspect it before running it, as the README's installation safety
review describes.

## What Sizlecut does

- Runs FFmpeg/ffprobe and Whisper **locally** on the user's Mac.
- Reads episode files; writes only inside its project workspace and the
  exports folder. **Original episode files are never modified, moved or
  deleted.**
- Network access, only for: dependency installation (Homebrew, PyPI),
  the Whisper model download (Hugging Face), the skill's own git clone,
  and stock-music search and download from the library the track is
  sourced from.

## What Sizlecut never does

- No access to passwords, keychains, credentials, browser data or
  unrelated files.
- No uploading of episode video or audio to any service. (Claude's own
  editorial reasoning uses the Claude service under the user's account —
  see the README's privacy section.)
- No publishing: finished files are delivered locally. Posting to
  YouTube, Instagram or anywhere else happens only on a separate,
  explicit request.
- No purchases, subscriptions or account creation on the user's behalf.

## Dependency sources

| Dependency | Source |
|---|---|
| Homebrew | brew.sh official installer |
| FFmpeg, Python, git | Homebrew formulae |
| mlx-whisper / openai-whisper | PyPI, inside Sizlecut's own venv |
| Whisper model weights | Hugging Face (mlx-community / OpenAI) |
| Claude Code | claude.ai official installer |
| The skill itself | This GitHub repository |

macOS and Claude Code permission prompts remain in force throughout;
Sizlecut's documentation instructs Claude to respect denied permissions
and never to ask for the user's password in conversation.
