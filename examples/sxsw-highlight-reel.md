# Example: SXSW Presentation Highlight Reel

## Source Video

- **Event**: SXSW 2025
- **Title**: Driving AI and Cloud Adoption
- **Duration**: 50 min 58 sec
- **Resolution**: 3840x2160 (4K)
- **Codec**: H.264, 23.976fps, AAC stereo
- **Size**: 5.9 GB

## Goal

Create a 3-minute highlight reel for YouTube, LinkedIn, and sharing with hiring managers.

## Workflow

### 1. Analyze

```bash
python scripts/analyze_video.py presentation.mp4
```

### 2. Transcribe

```bash
python scripts/transcribe.py presentation.mp4 --output-dir ./work
```

Produced 535 segments with word-level timestamps using mlx-whisper (large-v3-turbo). Transcription took ~5.5 minutes on Apple Silicon.

### 3. AI Clip Selection

AI analyzed the transcript and selected 7 segments based on:
- Opening energy and audience engagement
- Speaker credentials (authority building)
- Key statistics ($20 trillion opportunity)
- Quotable insights (80/20 rule for customer success)
- Bold predictions (agentic AI as the future)
- Practical advice (start with baby steps)
- Strong closing call-to-action

### Clips Config

```json
[
  {"start": 2, "end": 8, "label": "opening-hook"},
  {"start": 26, "end": 48, "label": "credentials"},
  {"start": 133, "end": 155, "label": "20T-opportunity"},
  {"start": 666, "end": 702, "label": "80-20-rule"},
  {"start": 1413, "end": 1442, "label": "agentic-future"},
  {"start": 1862, "end": 1895, "label": "baby-steps"},
  {"start": 2077, "end": 2097, "label": "closing-cta"}
]
```

### 4. Extract and Build

```bash
python scripts/extract_clips.py presentation.mp4 clips.json --output-dir ./clips
python scripts/build_reel.py ./clips/ highlight_4k.mp4 --crossfade 0.5
python scripts/build_reel.py ./clips/ highlight_1080p.mp4 --crossfade 0.5 --scale 1920:1080
```

### 5. Add Music

Background music (Medina by Youssou N'Dour) with volume envelope:

```bash
python scripts/mix_audio.py highlight_4k.mp4 medina.wav highlight_4k_music.mp4
python scripts/mix_audio.py highlight_1080p.mp4 medina.wav highlight_1080p_music.mp4
```

## Output

| File | Resolution | Size | Platform |
|------|-----------|------|----------|
| highlight_4k_music.mp4 | 3840x2160 | 150 MB | YouTube |
| highlight_1080p_music.mp4 | 1920x1080 | 43 MB | LinkedIn, sharing |

**Final duration**: 2:45 (from 51 minutes of source material)
