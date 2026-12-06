# Stock Music — Sourcing a Track That Makes the Reel Sizzle

A sizzle reel lives or dies on its music. The track sets the pace of the cuts, carries the energy between clips, and is the first thing a viewer feels. This reference covers finding an appropriate track online, checking its license, and handing it to the mix.

**Ownership:** sourcing, license verification and documentation are Claude's job, end to end — never the user's. Verify the license on the track page and the license terms themselves (not the search-result label), confirm it covers synchronization, trimming, commercial use and distribution on YouTube AND Instagram, and write the result into `MUSIC_LICENSE.md` in the exports folder: track, artist, library, track URL, license URL, date checked, permitted uses, and the copy-ready attribution line if one is required. Present the user only verified tracks, with their license status stated. If a track cannot be verified, reject it and find another; if a library is unreachable, try a different provider. Default to free tracks needing no account; never purchase, subscribe or create an account on the user's behalf without explicit authorization.

## What to pick

- **Instrumental.** Lyrics compete with the podcast voices. If a track has a vocal version and an instrumental version, take the instrumental.
- **High energy from second one.** A sizzle reel has no room for a slow intro. The track should already be moving in its first 2 seconds — or be trimmed to start at its first strong beat (mix_audio.py's intro envelope assumes the music starts strong).
- **Tempo matched to fast cutting.** Roughly 115–145 BPM works for punchy highlight editing; the cuts land on beats and phrase changes.
- **Long enough or loopable.** The track must cover the full reel (~2 minutes) plus the outro fade. A clean 2–3 minute track is ideal; a shorter track must loop without an audible seam.
- **One track, one mood.** Don't change tracks mid-reel. Energy shifts come from the volume envelope (full at the intro, ducked under speech, swelling at the outro), not from swapping music.

## Where to look

All of these offer royalty-free tracks usable in online video. Licenses differ per track and per site — always check the individual track's license page before downloading (see below).

| Source | Notes |
|---|---|
| Pixabay Music (pixabay.com/music) | Free, no attribution required under the Pixabay Content License; large upbeat/corporate catalog |
| YouTube Audio Library (in YouTube Studio) | Free; some tracks require attribution — the library states it per track; safe for YouTube by design |
| Uppbeat (uppbeat.io) | Free tier with attribution via a credit code; strong modern catalog |
| Free Music Archive (freemusicarchive.org) | CC-licensed tracks; check each track's exact CC flavor |
| Incompetech — Kevin MacLeod (incompetech.com) | Free with attribution (CC BY); huge catalog, filterable by mood/tempo |
| Scott Buckley (scottbuckley.com.au) | Free with attribution (CC BY); cinematic and uplifting tracks |

Search by mood and tempo words the reel needs — "upbeat corporate energy", "funky confident", "cinematic uplifting" — plus "instrumental" and the target BPM range.

## License checks (do all of these before the track touches the edit)

1. **Commercial use allowed** on both YouTube and Instagram, including monetized videos.
2. **Attribution**: does the license require a credit? If yes, note the exact credit line the license asks for.
3. **Content ID**: some "free" tracks are Content ID-registered and will claim the video anyway. Prefer sources that state the track is cleared for upload (Pixabay, YouTube Audio Library), and keep the license page URL as proof.
4. **No redistribution of the raw track**: the license covers the track *inside* the finished video, not sharing the audio file itself. Never hand the user a bare music file as a deliverable.

## Workflow

1. Shortlist 2–3 candidate tracks against the criteria above.
2. Download the best one into the project as `assets/music.<ext>` (WAV or high-bitrate MP3).
3. Save a `MUSIC-CREDIT.txt` next to it: track title, artist, source URL, license name, license page URL, and the required credit line (or "no attribution required").
4. Mix with mix_audio.py:

```bash
python scripts/mix_audio.py reel.mp4 assets/music.mp3 reel_music.mp4
```

The music bed runs to the end of the video by default (intro at full volume, ducked to ~12% under speech, fading out at the end). Pass `--bg-end` only if the music should end before the video does.

5. Put the credit line in the video's description on YouTube and in the Instagram caption when the license requires one.
