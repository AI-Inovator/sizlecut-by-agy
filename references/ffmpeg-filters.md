# FFmpeg Filters Reference

## Video Filters

### Scale

Resize video while preserving aspect ratio:

```bash
# Scale to 1080p with aspect ratio preservation and letterboxing
-vf "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2"

# Scale to 1080p with Lanczos (highest quality downscale)
-vf "scale=1920:1080:flags=lanczos"

# Center-crop 16:9 to 9:16 vertical (for TikTok/Reels)
-vf "crop=ih*9/16:ih,scale=1080:1920"
```

### Frame Rate

```bash
# Set output framerate
-r 23.976      # Film standard
-r 30          # Web standard
-r 60          # High motion
```

### Drawtext (Text Overlay)

```bash
-vf "drawtext=text='Title Here':fontsize=48:fontcolor=white:x=(w-text_w)/2:y=h-100:enable='between(t,0,5)'"
```

---

## xfade Transitions

The `xfade` filter creates transitions between two video clips.

### Syntax

```
[clip1][clip2]xfade=transition=TYPE:duration=SECONDS:offset=OFFSET[output]
```

### Available Transition Types

| Category | Types |
|----------|-------|
| Fade | `fade`, `fadeblack`, `fadewhite`, `fadegrays` |
| Dissolve | `dissolve`, `pixelize` |
| Wipe | `wipeleft`, `wiperight`, `wipeup`, `wipedown` |
| Slide | `slideleft`, `slideright`, `slideup`, `slidedown` |
| Smooth | `smoothleft`, `smoothright`, `smoothup`, `smoothdown` |
| Geometric | `circlecrop`, `rectcrop`, `circleopen`, `circleclose` |
| Diagonal | `diagtl`, `diagtr`, `diagbl`, `diagbr` |
| Bars | `horzopen`, `horzclose`, `vertopen`, `vertclose` |
| Slice | `hlslice`, `hrslice`, `vuslice`, `vdslice` |
| Radial | `radial`, `zoomin` |
| Distance | `distance` |

**Recommended for professional use**: `fade` (subtle), `dissolve` (cinematic), `fadeblack` (dramatic pauses).

### Cumulative Offset Formula

When chaining multiple xfade transitions, each crossfade shortens total output duration. Offsets must be calculated cumulatively:

```python
crossfade = 0.5  # seconds
cumulative = durations[0]

for i in range(1, n):
    offset = cumulative - crossfade
    # Use offset in xfade filter
    cumulative = cumulative + durations[i] - crossfade

# Final output duration = sum(durations) - (n-1) * crossfade
```

**Worked Example** (7 clips, 0.5s crossfade):
```
Durations: [6, 22, 22, 36, 29, 33, 20] = 168s total
Offsets:   [5.5, 27.0, 48.5, 84.0, 112.5, 145.0]
Final duration: 168 - 6*0.5 = 165.0s (2:45)
```

### Complete Filter Chain Example

7 clips with fade crossfade:

```
[0:v][1:v]xfade=transition=fade:duration=0.5:offset=5.5[vfade1];
[vfade1][2:v]xfade=transition=fade:duration=0.5:offset=27.0[vfade2];
[vfade2][3:v]xfade=transition=fade:duration=0.5:offset=48.5[vfade3];
[vfade3][4:v]xfade=transition=fade:duration=0.5:offset=84.0[vfade4];
[vfade4][5:v]xfade=transition=fade:duration=0.5:offset=112.5[vfade5];
[vfade5][6:v]xfade=transition=fade:duration=0.5:offset=145.0[vout]
```

---

## Audio Filters

### acrossfade

Crossfade between two audio streams:

```
[0:a][1:a]acrossfade=d=0.5:c1=tri:c2=tri[aout]
```

**Curve types**:

| Curve | Shape | Best For |
|-------|-------|----------|
| `tri` | Triangle (linear) | Most transitions |
| `qsin` | Quarter sine | Smooth, natural |
| `hsin` | Half sine | Cinematic |
| `log` | Logarithmic | Speech emphasis |
| `ipar` | Inverted parabola | Quick transitions |
| `par` | Parabola | Gradual |
| `exp` | Exponential | Dramatic |
| `squ` | Square root | Even energy |

### volume

Control audio level with static or dynamic expressions:

```bash
# Static volume
-af "volume=0.5"          # 50% volume
-af "volume=6dB"          # +6dB boost

# Dynamic volume envelope (timeline expression)
-af "volume='if(lt(t,5),0.7,if(lt(t,8),0.7-0.58*(t-5)/3,0.12))':eval=frame"
```

### afade

Simple fade in/out:

```bash
-af "afade=t=in:st=0:d=2"    # 2s fade in from start
-af "afade=t=out:st=160:d=5"  # 5s fade out starting at 160s
```

### amix

Mix multiple audio streams:

```bash
# Mix 2 inputs, keep duration of first input
-filter_complex "[0:a][1:a]amix=inputs=2:duration=first[aout]"
```

### loudnorm

EBU R128 loudness normalization:

```bash
-af "loudnorm=I=-14:LRA=11:TP=-1"  # Web standard (-14 LUFS)
-af "loudnorm=I=-16:LRA=11:TP=-1"  # Broadcast standard (-16 LUFS)
```

---

## Filter Chain Syntax

### Basics

- Filters separated by `;` in `-filter_complex`
- Stream labels in brackets: `[0:v]`, `[1:a]`, `[custom_label]`
- Multiple inputs: `[label1][label2]filtername=params[output_label]`
- Final outputs mapped with `-map "[label]"`

### Template for N clips with xfade + acrossfade

```python
video_filters = []
audio_filters = []
cumulative = durations[0]

for i in range(1, n):
    offset = cumulative - crossfade
    inv = f"[vfade{i-1}]" if i > 1 else "[0:v]"
    ina = f"[afade{i-1}]" if i > 1 else "[0:a]"
    outv = "[vout]" if i == n-1 else f"[vfade{i}]"
    outa = "[aout]" if i == n-1 else f"[afade{i}]"

    video_filters.append(f"{inv}[{i}:v]xfade=transition=fade:duration={crossfade}:offset={offset}{outv}")
    audio_filters.append(f"{ina}[{i}:a]acrossfade=d={crossfade}:c1=tri:c2=tri{outa}")

    cumulative += durations[i] - crossfade
```

---

## Encoding Quality Guide

### CRF (Constant Rate Factor)

Lower CRF = higher quality = larger file. H.264 range: 0-51.

| CRF | Quality | Use Case |
|-----|---------|----------|
| 15-18 | Visually lossless | Master copies, archival |
| 19-23 | High quality | YouTube, portfolio |
| 24-28 | Good quality | Social media, sharing |
| 29-35 | Acceptable | Previews, drafts |

### Preset (Speed vs Quality)

| Preset | Speed | Quality | Use Case |
|--------|-------|---------|----------|
| ultrafast | Fastest | Lowest | Quick previews |
| fast | Fast | Good | Draft exports |
| medium | Balanced | Very Good | **Default recommendation** |
| slow | Slow | Excellent | Final exports |
| veryslow | Slowest | Best | Archival, mastering |

### Recommended Settings

```bash
# High quality final export
-c:v libx264 -preset slow -crf 18 -pix_fmt yuv420p -movflags +faststart

# Quick preview
-c:v libx264 -preset fast -crf 28 -pix_fmt yuv420p

# Draft/proxy for editing
-c:v libx264 -preset ultrafast -crf 32 -vf scale=640:360
```
