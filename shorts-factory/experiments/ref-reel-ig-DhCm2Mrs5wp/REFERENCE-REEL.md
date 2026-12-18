# Reference reel — @codex_401 (Nikhil Manikantan), "Kaali ma ❤️"

https://www.instagram.com/reel/DhCm2Mrs5wp/ (shared as instagram.com/share/LueW8aPD6)
43.0 s · 1440×2560 · 24 fps · 1031 frames · 259,480 likes · posted 2026-12-17
Creator: Nikhil Manikantan (@codex_401, ~1.3 M followers, "Machine rendered, human felt");
his about page: Midjourney since v3 → node-based workflows → AI video generation, voice
synthesis, sound design, AI-driven episodic storytelling. A "Magnific" watermark sits on
every frame (AI upscaler). Downloaded with yt-dlp (Instagram; no JS runtime issue).
Files: reel.mp4, contact-16.jpg, motionstrip-12s.jpg, motionstrip-9s.jpg.

## What it is

**Flat 2D ink-silhouette graphic illustration — a tritone poster, animated.**
Palette: bone/cream paper, saturated black ink, vermilion/crimson. Almost no grey.
Subject: Indian myth — a Kali-like goddess (black silhouette, white almond eyes, skull
garland, white sari, bangles) vs a horned asura; a red sun disc recurs behind her.

Shot grammar (16 sampled frames): worm's-eye giant foot stomping cracked ground →
black impact frame → a hanging blood drop from a fingertip → symmetric dais with the
asura king → deep-perspective horde down a pale stairway → weapon close-up → Kali at
an altar → manifestation with red disc halo → midair lunge with curved sword → the
asura struck (red slash, black debris) → frontal Kali portrait → charge → lotus bowl
macro (shallow focus) → enthroned icon → profile clinch → final abhaya victory poster.

Technique: cream negative-space lines act as rim light and anatomy; silhouettes stay
readable at thumbnail size; red is rationed (blood drop = sun = halo = bowl liquid);
scale contrast runs from a droplet to a colossal foot to a tiny army. **No captions or
in-frame text** (just the audio track), no narration graphics.

## Measured motion

- Scene-change detection (`ffmpeg select=gt(scene,0.25)`) fires ~30+ times in 43 s,
  clustered in bursts — cut rhythm around 0.5–1.5 s per shot.
- Frame-diff (90×160 grey) inside holds alternates 0 / 10–30 between consecutive
  frames (e.g. 12–14 s: `30 29 29 84 0 10 0 15 0 13 0 10 88 1 3 1 6 0 15 …`): motion
  exists but is **stepped** — held frames between moves, roughly a 12 fps animation
  feel from a 24 fps file — consistent with AI image-to-video clips, not continuous
  24 fps character animation.
- Vision read of a 2-second strip: "changes are editorial cuts; within groups the
  cells are repeated or nearly repeated… pose/morph swaps, not continuous motion."

## Why it reads "fire"

- One palette, one silhouette language, one character design across every shot.
- Every frame is a poster: frontal symmetry, red disc halo, big negative space.
- Macro / colossal scale contrast and fast cut rhythm carry the energy, not animation.
- Detail inside the silhouettes (skulls, bangles, lotus grooves, hair tendrils, cracks)
  keeps simple shapes from feeling like clip art.

## What it says for our pipeline

- Yet another proof that the winning look here is **illustration + edit**, not 3D
  physics: flat 2D, strong constraint (tritone), recurring motif (red disc).
- The lever we don't have yet is a **style bible**: palette + ink-silhouette treatment
  + motif, applied to every prompt, plus character sheets for continuity (the creator
  himself says continuity across AI scenes is the hard part).
- Motion is cheap: ~30+ short shots + AI i2v clips (our Wan 2.2 stills→clip route is
  the equivalent) + stepped timing; no need for 3D rigs.
- Shot count: this reel is ~25–30 shot changes in 43 s; our 52 s episode is 9 shots.
