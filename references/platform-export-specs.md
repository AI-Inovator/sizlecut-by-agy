# Platform Export Specifications

Complete FFmpeg export commands for each major platform.

---

## YouTube

### 4K Upload

```bash
ffmpeg -i input.mp4 \
  -c:v libx264 -preset slow -crf 18 \
  -pix_fmt yuv420p \
  -c:a aac -b:a 192k -ar 48000 \
  -movflags +faststart \
  youtube_4k.mp4
```

### 1080p Upload

```bash
ffmpeg -i input.mp4 \
  -vf "scale=1920:1080:flags=lanczos" \
  -c:v libx264 -preset slow -crf 20 \
  -pix_fmt yuv420p \
  -c:a aac -b:a 192k -ar 48000 \
  -movflags +faststart \
  youtube_1080p.mp4
```

### Specs

| Property | Value |
|----------|-------|
| Max resolution | 8K (7680x4320) |
| Aspect ratio | 16:9 (preferred), others auto-letterboxed |
| Max duration | 12 hours (verified accounts) |
| Max file size | 256 GB |
| Codec | H.264 (recommended), H.265, VP9, AV1 |
| Audio | AAC-LC, stereo, 48kHz, 384kbps max |
| Frame rate | Match source (24, 25, 30, 48, 50, 60) |

### YouTube Chapters

Add chapter markers via video description:
```
0:00 Introduction
0:26 About the Speaker
2:13 The $20 Trillion Opportunity
```

---

## LinkedIn

### Standard Post Video

```bash
ffmpeg -i input.mp4 \
  -vf "scale=1920:1080:flags=lanczos" \
  -c:v libx264 -preset medium -crf 22 \
  -profile:v main -level 4.0 \
  -pix_fmt yuv420p \
  -c:a aac -b:a 128k -ar 44100 \
  -movflags +faststart \
  linkedin.mp4
```

### Square Format (Better Feed Engagement)

```bash
ffmpeg -i input.mp4 \
  -vf "scale=1080:1080:force_original_aspect_ratio=decrease,pad=1080:1080:(ow-iw)/2:(oh-ih)/2:black" \
  -c:v libx264 -preset medium -crf 22 \
  -pix_fmt yuv420p \
  -c:a aac -b:a 128k \
  -movflags +faststart \
  linkedin_square.mp4
```

### Specs

| Property | Value |
|----------|-------|
| Max resolution | 4096x2304 |
| Aspect ratio | 1:2.4 to 2.4:1 (1:1 square recommended for feed) |
| Max duration | 10 minutes (pages), 15 minutes (personal) |
| Max file size | 5 GB |
| Codec | H.264 |
| Audio | AAC, stereo |
| Captions | SRT upload supported (strongly recommended) |

### Generate SRT Captions from Transcript

```python
def transcript_to_srt(transcript_json, output_path):
    """Convert Whisper JSON to SRT subtitle file."""
    with open(transcript_json) as f:
        data = json.load(f)

    with open(output_path, "w") as f:
        for i, seg in enumerate(data["segments"], 1):
            start = format_srt_time(seg["start"])
            end = format_srt_time(seg["end"])
            f.write(f"{i}\n{start} --> {end}\n{seg['text'].strip()}\n\n")

def format_srt_time(seconds):
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    ms = int((seconds % 1) * 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
```

---

## TikTok

### Vertical Video (9:16)

```bash
# Center-crop from 16:9 source to vertical
ffmpeg -i input.mp4 \
  -vf "crop=ih*9/16:ih,scale=1080:1920:flags=lanczos" \
  -c:v libx264 -preset medium -crf 22 \
  -pix_fmt yuv420p \
  -c:a aac -b:a 128k -ar 44100 \
  -movflags +faststart \
  -t 180 \
  tiktok.mp4
```

### Letterboxed Vertical (Preserve Full Frame)

```bash
ffmpeg -i input.mp4 \
  -vf "scale=1080:-2,pad=1080:1920:(ow-iw)/2:(oh-ih)/2:black" \
  -c:v libx264 -preset medium -crf 22 \
  -pix_fmt yuv420p \
  -c:a aac -b:a 128k \
  -movflags +faststart \
  tiktok_letterbox.mp4
```

### Specs

| Property | Value |
|----------|-------|
| Resolution | 1080x1920 (9:16 vertical) |
| Aspect ratio | 9:16 |
| Max duration | 10 minutes |
| Max file size | 287 MB (mobile), 2 GB (web) |
| Codec | H.264 |
| Frame rate | 30fps or 60fps |

### Safe Zones

```
+-------------------+
|  ← Profile info   |  Top 150px: username, avatar
|                    |
|                    |
|    SAFE AREA       |  Center: main content
|                    |
|                    |
|  ← Buttons/text   |  Bottom 200px: like, comment, share
+-------------------+
```

Avoid placing critical visual elements in top 150px or bottom 200px.

---

## Instagram Reels

### Vertical Reel

```bash
ffmpeg -i input.mp4 \
  -vf "crop=ih*9/16:ih,scale=1080:1920:flags=lanczos" \
  -c:v libx264 -preset medium -crf 22 \
  -pix_fmt yuv420p \
  -c:a aac -b:a 128k -ar 44100 \
  -movflags +faststart \
  -t 90 \
  instagram_reel.mp4
```

### Specs

| Property | Value |
|----------|-------|
| Resolution | 1080x1920 (9:16) |
| Max duration | 90 seconds |
| Max file size | 4 GB |
| Codec | H.264 |
| Cover frame | Extracted automatically or uploaded separately |

### Extract Cover Frame

```bash
ffmpeg -ss 1 -i instagram_reel.mp4 -vframes 1 -q:v 2 cover.jpg
```

---

## Instagram Feed

### Square Video

```bash
ffmpeg -i input.mp4 \
  -vf "scale=1080:1080:force_original_aspect_ratio=decrease,pad=1080:1080:(ow-iw)/2:(oh-ih)/2:black" \
  -c:v libx264 -preset medium -crf 22 \
  -pix_fmt yuv420p \
  -c:a aac -b:a 128k \
  -movflags +faststart \
  -t 60 \
  instagram_feed.mp4
```

### Specs

| Property | Value |
|----------|-------|
| Resolution | 1080x1080 (1:1 square) or 1080x1350 (4:5 portrait) |
| Max duration | 60 seconds |
| Codec | H.264 |
| Note | Videos autoplay muted in feed — captions critical |

---

## Twitter / X

### Standard Video

```bash
ffmpeg -i input.mp4 \
  -vf "scale=1920:1080:flags=lanczos" \
  -c:v libx264 -preset medium -crf 23 \
  -profile:v baseline -level 3.1 \
  -pix_fmt yuv420p \
  -c:a aac -b:a 128k -ar 44100 \
  -movflags +faststart \
  -t 140 \
  -fs 512M \
  twitter.mp4
```

### Specs

| Property | Value |
|----------|-------|
| Max resolution | 1920x1200 |
| Aspect ratio | 16:9 or 1:1 |
| Max duration | 2 min 20 sec (140 seconds) |
| Max file size | 512 MB |
| Codec | H.264 Baseline Profile |
| Audio | AAC mono or stereo |

---

## Thumbnail Extraction

Generate a thumbnail from any video at a specific timestamp:

```bash
# Extract single frame as JPEG
ffmpeg -ss 30 -i input.mp4 -vframes 1 -q:v 2 thumbnail.jpg

# Extract single frame as PNG (lossless)
ffmpeg -ss 30 -i input.mp4 -vframes 1 thumbnail.png

# Extract at original 4K resolution
ffmpeg -ss 30 -i input_4k.mp4 -vframes 1 -q:v 1 thumbnail_4k.jpg

# Extract and resize for YouTube (1280x720)
ffmpeg -ss 30 -i input.mp4 -vframes 1 -vf "scale=1280:720" -q:v 2 youtube_thumb.jpg
```
