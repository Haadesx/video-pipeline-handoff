# Animation Research B — Published design-system motion guidelines

**Evidence file** · researched 2026-12-17 · feeds `docs/ANIMATION-GUIDELINES.md` (draft v1, 2026-12-17)

Purpose: record what five published design systems actually say about motion — exact values,
verbatim quotes, and citations — so the Shorts Factory animation rules can lean on evidence
instead of taste. §6 converges the cross-system agreements, §7 maps them onto the existing
guidelines (support, gaps, honest tensions), §8 is the citation list.

Caveats first:

1. All five systems are **UI motion** systems — motion as interface feedback. Shorts Factory is
   **content animation** (the film is the product). The craft rules transfer (easing, duration
   scaling, arcs, restraint, springs); the "motion is subtle feedback, not delight" line does not
   transfer 1:1, because it is calibrated to repeated utility interactions while a film's beats are
   seen once per viewing. §7 flags each transfer honestly.
2. Skill gate check (2026-12-17): `shorts-factory-youtube` loaded; `design-md` and `claude-design`
   were **not found** in the skill library.
3. M3 pages are JS-rendered — token values were extracted from the live pages in a browser. Carbon's
   `/guidelines/motion/*` URLs redirect to `/building-blocks/foundations/motion/*`. Quoted text is
   verbatim unless marked paraphrase.

---

## 1. Material Design 3 (Google)

Sources: m3.material.io — Easing and duration → *Applying easing & duration* and *Tokens & specs*
(accessed 2026-12-17; citations #1–#2 in §8).

### 1.1 Status — springs are the new direction (verbatim)

> "In the expressive update, components and motion now use the motion physics system, which uses
> springs. Products should migrate to the new system. The easing and duration system is still used
> for transitions and can be used by teams that haven't yet updated to M3 Expressive, but is no
> longer maintained."

This notice appears at the top of both pages. Everything below documents the still-published
easing/duration system; the spring migration is direct evidence for the spring-first recommendation
in ANIMATION-GUIDELINES §9 (`spring()` for anything with weight).

### 1.2 Character (verbatim)

- "Transitions without easing look stiff and mechanical, while a transition with easing appears more
  natural."
- M3 easing is "more expressive [than M2]. Transitions have snappy take offs and very soft
  landings." Durations are "slightly longer compared to M2. This gives transitions time to come to
  a gentle rest without feeling abrupt."
- Easing-set choice: "The emphasized easing set is recommended for most transitions to capture the
  style of M3." The standard set "can be used for small utility focused transitions that need to be
  quick" and "is also a fallback for platforms that don't support emphasized easing, like iOS and
  web."

### 1.3 Easing curves (Tokens & specs)

| Curve | Token | CSS cubic-bezier | Android |
|---|---|---|---|
| Standard | `md.sys.motion.easing.standard` | `cubic-bezier(0.2, 0.0, 0, 1.0)` | `PathInterpolator(0.2f, 0f, 0f, 1f)` |
| Standard decelerate | `md.sys.motion.easing.standard.decelerate` | `cubic-bezier(0, 0, 0, 1)` | `PathInterpolator(0f, 0f, 0f, 1f)` |
| Standard accelerate | `md.sys.motion.easing.standard.accelerate` | `cubic-bezier(0.3, 0, 1, 1)` | `PathInterpolator(0.3f, 0f, 1f, 1f)` |
| Emphasized | `md.sys.motion.easing.emphasized` | N/A — "Use standard as a fallback"; Android: `pathInterpolator(M 0,0 C 0.05, 0, 0.133333, 0.06, 0.166666, 0.4 C 0.208333, 0.82, 0.25, 1, 1, 1)` | — |
| Emphasized decelerate | `md.sys.motion.easing.emphasized.decelerate` | `cubic-bezier(0.05, 0.7, 0.1, 1.0)` | `PathInterpolator(0.05f, 0.7f, 0.1f, 1f)` |
| Emphasized accelerate | `md.sys.motion.easing.emphasized.accelerate` | `cubic-bezier(0.3, 0.0, 0.8, 0.15)` | `PathInterpolator(0.3f, 0f, 0.8f, 0.15f)` |

### 1.4 Duration tokens (Tokens & specs)

| Token group | Values | Published usage (verbatim) |
|---|---|---|
| `duration.short1–4` | 50 / 100 / 150 / 200 ms | "used for small utility-focused transitions" (example: selection controls 200 ms, standard easing) |
| `duration.medium1–4` | 250 / 300 / 350 / 400 ms | "transitions that traverse a medium area of the screen" (example: FAB expanding into a sheet, 400 ms emphasized) |
| `duration.long1–4` | 450 / 500 / 550 / 600 ms | "often paired with emphasized easing… used for large expressive transitions" (example: card expanding to full screen, 500 ms) |
| `duration.extra-long1–4` | 700 / 800 / 900 / 1000 ms | "Though rare… usually used for ambient transitions that don't involve user input" (example: ambient carousel auto-advance, 1000 ms) |

### 1.5 Selection rules (Applying easing & duration)

- **Size**: "Transitions that cover small areas of the screen have short durations. Those that
  traverse large areas have long durations. Scaling duration with the size of a transition area
  gives a consistent sense of speed."
- **Enter vs exit**: "Transitions that exit, dismiss, or collapse an element use shorter durations.
  Exit transitions are faster because they require less attention than a person's next task."
  Entering/persistent transitions use longer durations (examples given: enter 500 ms vs exit 200 ms).
- **Easing by relation to screen**:
  - Begin & end on screen → emphasized — "speeds up quickly and then comes to a gentle rest in
    order to emphasize the end of the transition."
  - Enter the screen → emphasized decelerate — "begins at peak velocity then comes to a gentle rest."
  - Exit permanently → emphasized accelerate — "begins at rest and ends at peak velocity. By ending
    at peak velocity, it gives the impression the exiting component cannot be retrieved."
  - Exit temporarily (e.g. drawer) → emphasized — "By ending at rest just off screen, it gives the
    impression the exiting component can be retrieved."
- **Suggested easing & duration pairs (verbatim table)**:

| Easing | Duration | Transition type |
|---|---|---|
| Emphasized | 500 ms | Begin and end on screen |
| Emphasized decelerate | 400 ms | Enter the screen |
| Emphasized accelerate | 200 ms | Exit the screen |
| Standard | 300 ms | Begin and end on screen |
| Standard decelerate | 250 ms | Enter the screen |
| Standard accelerate | 200 ms | Exit the screen |

---

## 2. Apple Human Interface Guidelines — Motion

Source: developer.apple.com/design/human-interface-guidelines/motion (accessed 2026-12-17; page
change log latest entry 2025-09-09 "Added guidance for Liquid Glass"; citation #3).

- "Add motion purposefully, supporting the experience without overshadowing it. Don't add motion for
  the sake of adding motion. Gratuitous or excessive animation can distract people and may make them
  feel disconnected or physically uncomfortable."
- "Make motion optional." — never the only carrier of important information; supplement with
  haptics/audio.
- "Strive for realistic feedback motion that follows people's gestures and expectations." (Example:
  a view revealed by sliding down from the top should not be dismissed by sliding it to the side.)
- "Aim for brevity and precision in feedback animations. When animated feedback is brief and
  precise, it tends to feel lightweight and unobtrusive, and it can often convey information more
  effectively than prominent animation."
- "In apps, generally avoid adding motion to UI interactions that occur frequently."
- "Let people cancel motion." — don't make people wait for an animation to complete before they can
  do anything, especially on repeat.
- Games: "maintaining a consistent frame rate of 30 to 60 fps typically results in a smooth,
  visually appealing experience"; let users customize settings for performance/battery.
- visionOS specifics (the only numeric motion guidance Apple publishes here):
  - "As much as possible, avoid displaying motion at the edges of a person's field of view."
    (Peripheral motion distracts and can cause discomfort.)
  - "Avoid showing objects that oscillate in a sustained way. In particular, you want to avoid
    showing an oscillation that has a frequency of around **0.2 Hz** because people can be very
    sensitive to this frequency. If you need to show objects oscillating, aim to keep the amplitude
    low and consider making the content translucent."
  - "Consider using fades when you need to relocate an object." (fade out → move → fade in when the
    movement itself communicates nothing.)
  - "In general, avoid letting people rotate a virtual world." Give a stationary frame of reference
    when the world moves.
- **Note**: the HIG Motion page publishes **no duration or easing numbers** — Apple's numeric motion
  values live in platform APIs (SwiftUI springs etc.), not in the guidelines.

---

## 3. IBM Carbon

Source: carbondesignsystem.com — Building blocks → Foundations → Motion → Overview (accessed
2026-12-17; legacy `/guidelines/motion/overview/` redirects here; citations #4–#5).

### 3.1 Two motion styles

- **Productive**: "creates a sense of efficiency and responsiveness, while remaining subtle and out
  of the way" — for task-completion moments (button states, dropdowns, progressive disclosure, data
  tables).
- **Expressive**: "delivers enthusiastic, vibrant, and highly visible movement. Use expressive
  motion for significant moments such as opening a new page, clicking the primary action button, or
  when the movement itself conveys a meaning."
- "Reserve expressive motion for occasional, important moments, to better capture the user's
  attention and offer a rhythmic break to the productive experience."
- "The motion curves are designed to reflect the duality of man and machine."

### 3.2 Easing curves (verbatim table)

- "Strictly linear movement appears unnatural to the human eye. Elements on the screen should speed
  up quickly and slow down smoothly, obeying the physics of a light-weight material."

| Easing curve | Productive | Expressive |
|---|---|---|
| Standard easing | `cubic-bezier(0.2, 0, 0.38, 0.9)` | `cubic-bezier(0.4, 0.14, 0.3, 1)` |
| Entrance easing | `cubic-bezier(0, 0, 0.38, 0.9)` | `cubic-bezier(0, 0, 0.3, 1)` |
| Exit easing | `cubic-bezier(0.2, 0, 1, 0.9)` | `cubic-bezier(0.4, 0.14, 1, 1)` |

- Exit easing: "The element speeds up as it exits from view, implying that its departure from the
  screen is permanent."
- **Exception** (recallable elements, e.g. a side panel): use standard easing — "The panel leaves
  the view, but slows down as it exits, implying that it would come to rest just outside the view,
  and ready to be recalled."
- Canonical curve store: IBM motion package
  (`github.com/carbon-design-system/carbon/tree/main/packages/motion`); duration calculator: Motion
  Generator (`ibm.github.io/motion`). Both linked from the overview page.

### 3.3 Duration tokens (verbatim)

| Token | Usage | Value |
|---|---|---|
| `duration-fast-01` | Micro-interactions such as button and toggle | 70 ms |
| `duration-fast-02` | Micro-interactions such as fade | 110 ms |
| `duration-moderate-01` | Micro-interactions, small expansion, short distance movements | 150 ms |
| `duration-moderate-02` | Expansion, system communication, toast | 240 ms |
| `duration-slow-01` | Large expansion, important system notifications | 400 ms |
| `duration-slow-02` | Background dimming | 700 ms |

- "Motion's duration should be dynamic based on the size of the animation; the larger the change in
  distance (traveled) or size (scaling) of the element, the longer the animation takes."
- "Carbon uses a non-linear duration scale to achieve better perceived consistency across all
  distances."

### 3.4 Audit questions (verbatim highlights)

- Purposeful: "What problem is motion solving? Does it enhance the user's understanding of an action?"
- Responsive: "Do user actions receive immediate feedback that's seen and felt?" / "Do
  micro-interactions use `ease-out` on user input?" / "Do micro-interactions fall within a static
  duration ranging from **90–120 ms**?"
- Meticulous: "Did you use the appropriate easing curves?" / "Do related movements have a unified
  relationship with each other?" / "Is the motion effective across all screen sizes? Keep in mind
  that on mobile screens, subtle motions may be easily missed."
- Unobtrusive: "The best interface motion may go unnoticed, because it often keeps users engaged
  with their tasks. Is your motion frequently noticed by average users? If so, consider removing or
  minimizing it."
- Accessibility: "Always provide alternatives for interface state transitions. Consider simplified
  or reduced motion designs… Make sure there is always a way to communicate similar messages
  statically."

---

## 4. Nielsen Norman Group

Four articles, all accessed 2026-12-17 (citations #6–#9).

### 4.1 Response-time limits (*Response Times: The 3 Important Limits* — excerpt from ch. 5 of J.
Nielsen, *Usability Engineering*, 1993; web edition updated 2014)

- **0.1 s** — limit for the user feeling the system is "reacting instantaneously"; no special
  feedback needed. (2014 update: the limit for **direct manipulation** — e.g. a selected column
  highlighting.)
- **1.0 s** — limit for the "user's flow of thought" to stay uninterrupted; the delay is noticed but
  needs no special feedback.
- **10 s** — limit for keeping attention on the dialogue; beyond it, provide a percent-done
  indicator plus a clear way to interrupt.
- The reverse risk: "it is also possible for the computer to react so fast that the user cannot keep
  up with the feedback" — animations should be "timed according to a real-time clock rather than
  being timed as an indirect effect of the computer's execution speed."

### 4.2 Duration & motion characteristics (*Executing UX Animations*, published 2020-02-09)

- "the duration of most animations should be in the range of **100–500 ms**, depending on complexity
  and on how far the element is traveling."
- "look for the shortest time that an animation can take without being jarring. **It is far more
  common for animations to be too long than too short.**"
- Simple feedback (checkbox/toggle): "roughly **100 ms** (0.10 seconds)… feels **immediate** to
  users and creates the illusion of physically manipulating the object. 100 ms is at the lower end
  of perceivable motion."
- Substantial screen changes (a modal moving into view): "a duration of **200–300 ms** can be
  appropriate."
- "At **500 ms**, animations start to feel like a real drag for users — they become cumbersome and
  annoying. In most cases, a range of **100–400 ms** is appropriate, with **400 ms** being a very
  slow animation, to be used only for big movements across large screens."
- Enter vs exit: "animating objects appearing or entering the screen usually need a subtly longer
  duration than objects disappearing or exiting the screen: a popup window may take **300 ms to
  appear, but only 200 or 250 ms to disappear**."
- "Completely linear motion looks weird and unnatural to users." Borrow real-world
  accelerate/decelerate (skeuomorphism).
- Paths: "an **arc path often looks more natural than a diagonal path**, which ignores the
  regularity of the layout." Cartoon principle: "an object's movements look right in an animation if
  they *don't* follow the laws of physics." (Wile E. Coyote example.)
- Frequency: "the more frequent the animation, the more subtle and shorter you'll want it to be."
- Accessibility: hard color cuts/flashing can trigger seizures; parallax and scroll-jacking can
  cause dizziness (vestibular disorders); "you should respect those users who have set their browser
  or device to 'reduce motion' by removing animations."
- Spec discipline: an animation timeline must state durations "**in milliseconds, not frames**" and
  the easing curve per element, plus a noninteractive motion comp.

### 4.3 Purpose (*The Role of Animation and Motion in UX*, 2020-01-12)

- "Motion is most often appropriate as a form of *subtle* feedback for microinteractions, **rather
  than to induce delight or entertain users**."
- "surface-level delight (that quickly sours)" vs usability uses: clues about what the system is
  doing, signifiers for how elements behave, spatial metaphors for location in the information space.
- Four published jobs: **feedback** (motion makes feedback noticeable where change blindness would
  hide it — the Cuisinart cart-badge example), **state change** (mode transitions, loading),
  **spatial metaphor / navigation** (zooming in = deeper in the hierarchy, zooming out = higher;
  slide-over = moving forward in a process), **signifier** ("The direction (or other attributes) of
  the motion signifies the type of acceptable actions" — e.g. a card expanding up from the bottom
  signals pull-down-to-close).
- "when UI animations are subtle, unobtrusive, and brief, they can improve the user experience and
  can communicate feedback and state changes, prevent disorientation, and strengthen signifiers. But
  they should not be overused, as they can easily become overwhelming and distract users."
- Attention hijacking (flashing countdown clocks) is named a dark pattern.

### 4.4 Attention mechanics (*Animation for Attention and Comprehension*, 2014-09-21)

- Peripheral motion triggers a bottom-up attention shift; "elements that slide in or otherwise
  display a shift in position at any degree of speed will attract attention faster than elements that
  slowly fade into place."
- **Perceived animacy**: increasing speed, magnitude of position shift, and — "most importantly" —
  whether motion appears self-propelled all increase attention capture.
- "For an animation to effectively convey a cause-and-effect relationship between UI elements, the
  effect must begin **within 0.1 seconds** of the initial user action."
- Speed semantics: "**Slower transitions** are less likely to cause an attention shift and are thus
  less distracting… appropriate for animations indirectly triggered by the user"; "**Fast
  animations** are more likely to attract attention… suitable for important elements that users must
  attend to and act upon" and "are appropriate when users trigger the animation directly and are
  already focused on the element" — they "should not be jarring… nor displace any text that the user
  may still be reading."
- "just because you can implement an animation, it doesn't mean that you *should*." Repeatedly
  encountered animations "are roadblocks to content and lengthen the amount of time to complete a
  task."

---

## 5. Adobe Spectrum

Source: spectrum.adobe.com/page/motion/ (accessed 2026-12-17; citation #10).

**Caveat: the page itself states "Motion in Spectrum 2 is still being developed. There's currently a
dedicated working group of subject matter experts from across Adobe whose work will be added to
these guidelines."** This is the weakest and most provisional of the five sources — cite it for
directional semantics, not for numbers (it publishes none on this page).

- Foundation carried from Spectrum 1: "that motion is always purposeful, intuitive, and seamless."
- "No matter what, the usage of motion should be adding meaning to an experience. And, motion over
  large surface areas needs to support browser and system settings for reduced motion."
- Brand expression: "Just like tone in language, tone in motion can range from formal and direct to
  lighthearted and subtle."
- Categories: **directional** motion, **interaction** motion, and **wayfinding** motion (wayfinding
  still in development).
- Directional semantics (verbatim):
  - **Linear** — "indicates forward movement and a sentiment of progress"; the destination is
    "readily clear and minimally disruptive"; progress bars communicate determinate (finite)
    progress. Hover motion on a button: "Use this button option with motion sparingly, only on the
    most important action(s) on a page."
  - **Diagonal** — "indicates larger movement, and can be potentially disruptive… to emphasize that
    there's a switch in context happening, like linking out to a different view or destination."
  - **Clockwise** — "indicates a holding pattern that's repetitive and doesn't have clear forward
    momentum or progress. This is most often used for loading indicators"; progress circles =
    indeterminate (infinite) progress.
  - Custom animation should consider "RTL (right-to-left) languages and also how the meaning of
    motion might differ depending on cultural context."
- Interaction motion: "Motion shows users feedback that, when interacting with the UI, their actions
  are registering with a system… It also can help communicate meaning, or add emphasis that
  something is happening that requires attention."
- "A microinteraction is a single action (like a click, tap, or swipe) which triggers a response
  (like a transition or animation). In Spectrum 2, microinteractions offer moments of personality
  that are reflective of product branding."
- Published example: "the button scales down on the down state, emphasizing that something — the
  action of selecting — happened."

---

## 6. Cross-source convergence

✓ = stated on the cited page · ~ = adjacent/partial support · — = not stated.

| # | Claim | M3 | Apple | Carbon | NN/g | Spectrum |
|---|---|---|---|---|---|---|
| C1 | Linear motion looks mechanical/unnatural; every transition is eased | ✓ "stiff and mechanical" | ✓ realistic feedback | ✓ "strictly linear… unnatural" | ✓ "weird and unnatural" | ~ intuitive/seamless |
| C2 | Duration scales with distance/size of the change | ✓ size rule | — | ✓ dynamic duration | ✓ "how far the element is traveling" | — |
| C3 | Entrances are longer and land softer; exits accelerate | ✓ 500 vs 200 ms; accelerate ends at peak velocity | ~ brevity | ✓ entrance vs exit curves; exit implies permanent departure | ✓ 300 in / 200–250 out | — |
| C4 | Micro-feedback band ≈ 50–150 ms (Carbon audit band 90–120 ms; NN/g simple feedback ~100 ms) | ✓ short1–4 = 50–200 ms | — | ✓ 70/110/150 ms tokens; 90–120 ms audit | ✓ ~100 ms | — |
| C5 | Large/expressive transitions reach 400–1000 ms; ambient non-input motion is the longest category | ✓ long 450–600; extra-long 700–1000 "ambient… don't involve user input" | — | ✓ slow-01 400 ms, slow-02 700 ms | ~ 500 ms is the UI ceiling; 400 ms = very slow, large screens | — |
| C6 | Motion must have a stated purpose; restraint is the default | ✓ utility vs expressive sets | ✓ "Don't add motion for the sake of adding motion" | ✓ four audit questions | ✓ goal/frequency/mechanics questions | ✓ "adding meaning" |
| C7 | More frequent motion → shorter and more subtle | ✓ standard = quick utility | ✓ "avoid… interactions that occur frequently" | ~ unobtrusive | ✓ frequency rule | ~ "sparingly" |
| C8 | Springs/physics preferred over static curves | ✓ Expressive → "motion physics system, which uses springs"; easing system "no longer maintained" | ✓ realistic feedback; platform springs referenced | ✓ "obeying the physics of a light-weight material" | ✓ borrow real-world accel/decel | — |
| C9 | A reduced-motion / static alternative must exist | ~ (not on these pages) | ✓ "Make motion optional" | ✓ "always… communicate similar messages statically" | ✓ respect "reduce motion" | ✓ "support browser and system settings for reduced motion" |
| C10 | Caused motion must begin within 0.1 s of the action to feel causal | — | — | ~ 90–120 ms micro band | ✓ 0.1 s causality rule | — |
| C11 | Arcs read more natural than straight diagonals for travel | — | — | — | ✓ | — |
| C12 | Direction encodes meaning (forward = progress; diagonal = context switch; clockwise = holding/loading) | — | — | — | ✓ signifiers | ✓ the only system publishing this explicitly |

---

## 7. Mapping to `docs/ANIMATION-GUIDELINES.md` (v1)

### 7.1 Existing rules — evidence found

| Guidelines rule | Supporting evidence |
|---|---|
| §1 #6 "No linear tween anywhere" | C1 — all five systems; M3 Expressive's spring migration (C8) endorses §9's spring-first stance directly |
| §1 #2 Anticipation (reverse pre-move before a beat) | NN/g 4.2 cartoon principle: movement "looks right in an animation if they *don't* follow the laws of physics" — stylization is correct, not a bug; Apple's realistic-feedback rule motivates it |
| §1 #7 Arcs, not straight lines | NN/g 4.2: "an arc path often looks more natural than a diagonal path" |
| §1 #5 Follow-through / staggered ends | Carbon meticulousness: "Do related movements have a unified relationship with each other?"; NN/g 4.2: "different parts of a single object will have different animations" (Warby Parker morph) |
| §1 #9 Timing bands — snaps 4–8 f (133–267 ms), moves 10–18 f (333–600 ms), reveals 20–36 f (667–1200 ms) at 30 fps | Snaps and moves land inside the convergent UI window (C3/C4: NN/g 100–400 ms; Carbon 70–240 ms; M3 short–long). **Reveals (667–1200 ms) exceed the UI norms** — supported only by M3 long/extra-long ("large expressive transitions", "ambient") and Carbon slow tokens (400/700 ms). The evidence for exceeding the 500 ms UI ceiling is the *expressive* category, not microinteraction norms — see §7.3 |
| §4 Continuous camera drift | M3 extra-long band: ambient motion not tied to user input runs 700–1000 ms and is an explicitly sanctioned category |
| §7 ≥8 beats per 5 s; no gap ≥0.6 s | C7/C10: every beat is a fresh caused event; per-beat motion should be short ("far more common too long than too short") — dense short beats beat few long moves |
| §3 Static readability (silhouette at 30 % size) | C9 equivalents: Carbon "always a way to communicate similar messages statically"; Spectrum's reduced-motion rule for large-area motion |
| §9 `spring()` for anything with weight | C8 — M3 Expressive's migration to springs is now the official M3 direction |

### 7.2 Gaps — evidence-backed rules not yet in the guidelines (proposed additions)

1. **Curve direction per transition type** (C3): entrances use decelerate/entrance easing (fast
   start, gentle landing); exits use accelerate/exit easing (ending at peak velocity when departure
   is permanent — e.g. a shot wipe out); anything that *returns* (a caption that comes back) exits
   decelerating, implying rest off-screen. M3 pairs + Carbon entrance/exit curves + NN/g 300/200–250
   all agree.
2. **Duration scales with travel distance** (C2): the §4 parallax layers (0.25× / 0.6× / 1.0× /
   1.3×) mean foreground travel is longest — its motion should take proportionally longer "for a
   consistent sense of speed" (M3's phrase).
3. **One-line job per animation** (C6): Carbon's audit ("What problem is motion solving?") + NN/g's
   goal/frequency/mechanics questions as a pre-animation gate; decoration with no named job gets cut.
4. **0.1 s causality** (C10): any motion answering a beat word or narration cue must visibly begin
   within 100 ms of that cue.
5. **Directional semantics for staging** (C12, Spectrum): linear = progress, diagonal = context
   switch, clockwise = holding/loading — shot plans should make motion direction mean what the
   narration says.
6. **Reduced-motion equivalent** (C9): rendered video has no user setting, so the guidelines' §3
   silhouette rule is its stand-in — make frozen-frame readability an explicit critic check, as
   Spectrum requires a static path for large-area motion.
7. **Oscillation hygiene** (Apple visionOS): sustained oscillation near **0.2 Hz** is the sensitivity
   zone; the guidelines' emissive pulses run 0.5–1.5 Hz (above that zone) — keep amplitude low per
   Apple and never let a pulse drift toward 0.2 Hz.

### 7.3 Honest tensions (do not silently "fix")

- **NN/g's delight skepticism vs the product.** NN/g: motion is "most often appropriate as a form of
  subtle feedback… rather than to induce delight," and delight "quickly sours." Shorts Factory is
  100 % expressive content. Carbon's own taxonomy covers the difference: expressive motion is for
  "significant moments… when the movement itself conveys a meaning" — in a film, every beat is such
  a moment, and each is seen once per viewing. The UI restraint rules transfer to *within-beat*
  motion (short, one lead, unobtrusive), not to the film's expressiveness itself.
- **Apple "avoid motion on frequent interactions"** targets repeated gestures. A beat is not a
  repeated gesture — but the same-session repetition logic does bite on hook patterns: the hook's
  motion should not be the film's longest animation.
- **M3's easing system is "no longer maintained"** (springs are the direction). Cite M3 numbers as
  published-but-legacy; prefer spring parameters when porting to Remotion (guidelines §9 already
  does).
- **Spectrum's motion page is self-declared in development.** Cite its directional semantics; do not
  cite Spectrum for numbers — it publishes none.
- **NN/g's 500 ms "drag" ceiling is for UI feedback**, not content reveals; the §1 #9 reveal band
  (667–1200 ms) sits above it by design. If the owner rejects long reveals, the fallback band is
  Carbon slow-01 (400 ms) / M3 long (450–600 ms).

---

## 8. Citations (all accessed 2026-12-17)

1. Google — Material Design 3, "Easing and duration → Applying easing & duration."
   https://m3.material.io/styles/motion/easing-and-duration/applying-easing-duration
   (JS-rendered; text extracted from the live page.)
2. Google — Material Design 3, "Easing and duration → Tokens & specs."
   https://m3.material.io/styles/motion/easing-and-duration/tokens-specs
3. Apple — Human Interface Guidelines, "Motion."
   https://developer.apple.com/design/human-interface-guidelines/motion
   (page change log latest entry: 2025-09-09, Liquid Glass guidance.)
4. IBM — Carbon Design System, "Foundations → Motion → Overview."
   https://www.carbondesignsystem.com/building-blocks/foundations/motion/overview
   (legacy URL https://carbondesignsystem.com/guidelines/motion/overview/ redirects here.)
5. IBM — motion package (canonical easing-curve store):
   https://github.com/carbon-design-system/carbon/tree/main/packages/motion ; duration calculator
   "Motion Generator": https://ibm.github.io/motion/ (both linked from #4).
6. Nielsen Norman Group — "Response Times: The 3 Important Limits."
   https://www.nngroup.com/articles/response-times-3-important-limits/
   (excerpt from ch. 5 of J. Nielsen, *Usability Engineering*, 1993; web edition updated 2014.)
7. Nielsen Norman Group — "Executing UX Animations: Duration and Motion Characteristics"
   (2020-02-09). https://www.nngroup.com/articles/animation-duration/
8. Nielsen Norman Group — "The Role of Animation and Motion in UX" (2020-01-12).
   https://www.nngroup.com/articles/animation-purpose-ux/
9. Nielsen Norman Group — "Animation for Attention and Comprehension" (2014-09-21).
   https://www.nngroup.com/articles/animation-usability/
10. Adobe — Spectrum, "Motion." https://spectrum.adobe.com/page/motion/
    (page states Spectrum 2 motion guidance is still being developed.)

**Method note**: items 1–2 and 4 were fetched with a headless browser (JS-rendered sites; M3 token
tables do not render for plain text extraction); items 3 and 6–10 via page-text extraction. Frame
conversions in §7.1 use the guidelines' 30 fps reference (ms = frames ÷ 30 × 1000).
