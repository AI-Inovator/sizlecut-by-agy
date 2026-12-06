# Transcription Guide

## Tool Selection

| Tool | Platform | Speed | Setup |
|------|----------|-------|-------|
| mlx-whisper | Apple Silicon Mac | Fast (GPU) | `pip install mlx-whisper` |
| openai-whisper | NVIDIA GPU / CPU | Fast (GPU) / Slow (CPU) | `pip install openai-whisper` |
| whisper.cpp | Any (CPU optimized) | Medium | Build from source |

**Recommendation**: Use mlx-whisper on Apple Silicon Macs. It runs the model natively on the M-series GPU with excellent speed.

---

## Model Selection

| Model | Size | Relative Speed | Accuracy | Use Case |
|-------|------|---------------|----------|----------|
| tiny | 39M | 32x | Low | Language detection, quick preview |
| base | 74M | 16x | Medium | Draft transcripts |
| small | 244M | 6x | Good | Most general use |
| medium | 769M | 2x | Very Good | Professional transcripts |
| large-v3 | 1.55G | 1x | Best | Final production, critical accuracy |
| **large-v3-turbo** | **809M** | **8x** | **Near-best** | **Recommended: best speed/accuracy** |

For mlx-whisper, use the mlx-community variants:
```
mlx-community/whisper-large-v3-turbo    # Recommended
mlx-community/whisper-large-v3          # Maximum accuracy
mlx-community/whisper-small             # Quick transcripts
```

---

## Audio Extraction for Whisper

Whisper internally resamples all audio to 16kHz mono. Extract audio in this format to save memory and disk space:

```bash
ffmpeg -i input.mp4 -vn -ac 1 -ar 16000 -acodec pcm_s16le audio.wav
```

| Flag | Purpose |
|------|---------|
| `-vn` | No video (audio only) |
| `-ac 1` | Mono (1 channel) |
| `-ar 16000` | 16kHz sample rate |
| `-acodec pcm_s16le` | 16-bit PCM WAV |

---

## Running Transcription

### mlx-whisper (Python API)

```python
import mlx_whisper
import json

result = mlx_whisper.transcribe(
    "audio.wav",
    path_or_hf_repo="mlx-community/whisper-large-v3-turbo",
    word_timestamps=True,
    verbose=False
)

# Save JSON with word-level timestamps
with open("transcript.json", "w") as f:
    json.dump(result, f, indent=2)

# Save human-readable text
with open("transcript.txt", "w") as f:
    for seg in result["segments"]:
        start = seg["start"]
        end = seg["end"]
        text = seg["text"].strip()
        m_s, s_s = int(start // 60), int(start % 60)
        m_e, s_e = int(end // 60), int(end % 60)
        f.write(f"[{m_s:02d}:{s_s:02d} - {m_e:02d}:{s_e:02d}] {text}\n")
```

### openai-whisper (CLI)

```bash
whisper audio.wav --model large-v3-turbo --word_timestamps True --output_format json --output_dir .
```

---

## Transcript JSON Schema

The Whisper JSON output contains:

```json
{
  "text": "Full transcript text...",
  "segments": [
    {
      "id": 0,
      "seek": 0,
      "start": 2.92,
      "end": 8.54,
      "text": " Well thank you all for coming...",
      "tokens": [50365, 1042, 1309],
      "temperature": 0.0,
      "avg_logprob": -0.196,
      "compression_ratio": 1.602,
      "no_speech_prob": 2.4e-12,
      "words": [
        {"word": " Well", "start": 2.92, "end": 3.44, "probability": 0.602},
        {"word": " thank", "start": 3.44, "end": 3.70, "probability": 0.985},
        {"word": " you", "start": 3.70, "end": 3.88, "probability": 0.998}
      ]
    }
  ],
  "language": "en"
}
```

### Key Fields

| Field | Purpose | Use in Editing |
|-------|---------|---------------|
| `segments[].start` / `end` | Segment timestamps (seconds) | Define clip boundaries |
| `segments[].text` | Segment text | Content analysis |
| `segments[].words[]` | Word-level timestamps | Precise cut points at word boundaries |
| `segments[].avg_logprob` | Confidence score | Filter low-confidence segments |
| `segments[].no_speech_prob` | Speech detection | Identify silence/music sections |

---

## Finding Cut Points

### Natural Sentence Boundaries

Use word-level timestamps to find pauses between sentences:

```python
def find_pauses(segments, min_gap=0.5):
    """Find gaps between words longer than min_gap seconds."""
    pauses = []
    for seg in segments:
        words = seg.get("words", [])
        for i in range(1, len(words)):
            gap = words[i]["start"] - words[i-1]["end"]
            if gap >= min_gap:
                pauses.append({
                    "time": words[i]["start"],
                    "gap": gap,
                    "before": words[i-1]["word"],
                    "after": words[i]["word"]
                })
    return pauses
```

### Topic Change Detection

Look for segment boundaries where the topic shifts. Indicators:
- Phrases like "Now,", "So,", "The next thing", "Moving on"
- Long pauses (> 1.5 seconds)
- Changes in speaking rate or energy

---

## AI Analysis Prompt Template

Use this prompt to analyze a transcript and select highlight clips:

```
Analyze this transcript from a [TYPE] presentation/video.
Select the 5-7 strongest moments for a [DURATION]-minute highlight reel.

Selection criteria (in priority order):
1. **Opening hook** — The first engaging moment that draws viewers in
2. **Key statistics/data** — Memorable numbers that demonstrate expertise
3. **Quotable statements** — Concise, powerful assertions the speaker makes
4. **Audience interaction** — Questions, laughs, engagement moments
5. **Practical advice** — Actionable takeaways viewers can apply
6. **Emotional peaks** — Moments of passion, conviction, or humor
7. **Strong closing** — A call-to-action or memorable final thought

For each selected moment, provide:
- Start timestamp (seconds)
- End timestamp (seconds)
- A short label (2-4 words)
- Why this moment was selected

Target total duration: [DURATION] minutes (accounting for 0.5s transitions between clips).

Consider the narrative arc — the clips should tell a coherent story when played in sequence.

TRANSCRIPT:
[paste transcript here]
```

### Output Format for Scripts

The AI analysis should produce a clips JSON config:

```json
[
  {"start": 2, "end": 8, "label": "opening-hook"},
  {"start": 26, "end": 48, "label": "credentials"},
  {"start": 133, "end": 155, "label": "key-statistic"},
  {"start": 666, "end": 702, "label": "core-insight"},
  {"start": 1413, "end": 1442, "label": "bold-prediction"},
  {"start": 1862, "end": 1895, "label": "practical-advice"},
  {"start": 2077, "end": 2097, "label": "closing-cta"}
]
```

This JSON is consumed directly by `extract_clips.py` and `build_reel.py`.
