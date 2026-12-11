#!/usr/bin/env bash
# Sizlecut by AGY — one-step installer for macOS.
#
# Installs everything Sizlecut needs and puts the skill in your agent
# skills folders:
#   - Homebrew (if missing)
#   - ffmpeg, Python, git
#   - Claude Code (if missing)
#   - the Sizlecut skill itself (~/.claude/skills/sizlecut, mirrored to
#     ~/.agents/skills/sizlecut so Codex can run it too)
#   - Whisper and NumPy, inside Sizlecut's own isolated Python environment
#
# From the reviewed release folder, run: bash ./install.sh
#
# Your Mac may ask for your login password once, while Homebrew installs.
# Nothing appears on screen while you type it — that is normal.
# Existing episode files are never installation targets.

set -euo pipefail

echo "==> Sizlecut installer"

if [ "$(uname -s)" != Darwin ]; then
  echo "Sizlecut's installer requires macOS." >&2
  exit 1
fi

SKILL_DIR="$HOME/.claude/skills/sizlecut"
CODEX_DIR="$HOME/.agents/skills/sizlecut"
RELEASE_FILES=(SKILL.md README.md AGENTS.md SCRIPT_REFERENCE.md install.sh
  references/stock-music.md scripts/analyze_video.py scripts/analyze_music.py
  scripts/build_reel.py scripts/export_platforms.py scripts/extract_clips.py
  scripts/finish_reel.py scripts/make_captions.py scripts/mix_audio.py
  scripts/review.py scripts/transcribe.py scripts/verify_music.py)
SOURCE_DIR=""
if [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "${BASH_SOURCE[0]}" ]; then
  SOURCE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
  for item in "${RELEASE_FILES[@]}"; do
    if [ ! -f "$SOURCE_DIR/$item" ]; then
      echo "Missing release file: $item. Run the installer from the complete extracted release." >&2
      exit 1
    fi
  done
fi

# Inspect both locations before modifying either one.
for dir in "$SKILL_DIR" "$CODEX_DIR"; do
  if [ -e "$dir" ] && ! { [ -f "$dir/SKILL.md" ] && grep -Eq '^name:[[:space:]]*sizlecut[[:space:]]*$' "$dir/SKILL.md"; }; then
    echo "An existing folder at $dir is not identifiable as Sizlecut. It was left in place." >&2
    exit 1
  fi
  if [ -L "$dir/scripts" ] || [ -L "$dir/references" ]; then
    echo "The installed scripts or references folder at $dir is a symbolic link. Inspect the location before updating." >&2
    exit 1
  fi
done

# Homebrew
if ! command -v brew >/dev/null 2>&1 && [ ! -x /opt/homebrew/bin/brew ] && [ ! -x /usr/local/bin/brew ]; then
  echo "==> Installing Homebrew (your Mac may ask for your login password)..."
  brew_installer="$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
  /bin/bash -c "$brew_installer"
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

install_reviewed_release() {
  local dir="$1" item backup="" next
  mkdir -p "$dir/scripts" "$dir/references"
  for item in "${RELEASE_FILES[@]}"; do
    if cmp -s "$SOURCE_DIR/$item" "$dir/$item"; then
      continue
    fi
    if [ -e "$dir/$item" ] || [ -L "$dir/$item" ]; then
      if [ ! -f "$dir/$item" ]; then
        echo "Expected a regular file at $dir/$item." >&2
        return 1
      fi
      if [ -z "$backup" ]; then
        backup="$(mktemp -d "$dir/.release-backup.XXXXXX")"
        echo "    Saving replaced files in $backup"
      fi
      mkdir -p "$backup/$(dirname "$item")"
      cp -p "$dir/$item" "$backup/$item"
    fi
    next="$(mktemp "$dir/$(dirname "$item")/.sizlecut.XXXXXX")"
    cp -p "$SOURCE_DIR/$item" "$next"
    mv -f "$next" "$dir/$item"
  done
}

# A local release always supplies its own code, including when updating
# a checkout. Streaming the published installer still uses its repository.
echo "==> Installing the Sizlecut skill..."
mkdir -p "$(dirname "$SKILL_DIR")" "$(dirname "$CODEX_DIR")"
for DIR in "$SKILL_DIR" "$CODEX_DIR"; do
  if [ -n "$SOURCE_DIR" ]; then
    install_reviewed_release "$DIR"
  elif [ -d "$DIR/.git" ]; then
    git -C "$DIR" pull --ff-only
  elif [ -d "$DIR" ]; then
    echo "    To update the existing non-checkout at $DIR, run install.sh from the extracted release." >&2
    exit 1
  else
    git clone https://github.com/AI-Inovator/sizlecut-by-agy "$DIR"
  fi
done

# Whisper, in Sizlecut's own isolated Python environment.
# (Homebrew Python is externally managed, so packages belong in a venv —
# never system-wide, never --break-system-packages. Apple Silicon uses
# mlx-whisper; Intel Macs use openai-whisper on CPU.)
echo "==> Setting up transcription (Whisper) in both installs..."
for DIR in "$SKILL_DIR" "$CODEX_DIR"; do
  if [ ! -x "$DIR/.venv/bin/python" ]; then
    python3 -m venv "$DIR/.venv"
  fi
  if [ "$(uname -m)" = "arm64" ]; then
    "$DIR/.venv/bin/python" -m pip install numpy mlx-whisper
  else
    "$DIR/.venv/bin/python" -m pip install numpy openai-whisper
  fi
done

echo ""
echo "Done. Sizlecut is installed for Claude Code and Codex."
echo "Open Claude Code or Codex and say:"
echo "  Make a sizzle reel from the episodes in my folder. Ask me how long it should be."
echo "Your agent does everything else itself."
