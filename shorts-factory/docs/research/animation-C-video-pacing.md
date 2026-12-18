# Animation research C — video pacing and timing numbers (evidence file)

Researched 2026-12-17 from published sources (web, all accessed 2026-12-17). Scope per brief:
code-driven video engines (givemotion, showtime), explainer-pacing research, and YouTube Shorts
retention rules. Purpose: a citation-backed number bank for the shorts-factory pacing gates
(`docs/ANIMATION-GUIDELINES.md` §7) and the writer/shot-plan prompts.

**Evidence tiers** (when sources conflict, cite the higher tier):

| Tier | Meaning | Sources here |
|---|---|---|
| A | Measured audience data (platform analytics or creator studies) | S7, S8, S11, S12 |
| B | Engineering docs from tested pipelines (gates, judged rounds, measured in-repo) | S1–S5, S20, S21 |
| C | Practitioner/agency guidance (reasoned, some measured examples) | S6, S10, S13, S16, S17, S18, S22, S23, S24 |
| D | Stats-aggregate blogs (mixed provenance, opaque sourcing) | S9, S15 |
| O | Official platform documentation | S19 |

**Caveats that apply to every section:**
- Wistia data (S7, S8) is Wistia-hosted business video, not social feeds; the retention article is from 2020.
- Givemotion and showtime numbers (S1–S5) are *prescriptive house rules* from pipelines that gate on
  them — not audience measurements. Givemotion's were scored by blind judges over nine test rounds;
  showtime's are enforced by its `check`/`qa` tools.
- Asendify (S11) is real YouTube Analytics but from 213 Shorts on small niche channels; the article
  itself says "reference point, not a universal standard."
- Galloway's study (S12) primary thread is CAPTCHA-gated; verified through three independent
  secondary citations (S13, S14, S15). The "3.3 billion views" and "5,400 Shorts / 33 channels"
  framings both appear in the wild; cite as "≈3.3B views, 5,400 Shorts across 33 channels (2023)"
  and note the secondary sourcing.
- Zebracat (S15) aggregates stats without primary provenance for most lines — directional only.

---

## 1. Code-driven video engines — pacing numbers with gates

### 1.1 givemotion (MIT code-to-video engine for AI agents) — S1, S2

From `skills/givemotion/references/motion-design.md` (blind-judged over nine rounds; numbers below
counted over the round-8 judge notes) [S1]:

| Thing | Published number |
|---|---|
| First frame | Something on screen at 0.0 s; moving by 0.3 s; first message readable by ~1 s |
| Rhythm (general) | A new change (entrance, move, cut, emphasis) every **0.5–1.5 s** |
| Scene length | One idea per scene, **2.5–5 s** (shorter for social; up to 6–8 s for one camera-world step) |
| Social/vertical | A change every **0.4–0.8 s**, scenes **1.5–3 s** |
| Reading hold | After text lands: **~1 s + 0.25 s per word** (4-word headline ≈ 2 s); never under 1 s |
| Element life | in / hold / out planned per element in the shot list; `check` flags `short-hold`, `cut-exit` |
| Holding ≠ freezing | During a hold keep slow motion alive: camera push 1.04–1.08, float, counter, drifting background |
| End card | 1.5–2 s **with motion**; `still` fires at 1.9 s at the very end |
| Small element entrance | 0.25–0.45 s |
| Text entrance | 0.5–0.8 s (per piece, staggered) |
| Big panel / full-frame move | 0.7–1.2 s |
| Camera move between shots | 0.8–1.6 s; fast push on a hit 0.4–0.6 s |
| Transition | 0.4–0.8 s; whip 0.3–0.5 s; morph 0.7–1.0 s |
| Exit | ~60–70 % of the entrance duration, ease-in |
| Stagger | 40–90 ms per item; whole group under ~0.6 s |
| Overlap | Next move starts 0.1–0.3 s before the previous ends |
| Anticipation | 5–10 % of distance, 0.12–0.2 s, ease-in, before a big move |
| Overshoot/settle | Lands slightly past, settles within ~0.3 s (`back.out(1.4–1.8)`); hero only, not everything |
| Big hit | Burst + ring scaling 0.6→1.6 + camera shake 10–16 px for 0.3–0.4 s + 0.1 s brightness flash, all at once, on a music hit |
| Camera budget | Every scene has a camera (push 1.04–1.1 or float); one deliberate move per shot; over ~45 s and in product demos most shots are one move or a drift; never push-in-and-back-out within ~2 s |
| Type sizes (1920×1080, after zoom) | Titles 96–160 px, kinetic lines 120–260 px, body ≥36 px, captions ≥56 px, secondary ≥32 px; ~10 words on screen max |
| Frame fill | Subject/group covers ~40–70 % of the frame; zoom the camera rather than shrink text |

What blind judges **rewarded vs punished** [S1]:
- Rewarded: videos that **changed 26–40 % of the picture per half second**; camera pushing into the
  subject; one world with one camera route; camera following a moving thing; tight zooms that stay
  readable on a phone; live counters tied to the visual; a clear end payoff; elements carried from
  scene to scene.
- Punished: **slide-like videos changed only 12–22 %** per half second; near-still holds (frozen
  1.5–3.5 s); small secondary text; text cut by the frame; empty/unbalanced frames; ghosted text
  from crossfades; the same template every scene; **weak first frames (0.5–1.5 s where nothing
  changes)**; effects crossing the hero text as it lands.

Format finding [S2]: in an internal blind test (Oct 2026), judges ranked **plain HTML/CSS/JS above
ready-made block libraries and above React in 6 of 8 cases** — relevant to what the animator writes.

### 1.2 showtime — pacing reference (DOM/canvas films) — S3, S5

`docs/pacing.html` [S3], all numbers prescriptive house rules enforced by `showtime check`/`qa`:

| Thing | Published number |
|---|---|
| Governing rule | **Fast in, then hold.** Never fast in, then gone. Holds count from when the whole line has settled |
| Min settled hold — label (≤3 words) | 0.8 s |
| Min settled hold — headline (4–8 words) | `max(1.2, 0.3 × words)` s |
| Min settled hold — text with no voice | `max(1.0, 0.5 + chars/13)` s |
| Min settled hold — number with unit | 1.2 s after the count-up lands |
| Min settled hold — diagram/code/chart state | **1.5–2.5 s** |
| Min settled hold — logo/end card with URL | ≥2.5 s |
| Reading ceiling | ~**3 words/s**; captions ≤**17 chars/s** |
| First motion in a scene | 0.1–0.3 s; hero visible by 0.5 s |
| Hold after a settle | ≥0.5 s (short-form), ≥1.0 s (explainer) |
| Speed contrast | Slowest scene ~3× slower than the fastest |
| Micro UI (hover/tick/toggle) | 100–200 ms |
| Element entrance | 300–600 ms (house default 0.5 s, expo-out) |
| Exit | 20–30 % shorter than the matching entrance |
| Scene-scale move / layout change | 500–800 ms |
| Camera push/drift | 1–4 s |
| Count-up | 0.8–1.5 s (short-form); up to 2.5 s for a hero number |
| Stagger | Words 30–60 ms, letters 15–25 ms, whole group ≤0.5 s |

Cut rhythm by genre [S3]:

| Genre | Avg shot length |
|---|---|
| Hype / teaser / chaotic | 0.5–1.5 s |
| Launch film | 1.5–3 s (feature shots 3–6 s) |
| **Explainer** | **3–6 s** |
| Data story | 4–8 s per chart state |
| Tutorial | As long as the action needs; camera move every 5–8 s |
| Talking head | Cut pauses over 0.35–0.5 s, keep 0.1–0.15 s of breath |

Short-form rhythm rules [S3]:
- Something changes **every 2–4 s** (cut, camera move, new text, state change); a static frame
  over 4 s loses people unless it is a deliberate held beat.
- Reels ≤20 s: **12–14 shots per 15 s**; never sag more than ~1 s; end card gets only the name's
  reading time (~1.25 s) and lands on the last beat.
- Vary shot lengths (short-short-long); put the longest hold on the key message; equal-length cards
  read as a template.
- Plan **one deliberate held beat of 1–2 s** per video; stillness after motion is powerful.
- Reveal as the narration names it, weighted toward the **second half** of each scene (showing
  everything in the first quarter then freezing is the "slideshow failure").
- Break the pattern about every 30 s in longer pieces.

Beat sync (music) [S3]: cut 1–2 frames **before** the beat (33–66 ms at 30 fps); moves that must
land start 40–190 ms early; reactive moves fire 0–45 ms after; **60–70 % of events on the grid
feels musical, 100 % feels mechanical**; readable text ≥1 beat, a sentence ≥2 beats; above ~110 BPM
snap text reveals to every other beat; at most one camera move per 4-bar phrase.

Flash safety [S3]: ≤3 flashes in any 1 s window; a flash frame is 1–2 frames used at most 1–2 times
per video; faster flashing must stay under 25 % of the frame; strobe systems run ≤2–3 s.

Narration word budgets [S3, S24]:

| Pace | Words/s | Use |
|---|---|---|
| Relaxed | 2.0 | Cinematic, documentary, accessibility |
| Natural (default) | **2.5** | Launch, explainer |
| Technical | 2.2 | Code, PRs, dense-visual tutorials |
| Brisk | 3.0 | Social shorts, only when visuals are simple |

- Word budget = `duration × wps × 0.85` (15 % slack is for silence): 15 s ≈ 32 words, 30 s ≈ 64,
  60 s ≈ 128, 90 s ≈ 190.
- ≤19 words per scene (≈9 s); up to 26 words for at most two scenes.
- Voice starts 0.3–0.6 s in (hook visual goes first) and ends ≥1.0 s before the logo lands.
- 0.2–0.4 s between spoken lines; 0.6–1.0 s at section changes.
- **Real audio length wins**: set scene durations from measured clips, never stretch the voice.
- Showtime's own explainer workflow defaults: 45–60 s, 16:9 1920×1080, 30 fps, 2.5–3 wps [S24].

Format lengths [S3]: bumper/teaser 6–15 s; social launch clip 20–45 s (sweet spot 20–30 s);
**vertical short 15–45 s** (loopable ending); hero launch film 60–90 s (hard cap 120 s); feature
walkthrough 45–120 s; tutorial 2–8 min; **explainer 60–180 s**; PR/changelog 30–90 s; website hero
loop 6–20 s; logo sting 2–5 s. Cut-downs keep hook + close and drop from the middle.

Hook rules (story doc) [S5]:
- **Frame 1 is already informative and moving.** No black lead-in, no fade from black, no logo
  sting, no "Introducing…".
- Text readable by **0.3 s**; first cut or big change by **2.0 s**.
- One hook per video; the claim lands by the second beat; everything after is evidence.
- Numbers in a hook only when they carry stakes ("11 minutes → 40 seconds"), never as inventory.
- Explainer shape: cold open with the stakes (~10 s), a persistent 3–5 step roadmap, a bridge line
  after each part, a close that answers the opening.
- Launch shape: hook 3.5–6 s; each proof beat "verb then result" with the result held ≥1.5 s; end
  card held ≥3 s.
- On-screen text 1–6 words per card; never repeats the narration verbatim.

### 1.3 showtime — Manim (code-driven math/diagram explainers) — S4

The closest published number set to a *code-driven explainer with narration sync*:

| Thing | Published number |
|---|---|
| Visual change | **Every 3–6 s**, one per narrated clause |
| Motion starts before its word | 0.2–0.5 s lead (`at()` default 0.3 s) |
| Hold between small beats / after a result / after the payoff | 1 s / 2–3 s / 3–5 s |
| Longest still frame mid-video | **Under 2.5 s** — `check`/`qa` WARN from 2.5 s, **FAIL from 6 s**; end hold up to 4 s |
| What does NOT count as movement | A thin line, a small label, a slow radius sweep, an `Indicate` on one equation |
| Run times: fade / label·pulse·write·draw / meaningful transform / process / camera sweep | 0.5–1 / 1–2 / 2–4 / 5–10 / 10–20 s |
| Stagger (`lag_ratio`) for 2–4 / 3–20 / hundreds of items | 0.3–0.5 / 0.1–0.25 / 0.01–0.05 (whole wave 1–2 s) |
| First motion | Within 0.5 s of the start |
| Final hold | 2–3 s on the key image |
| Beat structure | One beat = one narration line = 1–3 animation calls + a hold; 3–6 beats per scene; one idea per scene, 8–40 s screen time |
| Frame 0 | Is the thumbnail: hook added right after the first beat, never faded in from empty ground |
| Black-frame detector | A frame is "black" only when 99.5 % dark; near-black ground with a title is fine, empty ground between beats is not |
| Narration estimate without voice | 2.6 words/s (calm) |

### 1.4 Other code-driven references

- SenseNova Code2Video skill [S20]: every section needs its own visual state (new scale, place,
  palette, camera, density or mechanism); something meaningful should change **at least every few
  seconds**; vary the pace — hook early, main content in the middle with **at least one
  acceleration and one breathing pause**, ending that echoes the opening. Total section estimates
  against the target length before coding.
- laSenu craft.md (code-driven 9:16 narrated story shorts, Nov 2026) [S21]: Murch's Rule of Six cut
  priorities (emotion 51 %, story 23 %, rhythm 10 %, eye-trace 7 %, 2D plane 5 %, 3D space 4 %);
  **30-degree rule** — consecutive shots of one subject differ ≥30° or the cut reads as a jump cut
  (punch-in exception: frame height shrinks ≥1.6× and lands on a stressed word); eye-trace — next
  shot's focus point within ~15 % of frame width of the previous focus; target mix of long moves
  3–6 s plus short cuts 0.6–1.5 s gives a **measured median shot length of 1.4–2.2 s**.

---

## 2. Explainer pacing research (narrated, non-code)

### 2.1 Scene/shot rate and word budgets — S6, S10, S22, S23

- **~12 scenes per minute** (one new picture every ~5 s) is the default for narrated explainers and
  the rhythm of faceless history/science channels [S6]. Faster bands: promo animation 16–18 scenes
  per 60 s (3.3–3.75 s/scene, per Vidico's ad tests, cited in S6); escalation stretch 3–4 s/scene;
  calm documentary 6–7 s; holds for maps/diagrams/numbers 8 s+ [S6].
- Speaking rate: average English speaker ≈**150 wpm** (Baruch College, cited in S6); ~140 wpm for
  more intelligibility delivery. At 5 s/scene × 2.5 wps → **10–15 words per scene = one sentence,
  one picture**; split sentences over ~20 words [S6].
- Pacing plan at 150 wpm [S6]: 45 s ≈ 110 words / 9 pictures; 60 s ≈ 145 / 12; 90 s ≈ 220 / 18;
  3 min ≈ 440 / 36; 5 min ≈ 730 / 50–60; 10 min ≈ 1,460 / 100–120 (words-per-picture 12–15).
- Scene length by what the picture shows [S6]: single action 2–4 s; character in setting 4–6 s;
  number/label to read 5–7 s; map/diagram/comparison 6–9 s; final payoff 5–8 s.
- Pause budget [S6]: before a reveal 0.5–1 s (most valuable pause); after a number ~0.5 s; before
  the callback ~1 s; not after every sentence. A 0.75 s beat ≈ 2 words at 2.5 wps.
- Measured example [S6]: a real 46 s StickTale Short = 8 scenes = 5.75 s/scene; a worked 44 s
  script = 105 words at 2.5 wps + 1.7 s of pauses, avg 4.9 s/picture.
- **60–90 s is the marketing-explainer sweet spot** [S10, S23]: enough for problem → solution →
  how-it-works → one CTA. Agency median across 600 client explainers: **1:34**; 62 % run 60 s–2 min;
  only 3 % exceed 3 min [S10]. Word budgets at ~150 wpm [S10]: 30 s ≈ 75 words, 60 s ≈ 150,
  90 s ≈ 225, 2 min ≈ 300. Hook in the first 5–10 s names the viewer's problem [S10].
- DemoDuck's estimate off Wistia's curve: ~70 % viewed for a 60 s video vs ~65 % for 2 min —
  "shorter is better; get to the point" [S22].
- Homepage explainer 60–90 s; ads/social cuts 15–30 s; onboarding split into step-sized pieces
  [S23].

### 2.2 Length vs engagement (measured, Wistia) — S7, S8, S9

- Videos **under 1 minute average a 52 % engagement rate** (share of length watched); product
  videos 50 %, testimonials 46 % [S7, 2026 State of Video, >13 M videos].
- Educate/explain: **1–5 min** is the recommended range; viewers typically watch **over 50 %** of
  educational and tutorial videos in that range [S7].
- **Most viewers drop off around the halfway point** → put the most important information in the
  first half [S7].
- 5–30 min videos average a 9 % click-through rate; engagement drops 11 % once videos cross 30 min
  [S7].
- Wistia 2016 study (564,710 videos, >1.3 B plays, cited in S9): engagement roughly **flat up to
  ~2 minutes**, then drops sharply between 2 and 3 minutes.
- Nose/body/tail model (Wistia, 2020) [S8]: the "nose" = first 2 % of a video. Average engagement
  loss in the nose: **4.9 % for 1–2 min videos, 17.3 % for 5–10 min videos** — early loss grows
  with length. Nose remedies: abbreviate the intro, remove intro graphics/logo sequences, hook by
  showing and proving the point. Tail loss peaks for 10–20 min videos; avoid "in summary" phrases
  and long end logos.
- Consumer survey (stated preference, not behavior) [S9]: 50 % of consumers say **1 minute** is the
  ideal explainer length; 33 % say 1–2 min; 17 % say under 1 min; none above 2 min.
- Counter-evidence to "always shorter" [S9, citing Think with Google]: three YouTube ads for the
  same product at 15 s–2 min — the **shortest ad had the lowest view-through rate**.

---

## 3. YouTube Shorts retention rules

### 3.1 Measured curve data — S11, S12 (Tier A)

Asendify, 213 own-pipeline Shorts with 30+ views across 7 small channels, views Sep–Nov 2026
(YouTube Analytics API) [S11]:

| Measurement | Median (IQR) |
|---|---|
| Avg % viewed, all Shorts | **42.6 %** (35.4–51.7) |
| Avg % viewed, 20–29 s Shorts | 45.0 % (37.3–56.2) |
| Avg % viewed, 30–39 s Shorts | 39.1 % (31.3–47.8) |
| Retention at 3 s | 1.05 (rewatches push above 1.0) |
| Retention at 5 s | 0.93 (0.86–1.00) |
| Retention at 10 s | **0.49** (0.35–0.60) |
| Retention at last 1 % | 0.10 (0.07–0.17) |
| Second the curve first falls below 0.5 | **9.9 s** (8.2–12.8) |

- **The biggest loss is between seconds 5 and 10, not in the first 3 seconds** [S11].
- Adding 10 s to a Short added ~1 s of average watch time (11→12 s) while the share watched fell
  ~6 points [S11].
- Only 7 of 213 Shorts averaged >100 % viewed (rewatch) [S11].
- Cartoon-style Shorts held ~5 points more of each Short among watchers (44.0 % vs 39.2 % avg %
  viewed) but had far fewer early views (median 1 at day 7 vs 11) — **confounded** by upload
  volume, weeks and new channels; the article itself declines a causal claim [S11].

Galloway study (≈3.3 B Shorts views; 5,400 Shorts across 33 channels; April 2023) [S12 via
S13/S14/S15] — "Viewed vs Swiped Away" (VVSA / "stayed to watch"):

| VVSA | Outcome |
|---|---|
| 70–90 % | Where the best performers usually were; strong distribution |
| 60–70 % | Moderate reach, limited growth |
| **Under 60 %** | Shorts rarely performed well; distribution pulled |
| Under 50 % | Hook considered broken by the system |

### 3.2 Aggregate/benchmark claims — S13, S15, S16, S17, S18 (Tier C/D)

- Shorts with an **immediate hook in the first 2 s retain 19 % more viewers** than slow starts;
  viewers watch an average of **14.3 s per Short** before swiping [S15, S13].
- Videos **under 25 s account for 68 % of total Shorts views**; **71 % of Shorts are 15–30 s**;
  **20–25 s Shorts have the highest completion rate**; **>80 % of Shorts engagement happens in the
  first 10 s**; viral Shorts (1 M+ views) average **76 % watch retention** [S15].
- 50–60 % of viewer drop-offs happen in the first 3 s; 2026 benchmark bands: >80 % retention at 3 s,
  >60 % at midpoint, >70 % average view duration; below 70 % AVD the algorithm stops pushing wider
  [S16]. Swipe-away (first 3 s) bands: <15 % exceptional, 15–25 % healthy, >35 % significant
  failure [S16].
- Completion-rate bands [S17]: 15–30 s Shorts — good 50–65 %, exceptional 65 %+; 30–60 s — good
  40–55 %, exceptional 55 %+. First-3-s drop-off averages: TikTok 45 %, **Shorts 55 %**, Reels 50 %.
- Losing >45 % of viewers before second 3 caps reach in the initial test pool (200–500 views);
  APV must exceed 85 % for 15 s videos and 70 % for 30 s videos to qualify for viral-shelf
  discovery [S18] *(single-blog claims, weakest sourcing here)*.
- Faceless-channel hook mechanics [S13]: first spoken word lands **within 0.5 s** of start; no music
  intro, no logo animation; captions from the very first word; the opening visual should be the
  most striking frame in the video; >60 % of mobile viewers watch without sound, so a hook must
  work visually; a swiped-away rate above 40 % means the opening 3 s failed regardless of the rest.
  Since the March 31, 2025 algorithm change every Short is seeded to a small test audience and
  judged on swipe-vs-stay before wider distribution.
- March 2025 view-count change [S15]: a Shorts view now registers when playback (re)starts with no
  minimum watch time — inflates reported view counts; retention percentages are the cleaner signal.

### 3.3 Official platform facts — S19

- YouTube classifies square and vertical videos **up to 3 minutes** as Shorts
  (support.google.com/youtube/answer/15424877).
- "Stayed to watch" = the percentage of times viewers stayed past the initial seconds of a Short;
  YouTube publishes **no official target** (support.google.com/youtubecreatorstudio/answer/12220281).
- Chapters require ≥3 timestamps starting at 0:00, each ≥10 s (support.google.com/youtube/answer/9884579).

---

## 4. Synthesis — what converges, what conflicts, what it means here

### 4.1 Convergence (multiple independent tiers agree)

1. **The hook window is sub-second, not 3-second.** Motion by 0.1–0.3 s [S1, S3, S4]; text readable
   by 0.3–1 s [S1, S5]; first spoken word within 0.5 s [S13]; first cut/big change by 2.0 s [S5];
   frame 1 already informative and moving, no black lead-in or logo sting [S5, S13, S8-remedies].
2. **Shorts die mostly between seconds 5 and 10, not at second 3.** Measured: retention 0.93 at 5 s
   → 0.49 at 10 s; half-audience point at median 9.9 s [S11]. The swipe decision is instant
   [S12, S13], but the *retention* collapse is mid-opening. >80 % of engagement lands in the first
   10 s [S15]. Implication for a 40–66 s film: the payoff machinery must start paying before second
   10, and the back half of the film is seen by a small minority — front-load per Wistia's halfway
   drop [S7] and showtime's "weight reveals toward the second half of each scene" rule applies
   per-scene, not per-film [S3].
3. **Change-rate ladder by granularity** (reconciling S1/S3/S4/S6/S20 — these are different units,
   not conflicts):
   - element/beat-level change inside a shot: every 0.4–1.5 s (vertical: 0.4–0.8 s) [S1];
   - shot/cut level, short-form: something changes every 2–4 s [S3]; reels ≤20 s run 12–14 shots
     per 15 s [S3]; code-driven story shorts measure 1.4–2.2 s median [S21];
   - scene level, explainer: 3–6 s per shot [S3], ~5 s / 12 scenes per minute [S6], one visual
     change per narrated clause 3–6 s [S4];
   - stillness ceiling: never >2.5 s mid-video (WARN) / >6 s (FAIL) [S4]; never >1 s without some
     motion [S1 anti-pattern list].
4. **Reading-time floors converge on ~1 s + ~0.25–0.3 s per word.** givemotion: ~1 s + 0.25 s/word
   [S1]; showtime headline: `max(1.2, 0.3 × words)` s, label 0.8 s [S3]; reading ceiling ~3 wps /
   17 chars/s [S3]. Diagram/code/chart states need 1.5–2.5 s of settled hold [S3, S4]; scene-level
   holds for numbers 5–7 s and diagrams 6–9 s [S6].
5. **Word budget ≈ 2.5 wps with 10–15 % slack.** Showtime: `duration × 2.5 × 0.85` → 60 s ≈ 128
   words [S3]; StickTale: 60 s ≈ 145 words at 150 wpm minus pauses [S6]; VideoForge: 60 s ≈ 150
   words [S10]. All three land in 128–150 words for 60 s. Technical/code narration: 2.2 wps [S3].
6. **Format length for this pipeline's band (38–66 s vertical):** vertical short 15–45 s with
   loopable ending [S3]; social launch sweet spot 20–30 s [S3]; <25 s Shorts take 68 % of views and
   20–29 s Shorts keep the highest share of their length (45.0 %) [S15, S11]; under-1-min videos
   average 52 % engagement on Wistia [S7]. Shorts cap is 3 min [S19].
7. **Holds keep living.** A hold is not a freeze: slow camera push 1.04–1.08, drift, or a live
   counter during every hold >~1–2 s [S1, S3-motion-craft]; one deliberate 1–2 s fully-still held
   beat per video is the designed exception [S3].

### 4.2 Conflicts and cautions

- **Explainer length:** Wistia says educate/explain at 1–5 min [S7]; showtime says explainer 60–180 s
  [S3]; agencies say 60–90 s [S10]; consumers say ≤1–2 min [S9]; and the Think-with-Google test
  found the 15 s ad under-performed the 2 min one [S9]. Resolution: length follows placement and
  intent — feed/social placement favors 20–45 s; "viewer chose to learn" placements tolerate
  minutes. For Shorts Factory (feed placement, cold audience) the 20–45 s band is the supported one.
- **"First 3 seconds decide everything" is overstated by Tier C/D sources** [S16, S17, S18] against
  the only measured curve [S11]: the 3 s mark mostly holds (median 1.05); the drop is 5–10 s. Keep
  the sub-second hook rule (converged, §4.1-1) but don't spend all attention on second 3.
- **Zebracat-style stats** (19 % hook lift, 14.3 s average watch, 76 % viral retention, 68 % of
  views under 25 s) [S15] repeat across blogs but none publishes its method — use for direction,
  never as a gate threshold.
- **Galloway VVSA bands** [S12] are 2023 data predating the March 2025 algorithm change and the
  March 2025 view-counting change [S13, S15]; the 70–90 % / <60 % split is still the best public
  reference but should be re-validated against Hades X's own analytics once volume exists.
- **No published audience data exists specifically for animated/code-driven Shorts.** The closest
  is Asendify's cartoon-vs-original comparison [S11], which is confounded. Treat "animation helps
  retention" as a hypothesis until own-channel data does.

### 4.3 Mapping onto shorts-factory's current rules

Cross-reference `docs/ANIMATION-GUIDELINES.md` (local, 2026-12-17) and the editorial bar in the
`video-production-pipeline` skill:

| Existing local rule | Research support | Verdict |
|---|---|---|
| §7: ≥8 beats per 5 s shot, no gap ≥0.6 s except final hold ≤0.5 s | Consistent with element-level change every 0.4–1.5 s [S1] and the >1 s no-motion anti-pattern [S1]; stricter than showtime's 2.5 s still-FAIL gate [S4] | Supported; it is the element-level rung of §4.1-3, not a conflict with shot-level 2–4 s rules |
| §9 timing: snaps 4–8 frames (0.13–0.27 s), moves 10–18 frames (0.33–0.6 s), reveals 20–36 frames (0.67–1.2 s), holds ≤12–15 frames except final landing | Matches givemotion entrances (small 0.25–0.45 s, text 0.5–0.8 s, panels 0.7–1.2 s) [S1] and showtime (micro 100–200 ms, entrance 300–600 ms, scene move 500–800 ms) [S3] | Supported at 30 fps |
| §6 captions: ≥72 px, ≥1 s before shot end, ≤2 lines, ≤18 chars/line | givemotion captions ≥56 px at 1920×1080 landscape [S1]; showtime reading ceiling 17 chars/s [S3]; portrait is a different layout (video-production-pipeline skill: 23 chars/line portrait preset) | Supported; keep portrait-specific numbers from the pipeline preset, not from landscape sources |
| Editorial bar: 60–90 s explainer = 6 sections, 10–12 meaningful beats, hook 0–5 s | StickTale: 60–90 s ≈ 12–18 pictures at 12/min [S6]; showtime: hook complete at frame 0, first change by 2.0 s [S3/S5]; explainer shot length 3–6 s [S3] | Compatible — 10–12 beats over 60–90 s is at the slow end of 12 scenes/min; the 0–5 s hook window is looser than the sub-second evidence (§4.1-1) |
| Music bed exists at mix time | Beat-sync rules now available: cut 1–2 frames early, 60–70 % grid, ≤3 flashes/s [S3] | New lever; the fixed-phase bed (6 s holds) does not currently carry a detectable beat grid |
| Loop-friendly endings | Vertical shorts "loopable ending" [S3]; rewatch shows as curve ending >100 % [S16 context]; hook-first skill reserves final 0.8 s for loop return (local) | Supported direction; only 7/213 measured Shorts exceeded 100 % [S11], so loops are upside, not baseline |

### 4.4 Open questions (not answered by published sources)

1. Optimal pacing **for animated explainer Shorts specifically** — no Tier-A dataset exists;
   Asendify's cartoon band is the nearest proxy and is confounded [S11].
2. Whether the 2023 VVSA bands still hold post-March-2025 algorithm [S12 vs S13/S15].
3. Loop mechanics: no published number for how much a loopable ending lifts distribution; only
   directional claims.
4. Optimal film length inside the 20–45 s vertical band for a *narrated animated* explainer —
   sources give format bands, not an optimum for this exact format.

---

## Sources

| ID | Source | URL | Date / tier notes |
|---|---|---|---|
| S1 | givemotion — "Motion design: principles with numbers" (skill reference) | https://github.com/givemotion/givemotion/blob/main/skills/givemotion/references/motion-design.md | Accessed 2026-12-17. Tier B; blind-judged rounds, numbers counted over round-8 notes |
| S2 | givemotion project site | https://givemotion.org | Accessed 2026-12-17. Tier B/C; format test Oct 2026 (6/8) |
| S3 | showtime — "Pacing: time budgets, rhythm and beat sync" | https://faviovazquez.github.io/showtime/docs/pacing.html | Accessed 2026-12-17. Tier B; enforced by check/qa |
| S4 | showtime — "Math and diagram explainers with Manim" | https://faviovazquez.github.io/showtime/docs/manim.html | Accessed 2026-12-17. Tier B |
| S5 | showtime — "Story: angle, hook, structure, lines" | https://faviovazquez.github.io/showtime/docs/story.html | Accessed 2026-12-17. Tier B |
| S6 | StickTale — "How Many Scenes per Minute? Explainer Video Pacing" | https://sticktale.com/blog/explainer-video-pacing | Published 2026-10-22; accessed 2026-12-17. Tier C; cites Vidico case study + Baruch College speaking rate; includes one measured finished Short |
| S7 | Wistia — "How to Choose the Right Marketing Video Length" (2026 State of Video, >13 M videos) | https://wistia.com/blog/optimal-video-length | Accessed 2026-12-17. Tier A (Wistia-hosted business video) |
| S8 | Wistia — "Understanding Audience Retention" (nose/body/tail) | https://wistia.com/blog/understanding-audience-retention | Published 2020-01-03; accessed 2026-12-17. Tier A, dated |
| S9 | Wyzowl — "How Long Should My Explainer Video Be?" | https://wyzowl.com/explainer-video-length | Accessed 2026-12-17. Tier D; consumer survey + cites Think with Google + Wistia 2016 (564,710 videos / 1.3 B plays) |
| S10 | VideoForge — "How Long Should an Explainer Video Be? (60-90s Rule)" | https://videoforge.co/explainer-video-length | Accessed 2026-12-17. Tier C; agency median of 600 client explainers (self-reported) |
| S11 | Asendify — "YouTube Retention Benchmarks 2026: Real Data from 900+ Shorts" | https://asendify.co/blog/youtube-retention-benchmarks-2026 | Published 2026-11-24; accessed 2026-12-17. Tier A; 213 Shorts, 7 small niche channels, YouTube Analytics API, pulled 2026-11-24 |
| S12 | Paddy Galloway — Shorts study (≈3.3 B views; 5,400 Shorts / 33 channels) | https://threadreaderapp.com/thread/1646898356419981315.html (CAPTCHA-gated at access) | April 2023. Tier A via secondary citations S13/S14/S15; original X thread: x.com/PaddyG96/status/1646898356419981315 |
| S13 | Virvid — "The First 3 Seconds: Hook Structures That Stop Scroll on Shorts" | https://virvid.ai/blog/first-3-seconds-hook-faceless-shorts-2026 | Published 2026-02-16; accessed 2026-12-17. Tier C; cites S12 + S15 |
| S14 | Shortimize — "YouTube Shorts Retention Rate (2026)" | https://shortimize.com/blog/youtube-shorts-retention-rate | Accessed 2026-12-17. Tier C; describes S12 as "April 2023 study of 5,400 Shorts from 33 channels"; cites YouTube "Stayed to watch" help doc |
| S15 | Zebracat — "100+ YouTube Shorts Statistics: 2026 List" | https://www.zebracat.ai/post/youtube-shorts-statistics | Updated 2026-06-10; accessed 2026-12-17. Tier D; aggregate stats, opaque provenance |
| S16 | SocialTub — "Viewer Retention in YouTube Shorts Explained (2026)" | https://socialtub.co/viewer-retention-in-youtube-shorts-explained | Accessed 2026-12-17. Tier C; benchmark bands |
| S17 | Viralo — "Video Retention Rate Benchmarks 2026" | https://viralo.studio/blog/video-retention-rate-benchmarks-2026 | Accessed 2026-12-17. Tier C |
| S18 | Grow-it.se — "Short-Form Video Retention Benchmarks" | https://grow-it.se/en/resources/short-form-video-retention-benchmarks | Accessed 2026-12-17. Tier C (weakest sourcing of the benchmark set) |
| S19 | YouTube official support docs | https://support.google.com/youtube/answer/15424877 ; https://support.google.com/youtubecreatorstudio/answer/12220281 ; https://support.google.com/youtube/answer/9884579 | Tier O |
| S20 | SenseNova Code2Video — code-video skill | https://github.com/OpenSenseNova/SenseNova-6.8-Code2Video/blob/main/skills/code-video/SKILL.md | Accessed 2026-12-17. Tier B |
| S21 | laSenu — "Film craft for code-driven Roblox story shorts" | https://github.com/laSenu/roblox-in-this-town/blob/main/references/craft.md | Nov 2026; accessed 2026-12-17. Tier B; measured cut medians, cites Murch |
| S22 | DemoDuck — "The Best Length for an Explainer Video" | https://demoduck.com/blog/best-length-for-explainer-video | Accessed 2026-12-17. Tier C; estimates off Wistia's curve |
| S23 | Vizualyai — "How long should an explainer video be?" | https://vizualyai.com/guides/explainer-videos/explainer-video-length | Accessed 2026-12-17. Tier C; cites S7/S8 |
| S24 | showtime — "Workflow: explainer" | https://faviovazquez.github.io/showtime/docs/workflows/explainer.html | Accessed 2026-12-17. Tier B |
| Local | shorts-factory `docs/ANIMATION-GUIDELINES.md` (pacing §7, timing §1-#9, captions §6) and `video-production-pipeline` skill editorial bar | repo | 2026-12-17; used for §4.3 mapping only |
