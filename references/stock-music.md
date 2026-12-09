# Music — Choosing, Verifying and Timing the Track

The music is the product. A sizzle reel with the wrong track is a failed
reel, and choosing the track is **Claude's job** — the user is never asked
to pick music, approve a track in advance, or browse candidates. Claude
judges the reel's content, chooses the tempo, energy and style itself,
proves the fit by measuring the actual audio (`scripts/analyze_music.py`),
times the track to the edit, and mixes it in. If the owner already
supplied the song, that file is the candidate. Use any style or
direction she already named when measuring it. After delivery the user
answers the structured review (SKILL.md stage 15) — and a "no" on the
music means Claude picks again itself, steered by her words and by the
named directions defined below.

## The licensing line — absolute

Music may only come from these sources:

1. **Verified free / royalty-free libraries** (catalog below) whose
   license for the exact track permits synchronization with video,
   trimming, commercial promotional use, and distribution on YouTube AND
   Instagram.
2. **AI-generated tracks** (Suno or a comparable generator) created on
   the user's own account, where the user's plan tier grants the rights
   the delivery needs (below).
3. **Platform audio libraries** (YouTube Audio Library, Instagram's
   in-app library) under the terms stated there for the exact track.
4. **A track the user supplies herself** — her file or a link to the
   authorized downloadable file she hands over.
   Use it, and record in `MUSIC_LICENSE.md` that it was user-supplied at
   her direction. Her supplying it is her decision; do not second-guess
   it, and do not extend this carve-out to anything you fetch yourself.
   Decode and measure that file. Honor any active named profile and time
   it against the edit. Record the title, file SHA-256, supply date,
   `Source: user-supplied at her direction` and `Rights: not verified`.
   A song title or a streaming link alone calls for the owner to supply
   the audio. The agent may not obtain a commercial recording elsewhere.

**Never source a commercial licensed track yourself** — not from a
streaming service, a video site, a "free download" re-upload, or anywhere
else. A track's licensing status is a property of the track: cutting it
into segments, trimming it, pitching it, or using only a short piece does
not change its status. A platform can claim, mute or block a reel that
uses an unlicensed commercial track. If no track from the permitted pool passes,
the production is BLOCKED (SKILL.md stage 7 escalation) — it is never a
reason to reach outside the pool.

For agent-sourced and generated tracks, verify the exact track page or
generation record and the license terms themselves,
not the search-result label. "Royalty-free" and "no copyright" labels
alone prove nothing. Write the evidence into `exports/MUSIC_LICENSE.md`
in the field format in `SCRIPT_REFERENCE.md`. Include the track and
license URLs, date, file SHA-256, permitted uses, credit line if required,
monetization, restrictions and Content ID conditions. For a generation,
include the account tier, prompt and service and identify the output.

## AI-generated music (Suno and comparable generators)

When the user has a Suno account (or a comparable generator such as
Udio), generating the track to spec is a first-class source — often the
best one, because the track can be made to the reel instead of found near
it:

- Generate to a written spec derived from the reel: style and mood named
  from the transcripts, a target BPM inside the applicable profile, an energy
  arc that builds to a peak where the reel's peak clips sit, strictly
  instrumental, and a duration at least the finished reel length plus
  handles for the timing offset.
- Generate two or three variants and measure all of them with
  analyze_music.py exactly like library candidates. A generated track
  that measures wrong is rejected like any other.
- **Rights follow the plan tier.** Suno's free tier is non-commercial
  only: a free-tier generation is NOT cleared for a monetized or
  promotional YouTube/Instagram post and must not be mixed into a
  deliverable. Paid tiers (e.g. Suno Pro/Premier) grant commercial use of
  outputs. Check the current terms at generation time, and record in
  `MUSIC_LICENSE.md`: the service, the account tier, the generation
  prompt, the date, and the rights the tier grants.
- Operate the generation only through access the user has authorized
  (her signed-in session or an API key she provided). If you cannot
  operate it, hand her the one finished prompt to paste — a single
  plain-English action — and continue when the file is back. Never create
  an account, start a trial or accept terms on her behalf.
- **Generation means her own track, made for this reel.** Downloading
  other creators' tracks from Suno's public library is not a source —
  those tracks are not cleared for her use, whatever the site lets you
  download. The only Suno tracks in the pool are ones generated on her
  account for this production.
- If she has no Suno account, the free library pool above is the
  fallback, and the delivery may carry one plain line: a Suno account is
  the upgrade that unlocks music generated to spec for each reel. Say it
  once, as information — never as a sales push, and never as a condition
  for finishing the current reel.

## The catalog — verified free / royalty-free libraries

The source release dates the catalog access notes below to December
2026. Verify availability and the exact terms for the track and both
destinations at selection time. These notes are discovery leads.

| Source | Access (verified) | License essentials |
|---|---|---|
| **Mixkit** — mixkit.co/free-stock-music/ | Track pages carry direct MP3s at `assets.mixkit.co/music/<id>/<id>.mp3`; plain download, **no account** (verified by download) | Mixkit License: free, no attribution required, commercial video use allowed. No redistribution of the standalone track |
| **Pixabay Music** — pixabay.com/music/ | No-account MP3 download (independently confirmed Oct 2026). The site bot-walls some automated fetchers (HTTP 403): if a fetch is refused, do not fight the wall — use another source | Pixabay Content License: free commercial use, no attribution. Some tracks are Content ID-registered (shield icon) — prefer unshielded tracks; if one is used, keep the license certificate as evidence |
| **Free Music Archive** — freemusicarchive.org | Browse track pages; downloads served from files.freemusicarchive.org, no account | Per-track Creative Commons. **CC0 and CC BY are the safe flavors. Reject CC BY-NC (non-commercial) and any ND variant outright**; avoid BY-SA (share-alike can attach to the video) unless nothing else fits and it is flagged in MUSIC_LICENSE.md |
| **Incompetech (Kevin MacLeod)** — incompetech.com | Catalog searchable by tempo, mood and genre; MP3s under `incompetech.com/music/royalty-free/mp3-royaltyfree/`. Site verified live (some networks time out on it — retry once, then move on) | CC BY 4.0: free with attribution — the exact credit line Incompetech specifies must go in MUSIC_LICENSE.md and the video description |
| **Scott Buckley** — scottbuckley.com.au/library/ | Downloads from the track pages, no account (verified live) | CC BY 4.0 with attribution. Cinematic and uplifting catalog |
| **Audionautix (Jason Shaw)** — audionautix.com | Direct MP3s at `audionautix.com/Music/<Title>.mp3`, no account (verified by download) | CC BY 4.0 with attribution |
| **ccMixter** — ccmixter.org | Track pages and an API (`ccmixter.org/api/query`) for search | Per-track Creative Commons — same flavor rules as Free Music Archive: reject NC and ND |
| **Bensound** — bensound.com | Site verified live; downloads happen on the track page and may ask for a free account — an account prompt is a user decision (stage 7 escalation C), never something to do silently | Free tracks under Bensound's license **with attribution**; credit line in MUSIC_LICENSE.md |
| **Uppbeat** — uppbeat.io | Free tier requires a free account and gives an attribution credit code per track — account-required (escalation C) | Free tier: attribution via their credit code, required in the description |
| **YouTube Audio Library** — YouTube Studio → Audio library | Use the owner’s signed-in Studio session. If she downloads a track the agent picked, verify it as agent-sourced. If she supplies her own choice at her direction, use the owner-supplied record | Per-track terms shown in the library, including attribution flags. Cleared for YouTube by design; check the stated terms before relying on it for Instagram |
| **Silverman Sound Studios** — silvermansound.com | Direct MP3s under `silvermansound.com/wp-content/uploads/` linked from the free-music pages, no account (**verified by download** — a 320 kbps MP3 pulled Dec 2026) | Creative Commons with a credit line ("use any track straight away with a credit line"); a Pro Licence exists for no-credit use. Credit line in MUSIC_LICENSE.md |
| **StreamBeats (Harris Heller)** — streambeats.com | Site verified live; 1,500+ tracks across 11+ genres, downloads offered free from the genre pages | Site's own terms, read Dec 2026: free download, DMCA-safe, **no attribution required**, perpetual license, monetization allowed. Built for streamers/creators — strong electronic, lo-fi and rock catalog |
| **NCS (NoCopyrightSounds)** — ncs.io | Site and usage policy verified live; per-track free downloads from the track pages | Usage policy (read Dec 2026): free for independent creators in their own videos and streams, monetization allowed, **credit required** in their specified format. Brand/commercial-campaign use can fall outside the free policy — check the policy against the exact use before mixing. The dance/electronic catalog is the first stop for the "more upbeat / dance" direction |
| **TeknoAXE** — teknoaxe.com | Site verified live; per-track MP3 downloads from track pages. The homepage's direct-download endpoint errored on a test file from this machine (Dec 2026) — use the track-page download and confirm the file decodes | CC BY 4.0 with attribution, per the site's published terms — verify per track. Huge electronic / rock / cinematic catalog, much of it high-energy |
| **Purple Planet Music** — purple-planet.com | Site verified live; downloads from track pages (MP3/WAV). The licensing page is script-driven and could not be read from this machine (Dec 2026) — read the exact terms on the track page in-session before use | Free downloads with attribution under their licensing terms (paid licenses remove the credit requirement). Verify the current terms per track — see the caveat in the Access column |
| **Free Stock Music** — free-stock-music.com | Site verified live; downloads from track pages | Per-track licenses, many CC flavors — apply the same flavor rules as Free Music Archive (reject NC and ND) and record the exact license per track |
| **Loyalty Freak Music** — loyaltyfreakmusic.com | Site verified live; homepage states the catalog is under Creative Commons licenses with free MP3 downloads on the site (other formats via Bandcamp) | Per-track Creative Commons — same flavor rules (reject NC and ND). Quirky, warm, acoustic/electronic catalog |
| **Serpent Sound Studios (Alexander Nakarada)** — serpentsoundstudios.com | Site verified live; downloads from track pages | CC BY 4.0 with attribution per his published terms — verify per track. Large cinematic / folk / world catalog |
| **Open Music Archive** — openmusicarchive.org | Site verified live; the archive's own statement: out-of-copyright recordings, digitised and distributed freely, searchable and downloadable | Public-domain / out-of-copyright recordings — vintage classical, jazz and folk. A period flavor source, rarely sizzle energy; still measure before use |
| **White Bat Audio (Karl Casey)** — whitebataudio.com | Site verified live; the site is store-first (paid royalty-free packs) with free tracks distributed via his Bandcamp (name-your-price). A free-track download was **not** test-confirmed from this machine (Dec 2026) — confirm the file and its stated terms in-session | Royalty-free per the terms stated with each track/pack. Synthwave, dark synth and horror catalog — the first stop for a dark/electronic tone |

**Not verified from this machine (Dec 2026) — do not treat as verified
sources until checked in a live session:** **Chosic** (chosic.com) and
**Musopen** (musopen.org) both answered automated fetches with HTTP 403
bot walls; **Icons8 Fugue** (icons8.com/music) timed out repeatedly;
**SoundHelix** (soundhelix.com) returned HTTP 500 repeatedly. Any of
them may work fine from the user's own browser session — verify the
site, the download and the license there before relying on one, and
record it as verified only from that check.

**Dead ends — do not use:** **FreePD** (freepd.com) permanently closed
in 2025 after 17 years (the domain now shows a closure notice).
**twinmusicom.org** now redirects to an unrelated site — the Twin
Musicom catalog has moved; do not download from that domain.

Search strategy: query by the reel's named tone plus tempo and
"instrumental" (e.g. "funky confident 120 bpm instrumental"), filter to
the target duration, and gather candidates across **at least two**
sources before measuring. A wide pool is the point: the v2.1 failure was
a narrow pool and an unmeasured pick.

## Where to look, by genre and tempo

Start the search where the tone lives; measure everything anyway.

| The reel wants | Tempo zone | Look first at |
|---|---|---|
| Funk, soul, groove under banter | 95–125 BPM | ccMixter, Bensound, Loyalty Freak Music, Free Music Archive |
| Upbeat pop / rock energy | 115–150 BPM | Mixkit, TeknoAXE, StreamBeats, Silverman Sound |
| Dance / electronic drive | 118–150 BPM | NCS, StreamBeats, TeknoAXE, Free Stock Music |
| Cinematic, orchestral, emotional | 85–130 BPM | Scott Buckley, Serpent Sound Studios, Purple Planet, Audionautix |
| Warm acoustic / folk | 85–120 BPM | Loyalty Freak Music, Free Stock Music, Serpent Sound Studios, Chosic (unverified — see above) |
| Corporate-safe motivational | 105–135 BPM | Mixkit, Uppbeat, Silverman Sound, Incompetech |
| Jazz / lounge / vintage | 80–120 BPM | Free Music Archive, Open Music Archive, Incompetech |
| Classical / period | any (rarely sizzle) | Open Music Archive, Musopen (unverified — see above), Scott Buckley |
| Dark synth / synthwave | 95–140 BPM | White Bat Audio, TeknoAXE, StreamBeats |

## Named directions — what her words mean in numbers

At intake or in the post-delivery review (SKILL.md stage 15), the user
can steer the music with a named direction. Each direction below is a binding
adjustment to the selection criteria for that re-pick — it replaces the
default sizzle band where they differ — and the measured numbers are
still the evidence. Record the direction, verbatim alongside her words,
in `music_preferences` (in its `directions` list) and in
`MUSIC_STATUS.json`.

| Direction (say it in these words) | Tempo (measured) | Energy profile | Notes |
|---|---|---|---|
| **More upbeat / dance** | 118–150 BPM | Loudest-minute RMS ≥ −18 dBFS; onset density ≥ 1.5/s; a driving, four-on-the-floor or insistent groove | The dance direction. Look first at NCS, StreamBeats, TeknoAXE. Still instrumental under dialogue — no vocal hooks |
| **More energy / bigger** | 125–160 BPM | RMS ≥ −16 dBFS; dynamics spread ≥ 2.5 dB; peak must land on the reel's peak segment | Bigger, not just faster: reject anything that measures flat |
| **Calmer / lighter** | 85–115 BPM | RMS between −24 and −18 dBFS; onset density 0.6–1.2/s | A deliberate step down from the sizzle band — her direction outranks the default band; record the deviation |
| **More cinematic** | 90–130 BPM | Dynamics spread ≥ 3 dB; crest up to 24 dB allowed | Orchestral sources first (Scott Buckley, Serpent Sound, Purple Planet) |
| **Funkier / groovier** | 95–125 BPM | Onset density ≥ 1.2/s; groove over bombast | ccMixter, Bensound, Loyalty Freak first |
| **More modern / electronic** | 110–140 BPM | Synth-led; onset density ≥ 1.2/s | StreamBeats, TeknoAXE, NCS first |
| **More classic / organic** | 85–120 BPM | Acoustic or orchestral instruments; no synth-led tracks | Serpent Sound, Open Music Archive, Scott Buckley first |

Her free-form words always apply alongside a direction — "more upbeat
but warmer" means the dance band above, chosen from the warm end of it.
A direction never widens the pool: the licensing line above is absolute
whatever direction she names.

## Styles — the list she picks from, and what each name means in numbers

She can also steer by **style** at intake or in the review. Offer the
list in plain words — dance, hip hop,
electronic, electro, cinematic, rock, pop, country, funk, jazz,
ambient, acoustic, soul, classical — and let her name one or more. The style is a direction,
and Claude measures the supplied file or picks a track within the
style. Each style below is a concrete
measured profile; apply it as binding criteria for the pick, the same
way a named direction binds. Record chosen styles in
`music_preferences` (its `styles` list) and in `MUSIC_STATUS.json`.

| Style | Tempo (measured) | Energy profile | Look first at |
|---|---|---|---|
| **Dance** | 118–150 BPM | RMS ≥ −18 dBFS; onset density ≥ 1.5/s; four-on-the-floor or insistent groove | NCS, StreamBeats, TeknoAXE |
| **Hip hop** | 80–115 BPM (trap may measure ~65–75 half-time or ~130–150 double-time — judge the groove, not just the number) | RMS ≥ −20 dBFS; onset density ≥ 1.0/s; beat-forward, head-nod pulse | ccMixter, Free Music Archive, StreamBeats |
| **Electronic** | 110–140 BPM | RMS ≥ −19 dBFS; onset density ≥ 1.2/s; synth-led | StreamBeats, TeknoAXE, NCS, Free Stock Music |
| **Electro** | 120–140 BPM | RMS ≥ −18 dBFS; onset density ≥ 1.4/s; electro-funk / electro-house drive, synth-bass led | NCS, TeknoAXE, StreamBeats |
| **Cinematic** | 85–130 BPM | Dynamics spread ≥ 3 dB; crest up to 24 dB; a build and a peak the plan can place | Scott Buckley, Serpent Sound Studios, Purple Planet, Audionautix |
| **Rock** | 110–160 BPM | RMS ≥ −17 dBFS; onset density ≥ 1.3/s; live drums/guitars or driving synth-rock | TeknoAXE, Mixkit, StreamBeats |
| **Pop** | 100–135 BPM | RMS ≥ −19 dBFS; onset density ≥ 1.1/s; bright, immediate hook energy — instrumental only | Mixkit, Uppbeat, Silverman Sound |
| **Country** | 90–130 BPM | RMS ≥ −20 dBFS; onset density ≥ 1.0/s; real guitars and fiddle, instrumental only | Mixkit, Free Stock Music, Audionautix |
| **Funk** | 95–125 BPM | RMS ≥ −20 dBFS; onset density ≥ 1.2/s; groove over bombast | ccMixter, Bensound, Loyalty Freak Music |
| **Jazz** | 80–140 BPM | RMS ≥ −22 dBFS; onset density 0.7–1.3/s (swing reads lower — do not fail a track on onsets alone); dynamics spread ≥ 2 dB | Free Music Archive, Incompetech, Open Music Archive |
| **Ambient** | 60–100 BPM | RMS −26 to −20 dBFS; onset density 0.2–0.8/s; **must still have movement, an energy arc and a placeable peak** | Incompetech, Free Music Archive, Scott Buckley |
| **Acoustic** | 85–125 BPM | RMS ≥ −22 dBFS; onset density 0.7–1.3/s; real instruments, no synth lead | Loyalty Freak Music, Free Stock Music, Serpent Sound Studios |
| **Soul / R&B** | 85–115 BPM | RMS ≥ −21 dBFS; onset density ≥ 0.9/s; warm, vocal-free groove | ccMixter, Bensound, Free Music Archive |
| **Classical** | 70–140 BPM | Wide dynamics expected (spread ≥ 3 dB); a recognizable peak passage | Open Music Archive, Serpent Sound Studios, Scott Buckley |

RMS in the tables is the loudest contiguous minute's RMS (whole track
when shorter). Dynamics spread is the population standard deviation of
two-second RMS levels in dB. Crest is peak level minus overall RMS, in
dB. A passing numerical profile still needs the listening judgment in
its row. The operator records whether the track has lyrics, the stated
groove or instrumentation, a clean loop when needed and a peak that
works on this edit.

Two standing cautions:

- **Ambient is her call, not a loophole.** The selection criteria below
  exclude ambient and drone tracks for a sizzle brief by default. If
  she names ambient as her style, her choice outranks that exclusion —
  record it as her decision — but it does not outrank measurement: a
  flat, pulseless drone still fails, because there is no arc to time
  and no peak to place. Pick the most alive track the style offers.
- **A style never widens the pool either.** Every style is served from
  the same licensed sources above; a style name is not a reason to
  fetch a commercial track, whatever genre she names.

## Selection criteria — applied by measurement, not by tags

Before searching, the reel's tone and energy are named in
`project_state.json` (stage 4, from the transcripts) and the user's
recorded `music_preferences` are read. Her stated preferences outrank
every default below.

A candidate survives only if ALL of these hold, measured by
`analyze_music.py` where a measurement exists:

- **Content match.** The style fits the named tone (e.g. warm expert
  banter wants funk, soul or modern groove — not corporate synth, not
  cinematic trailer bombast). This is a judgment Claude makes and stands
  behind; "close enough" is a rejection reason, not a pass.
- **Instrumental.** No lyrics anywhere under dialogue. If a track has an
  instrumental version, only that version is a candidate.
- **Tempo.** Measured 100–160 BPM for a sizzle reel (target 110–150).
  Library BPM tags are not evidence; the measured value decides.
- **Energy.** Loudest-minute RMS at or above −21 dBFS and onset density
  at or above 1.0 per second, measured over the section that would
  actually be used.
- **Dynamics.** Per-2s loudness spread at least 1.5 dB and crest factor
  between 4 and 20 dB — alive, not a flat drone and not a squashed wall.
  (This is the analyzer's `sizzle` verdict: all four must pass.)
- **Length and timing slack.** Duration at least the finished reel
  length, or cleanly loopable — and prefer at least ~20 s of slack, so
  the timing plan (stage 12) can place the track's peak on the reel's
  peak segment. A track whose peak cannot reach the reel's peak is a
  weaker pick even if everything else passes.
- **Strong start.** The track is already moving at the chosen start
  point, or reaches a strong beat within ~2 s of it
  (`first_strong_beat_s` in the analysis).

**Hard exclusions** (reject on sight, whatever the measurements):
ambient, drone or pads-only tracks (unless she has named ambient as
her style in the review — see the Styles section; a flat, pulseless
drone fails even then); corporate ukulele / handclap
clichés; holiday or novelty tracks unless the content is holiday;
lo-fi or chillhop unless the content is calm; anything tagged
meditation, sleep, spa or relaxation for a sizzle brief; tracks whose
hook is a vocal.

For agent-sourced and generated tracks, also reject CC licenses with NC
or ND terms and any track whose permissions cannot be verified for both
platforms. For a track supplied at the owner’s direction, record
`Rights: not verified`. Its technical, timing and active profile checks
still apply.

## How the pick is made (stage 7, in brief)

1. Read the named tone and `music_preferences` from the project state.
2. For a search, gather roughly 8–12 candidates across at least two
   catalog sources or generate 2–3 variants to spec. For an
   owner-supplied song, start with her one file.
3. Run `analyze_music.py analyze` and save the analysis. Check the
   default sizzle criteria for a sourced or generated selection, or
   apply the owner's active named profiles. A supplied file always
   requires technical analysis and must meet any active profile. Record
   rejections with their actual reasons in `MUSIC_STATUS.json`.
4. Select for fit, energy arc and peak placement against this edit.
   Write `exports/MUSIC_LICENSE.md` for the chosen file before mixing.
   Use the owner-supplied record for her song. For a sourced or generated
   track, inspect the rights and document the actual terms.
5. One track is chosen. No shortlist is presented and no approval is
   sought — the user's input channel is the post-delivery review
   (stage 15), and her feedback — a named direction, a named style,
   her own words, or any combination — is recorded in
   `music_preferences` so the next reel starts from her taste. On a
   re-pick, apply the named direction's band and the named style's
   profile from the tables above as binding criteria.
