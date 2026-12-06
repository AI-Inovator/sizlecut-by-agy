#!/usr/bin/env bash
# Sizlecut by AGY — one-step installer for macOS.
#
# Installs everything Sizlecut needs and puts the skill in your Claude
# skills folder:
#   - Homebrew (if missing)
#   - ffmpeg, Python, git
#   - Claude Code (if missing)
#   - the Sizlecut skill itself (~/.claude/skills/sizlecut)
#   - Whisper, inside Sizlecut's own isolated Python environment
#
# Run it with one paste in Terminal:
#   curl -fsSL https://raw.githubusercontent.com/AI-Inovator/sizlecut-by-agy/main/install.sh | bash
#
# Your Mac may ask for your login password once, while Homebrew installs.
# Nothing appears on screen while you type it — that is normal.
# Safe to run again: it only installs what is missing, updates the skill,
# and never touches your episode files or anything outside the skill folder.

set -e

echo "==> Sizlecut installer"

# Homebrew
if ! command -v brew >/dev/null 2>&1; then
  echo "==> Installing Homebrew (your Mac may ask for your login password)..."
  /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
fi
if [ -x /opt/homebrew/bin/brew ]; then
  eval "$(/opt/homebrew/bin/brew shellenv)"
elif [ -x /usr/local/bin/brew ]; then
  eval "$(/usr/local/bin/brew shellenv)"
fi

# Core tools
echo "==> Installing ffmpeg, Python and git..."
brew install ffmpeg python git

# Claude Code
if ! command -v claude >/dev/null 2>&1; then
  echo "==> Installing Claude Code..."
  curl -fsSL https://claude.ai/install.sh | bash
fi

# The skill itself
SKILL_DIR="$HOME/.claude/skills/sizlecut"
echo "==> Installing the Sizlecut skill..."
mkdir -p "$HOME/.claude/skills"
if [ -d "$SKILL_DIR/.git" ]; then
  git -C "$SKILL_DIR" pull --ff-only
else
  rm -rf "$SKILL_DIR"
  git clone https://github.com/AI-Inovator/sizlecut-by-agy "$SKILL_DIR"
fi

# Whisper, in Sizlecut's own isolated Python environment.
# (Homebrew Python is externally managed, so packages belong in a venv —
# never system-wide, never --break-system-packages. Apple Silicon uses
# mlx-whisper; Intel Macs use openai-whisper on CPU.)
echo "==> Setting up transcription (Whisper)..."
if [ ! -x "$SKILL_DIR/.venv/bin/python" ]; then
  python3 -m venv "$SKILL_DIR/.venv"
fi
if [ "$(uname -m)" = "arm64" ]; then
  "$SKILL_DIR/.venv/bin/python" -m pip install --upgrade mlx-whisper
else
  "$SKILL_DIR/.venv/bin/python" -m pip install --upgrade openai-whisper
fi

echo ""
echo "Done. Sizlecut is installed."
echo "Open Claude Code and say:"
echo "  Make a 2-minute sizzle reel from the podcast episodes in my folder."
echo "Claude does everything else itself."
