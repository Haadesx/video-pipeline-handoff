# Overnight build — 2026-12-17 (owner asleep; target: production-quality video pipeline)

**Owner's brief (03:05):** "By the time tomorrow I wake up, I need a production pipeline for videos to be
on par with big YouTubers or have the ability to create high-quality YouTube Shorts and videos. It
should be as if an experienced video editor and an animator, or to run their own YouTube channel.
The production quality needs to be up there, including animations, VFX, graphics, and everything
included."

**What exists at the start of the night**
- `docs/ANIMATION-STANDARDS.md` + `docs/research/animation-{A,B,C,D}*.md` — the sourced rulebook
  (Disney/Williams, M3/Apple/Carbon/NN-g, givemotion/showtime pacing, hand anatomy + appeal).
- `experiments/remotion-proof/` — Remotion 4.0.548 pilot, 1 hero shot, 0.085 s/frame, but a
  "sausage" finger (owner rejected it).
- shorts-factory v1 films: flat SVG + GSAP stage (owner rejected animation).
- Voice: Qwen3-TTS Vivian (owner picked). Script/research is good per owner.

**Night goal (in order, each stage has an artifact + a check; a failed stage stops the night)**
1. R1 — rescue copy of the deleted `fresh-1301` text files → `vf-astra-20261212-2038/fresh-1301-rescue/`.
2. R2 — **Remotion shot kit v1** in `shorts-factory/remotion/`: shared components (Stage, Camera,
   Finger with correct anatomy, Glass, Grid, Glow, Particles, Caption) + **TouchHeroV2** shot that
   passes the anatomy + motion rules. Artifact: `out/touch-v2.mp4` + contact sheet + REPORT.md.
3. R3 — **motion QC tool** (`remotion/qc.py`): stillness via frame-diff, beat count, caption timing,
   un-eased tween grep, silhouette-squash measurement on contact — the 12-point checklist automated
   where possible; a report JSON for any shot.
4. R4 — **episode builder**: `remotion/film/` takes an episode's `script.json` + `clock.json` +
   `narration.wav`/captions and composes the whole film from Remotion shots; render the
   touch-display episode (9 shots) end to end; compare against the v1 mp4.
5. R5 — integration notes + commit; if green, a second topic to prove generality.

**State** (update after every stage):
- 03:05 R1 started (rsync of text files from Trash, <20 MB files, repo copies excluded) → 03:17 done: 601,872 files → `vf-astra-20261212-2038/fresh-1301-rescue/`.
- 03:09 R2 dispatched (deleg_085c3ea3, qwen4) → 03:48 done, commit `46c5b5c`: `remotion/` kit (Finger anatomy model, Glass, Grid, Glow, Ripple, Particles, Caption, Camera, Stage) + `out/touch-v2.mp4` (5 s, 1080×1920, 30 fps, 150 f).
  - Vision QC of the contact sheet: glow / ripple / caption good; finger still reads as a carrot (too long, no taper, flat nail, rigid piston), screen face-on with an in-plane finger, dark oval waits before contact, F8–F9 diagonal streak. OPEN.
- 03:50 R3 (`remotion/qc.py` motion QC) + R4 (Remotion `Film` composition for the 9-shot touch-display episode → `out/touch-film-remotion.mp4`) dispatched in parallel (deleg_b45c7831).
- 04:12 R3 done (3c0b1ad): remotion/qc.py (951 lines) — automated stillness / beat_count / caption_timing / silhouette_motion / uneased_tweens; run on touch-v2: PASS with warnings (2 default-linear intensity ramps).
- 04:12 R4 done (ffc248f): remotion/src/film — 9-shot Film composition, 1565 frames, 52.18 s, audio; out/touch-film-remotion.mp4 (23.9 MB) + contact sheets + REPORT-FILM.md; 301/301 data assertions.
- 04:15 vision QC of the film contact sheet: functional low-to-mid-tier — fingers still carrot-like, repetitive composition (centred square + finger + glow), stray stroke shot 5, shot 9 nearly blank, shot 8 mirrored wallpaper looks like a glitch. OPEN — vector-by-LLM has a ceiling.
- R5 pending: quality route decision (image-gen stills + Remotion parallax / three.js assets / vector iteration).

**Hard constraints for the night**: only local models (qwen4 workers on the rig, Qwen3-TTS on the
Mac); everything under `/Volumes/Auxilary/Hermes/shorts-factory/`; no changes to the v1 pipeline
stages until R4 says so; each stage commits only its own files.

## 04:15–05:00 — quality route 1 proven (Krea2 illustration + Remotion motion)

- Stopped qwen4-basalt (user systemctl) → `ai-comfy-start` → generated 9 illustrations at 1080×1920
  with the LoRA-free Krea2 graph (tools/krea_illustrate.py, 8 steps, seed 41, ~10 s each) →
  `ai-comfy-stop` → `systemctl --user start qwen4-basalt` (restored).
- New tool: `tools/krea_illustrate.py` (drops the Sakshi LoRA node 15, wires KSampler.model to node 10;
  --prompt/--width/--height/--seed), `tools/run_illustrations.py`, `tools/illustration_prompts.json`
  (one prompt per shot + shared style suffix).
- New composition: `remotion/src/shots/IllustratedFilm.tsx` (routes assets/illustrations→public via
  staticFile; shot images 1080×1920; slow push 1.05→1.16, lateral drift, beat punch at 42 % via
  spring; SyncCaptionLayer + title + StageFinish + narration.wav). Registered as `IllustratedFilm`.
- Render: `npx remotion render src/index.ts IllustratedFilm out/touch-film-illustrated.mp4 --concurrency=4`
  → 4 m 27 s, 23.8 MB, h264 1080×1920 30 fps 1565 frames, AAC.
- Vision QC (out/illustrated-contact.jpg): 7–7.5/10 — cohesive palette, clear story arc, strong
  payoff frame; weak: plastic/sausage fingers in 3–4 shots, s1 has a stray "S101" glyph, s2 wires
  wobble, s5/s6 read similar, s7 fingertip texture too glossy.
- Commit `a002554`.
- Still open: the pipeline path is manual (prompts written here, one render command). Next: an
  `illustrate` stage (per-shot prompt from script.show → Krea2 → IllustratedFilm) and a QC gate.

- 05:10 `tools/illustrated_episode.py` — one command for an episode: script.json `show` -> Krea2 prompt per shot -> rig (stop qwen4 -> comfy start -> gen -> comfy stop -> qwen4 start) -> remotion/public/illustrations -> data copy -> `remotion render IllustratedFilm` -> `out/<slug>-illustrated.mp4` + contact sheet. `--reuse-images`, `--no-render`, `--prompts` override. Tested: data copy rc=0; full render path OK -> out/20261217-0206-how-touch-displays-work-illustrated.mp4 (24,226,268 B, h264 1080x1920 30 fps 1565 fr 52.181 s) + contact jpg.

## 10:40–11:25 — animated cut from Wan 2.2 I2V clips (replaces the stills film)

User verdict on the illustrated film: "a video of sticked together images — that's not gonna work at all."
So: real image-to-video per shot on ai-rig (Wan 2.2 I2V A14B fp8, 49 f @16 fps, 720x1280,
block-swap 20, ~100 s/clip incl. model load), then Remotion `AnimatedFilm` (OffthreadVideo,
playbackRate = clipDur/slotDur, caption + audio unchanged).

- Keyframe trick that made the model animate: each action shot needs a START frame where the
  action has not happened yet (generated with Krea2: `tsf_hover_s1/s2/s5/s9`). From a "finger
  already pressing" still Wan animates only the glow; from a "finger hovering above the glass"
  still it descends, presses, ripples and lifts (contact sheet checked).
- 9 clips: s1 = s1h (hover start, seed 303); s2 hover 1002; s3 1003; s4 1004; s5 hover 1005;
  s6 1006; s7 1007; s8 1008; s9 hover 1009. Delivery 720p ~0.5–1.6 MB each.
- Post: post_1080.py (VHS+RIFE 2x → 1080x1920 32 fps 98 f). The VHS post graph wedges the
  ComfyUI worker after one job (queue_running forever, GPU idle); `post_batch2.py` restarts
  the full-stack ComfyUI before every shot (9 s/shot incl. restart). 9/9 produced.
- Render: `remotion render src/index.ts AnimatedFilm out/touch-film-animated.mp4 --concurrency=4`
  → 20.7 MB, 52.181 s, 1565 f. Contact sheet out/animated-contact.jpg.
- Motion measure (16 fps delivery, 90x160 gray, mean abs diff): s1 4.36/peak 15.0, s2 4.44/6.6,
  s3 1.52/4.1, s4 2.68/5.7, s5 2.50/7.9, s6 2.46/6.0, s7 9.05/15.0, s8 4.13/7.9, s9 9.52/21.6.
  Against the reel gate (interior mean >= 6.5, peak >= 8.5) only s7 and s9 pass; 7 of 9
  shots are under-motion, and the film slows each clip 0.38-0.78x on top.
- Vision read of the cut: 5.5/10 — s2 reads as cracked glass, s5/s6 nearly duplicate,
  s9 sparse; coherent dark-cyan palette. Not yet at the bar.
- Commits: AnimatedFilm + clips + batch tools (this block's commit).
