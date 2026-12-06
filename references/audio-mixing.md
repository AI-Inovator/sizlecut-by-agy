# Audio Mixing Reference

## Volume Envelope Pattern

The most common audio mixing pattern for video: background music plays at full volume during an intro, fades down when speech begins, stays soft underneath, then fades out.

### Envelope Stages

```
Volume
  |
1.0|████|
   |    |\
0.7|    | \
   |    |  \
0.12|   |   ████████████████████\
   |    |                        \
0.0|    |                         ███████████████
   +----+----+----+----+----+----+----+----+----→ Time
   0    5    8              25   30         165s
   |Full |Fade|  Soft Background  |Out| Speech Only
```

### FFmpeg Volume Expression

```bash
# Volume envelope: full 0-5s, fade 5-8s, soft 8-25s, fade out 25-30s
volume='if(lt(t,5),0.7,if(lt(t,8),0.7-0.58*(t-5)/3,if(lt(t,25),0.12,if(lt(t,30),0.12*(1-(t-25)/5),0))))':eval=frame
```

**Expression breakdown**:
- `if(lt(t,5), 0.7, ...)` — Before 5s: volume = 0.7 (70%)
- `0.7-0.58*(t-5)/3` — Between 5-8s: linear fade from 0.7 to 0.12
- `0.12` — Between 8-25s: soft background at 12%
- `0.12*(1-(t-25)/5)` — Between 25-30s: fade from 0.12 to 0
- `0` — After 30s: silence

### Configurable Parameters

| Parameter | Default | Description |
|-----------|---------|-------------|
| `intro_volume` | 0.7 | Music volume during intro (0.0-1.0) |
| `intro_duration` | 5s | How long music plays at full volume |
| `fade_duration` | 3s | How long the fade-down takes |
| `bg_volume` | 0.12 | Music volume during speech |
| `bg_end` | 25s | When background music starts fading out |
| `outro_fade` | 5s | Duration of final fade-out |

---

## Complete Music Overlay Command

```bash
ffmpeg -y \
  -i video.mp4 \
  -i music.wav \
  -filter_complex "
    [0:a]volume=1.8[speech];
    [1:a]atrim=0:30,asetpts=PTS-STARTPTS,
         volume='if(lt(t,5),0.7,if(lt(t,8),0.7-0.58*(t-5)/3,if(lt(t,25),0.12,if(lt(t,30),0.12*(1-(t-25)/5),0))))':eval=frame,
         aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,
         apad=whole_dur=165.1[music];
    [speech][music]amix=inputs=2:duration=first[aout]
  " \
  -map 0:v -map "[aout]" \
  -c:v copy -c:a aac -b:a 192k \
  -movflags +faststart \
  output.mp4
```

### Filter Chain Explained

| Filter | Purpose |
|--------|---------|
| `volume=1.8` on speech | Boost speech to compensate for amix normalization (amix divides by number of inputs) |
| `atrim=0:30` | Use only first 30 seconds of music |
| `asetpts=PTS-STARTPTS` | Reset timestamps after trimming |
| `volume=EXPR:eval=frame` | Apply volume envelope to music |
| `aformat=...` | Match sample format/rate/channels to speech track |
| `apad=whole_dur=165.1` | Pad music with silence to match video duration |
| `amix=inputs=2:duration=first` | Mix speech + music, keep duration of video |
| `-c:v copy` | Copy video stream without re-encoding (fast) |

---

## Loudness Standards

### Target Levels by Platform

| Platform | Integrated LUFS | True Peak (dBTP) | LRA (LU) |
|----------|----------------|-------------------|-----------|
| YouTube | -14 | -1.0 | 7-15 |
| Spotify | -14 | -1.0 | — |
| Apple Podcasts | -16 | -1.0 | — |
| Broadcast (EBU R128) | -23 | -1.0 | ≤15 |
| Netflix | -27 (dialogue) | -2.0 | — |

### Normalization Command

```bash
# Two-pass loudness normalization (most accurate)

# Pass 1: Measure current loudness
ffmpeg -i input.mp4 -af loudnorm=I=-14:LRA=11:TP=-1:print_format=json -f null - 2>&1 | grep -A 20 "output"

# Pass 2: Apply measured values
ffmpeg -i input.mp4 -af "loudnorm=I=-14:LRA=11:TP=-1:measured_I=-18.5:measured_LRA=8.2:measured_TP=-0.5:measured_thresh=-28.5:offset=0.5:linear=true" output.mp4

# Single-pass (good enough for most cases)
ffmpeg -i input.mp4 -af "loudnorm=I=-14:LRA=11:TP=-1" output.mp4
```

---

## Audio Crossfade Curves

When using `acrossfade`, the curve type controls the blend shape:

```
Triangle (tri)          Quarter Sine (qsin)     Logarithmic (log)
  /\                      /‾‾                     /‾‾‾‾
 /  \                    /                       /
/    \                  /                      /
      Linear blend      Smooth, natural       Emphasizes start
```

| Curve | Character | Best For |
|-------|-----------|----------|
| `tri` | Linear, predictable | Default for most transitions |
| `qsin` | Smooth, natural | Speech crossfades |
| `hsin` | Even smoother | Cinematic transitions |
| `log` | Front-weighted | Quick transition effect |
| `exp` | Back-weighted | Dramatic reveals |
| `squ` | Even energy | Music transitions |

**Recommendation**: Use `tri` (triangle) for most transitions. Use `qsin` for speech-heavy content.

---

## Speech-Music Ducking

Automatic volume reduction of music when speech is present:

### Simple Approach (Manual Envelope)

Define volume changes at known speech timestamps:
```bash
volume='if(between(t,0,5),1.0,if(between(t,5,8),lerp(1.0,0.15,(t-5)/3),0.15))':eval=frame
```

### Advanced Approach (Sidechain Compression)

FFmpeg's `sidechaincompress` automatically ducks music when speech is detected:

```bash
ffmpeg -i video_with_speech.mp4 -i music.mp3 \
  -filter_complex "
    [1:a]volume=0.5[music_adj];
    [0:a][music_adj]sidechaincompress=threshold=0.02:ratio=6:attack=200:release=1000:level_sc=1[aout]
  " \
  -map 0:v -map "[aout]" -c:v copy -c:a aac output.mp4
```

| Parameter | Value | Effect |
|-----------|-------|--------|
| `threshold` | 0.02 | How loud speech must be to trigger ducking |
| `ratio` | 6 | How much to reduce music (6:1 compression) |
| `attack` | 200ms | How fast music ducks when speech starts |
| `release` | 1000ms | How fast music returns when speech stops |

---

## Downloading Music

### From YouTube (yt-dlp)

```bash
# Install
brew install yt-dlp  # macOS
# or: pip install yt-dlp

# Download audio only as WAV
yt-dlp -x --audio-format wav --audio-quality 0 -o "music.%(ext)s" "https://youtube.com/watch?v=VIDEO_ID"

# Check song info first
yt-dlp --print "%(title)s - %(artist)s - %(duration)s seconds" "URL"
```

### Resampling to Match Video

Ensure music matches the video's audio sample rate:
```bash
ffmpeg -i music.wav -ar 48000 -ac 2 music_48k.wav
```

---

## Common Audio Issues

### Clipping Detection

```bash
ffmpeg -i input.mp4 -af "astats=metadata=1:reset=1" -f null - 2>&1 | grep "Peak level"
# Values above 0 dBFS indicate clipping
```

### DC Offset Removal

```bash
ffmpeg -i input.mp4 -af "dcshift=0" output.mp4
```

### Noise Reduction

```bash
# Light noise reduction
ffmpeg -i input.mp4 -af "anlmdn=s=0.001" output.mp4

# Stronger noise reduction (may affect speech quality)
ffmpeg -i input.mp4 -af "anlmdn=s=0.01" output.mp4
```

### Volume Normalization (Peak)

```bash
# Detect peak volume
ffmpeg -i input.mp4 -af "volumedetect" -f null - 2>&1 | grep max_volume

# Normalize to peak = 0dB
ffmpeg -i input.mp4 -af "volume=3.5dB" output.mp4  # adjust based on detected max
```
