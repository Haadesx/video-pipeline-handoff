ChatGPT said:

<<<HERMES_V1_ANALYSIS_START>>>

Assessment

Decision: the pilot's rendering infrastructure is sufficiently functional to proceed. The production design system, editorial composition, and quality gates are not yet mature enough to justify publishing it as the channel's reference standard.

The measured results establish that the factory can generate deterministic frames, synchronize narration and captions, produce correctly encoded audio, and complete a short render in approximately real time. They do not establish production-grade visual quality.

The distinction matters because further render-performance optimization is unlikely to improve the viewer's experience nearly as much as correcting the editorial and visual systems.

What the evidence establishes

Finding

Assessment

Caption plate at approximately y=630–774

Confirmed structural layout defect

166 single-word caption cues across 65.8 seconds

Confirmed stylistic problem for the intended presentation

44 px caption typography

Borderline at reduced playback resolution

90/90 WCAG AA contrast checks

Useful accessibility evidence, not proof of good composition

Narration at -14.89 LUFS, -1.9 dBTP

Already within a reasonable online-video audio target

Three scenes

Insufficient information to judge pacing without internal beat structure

60–77-second render

Operationally acceptable; not currently the limiting factor

Root cause

There are two separate failures.

Failure 1 — coordinate ownership.

Subtitles are a composition-level overlay but have been implemented inside a content-level coordinate system. Their position therefore inherits offsets that have no semantic relationship to subtitle placement.

The solution is to make subtitle positioning an invariant of the composition root.

Failure 2 — inappropriate default visual grammar.

Word timestamps have been promoted directly into rendered caption events.

That is an architectural mistake. Word-level alignment is useful timing metadata; it is not inherently a suitable presentation unit.

A professional subtitle system separates:

Transcript correctness.

Word-level timing.

Semantic phrase segmentation.

Subtitle layout.

Visual styling.

Delivery format.

The existing system appears to collapse steps 2–5 into one karaoke renderer.

The underlying issue is larger than captions

The factory currently demonstrates technical correctness, but its checks do not distinguish between:

A diagram that communicates a mechanism and a diagram that merely looks technical.

Meaningful movement and decorative movement.

A caption that is readable and a caption that visually competes with the explanation.

A scene that develops an idea and a scene that simply occupies time.

This is not a reason to build an elaborate automated aesthetic judge.

It is a reason to formalize objective production constraints while retaining editorial judgment where it is indispensable.

Netflix's timed-text guidance provides a useful external reference: a maximum of two lines, 42 characters per line for English, and up to 20 characters per second for adult content. The proposed specification will deliberately use shorter lines and lower preferred reading speeds because these videos contain technical diagrams that viewers must also inspect.
Partner Help Center
+1

Similarly, WCAG defines 4.5:1 contrast for ordinary text and 3:1 for large text, but contrast compliance alone says nothing about hierarchy, typography size after downscaling, or visual interference.
W3C
+1

Conclusion

Preserve HyperFrames, Kokoro, whisper.cpp, ffmpeg, and the existing deterministic capture process.

Do not introduce another animation engine or video-generation model.

Implement a centralized production specification, rebuild the pilot's caption presentation, restructure its editorial beats, and establish reproducible QA gates.

The target should be a polished, reusable technical-explainer production system, not merely a pilot that passes more tests.

One final distinction: no production specification can guarantee 100,000 views. Reach depends on subject selection, packaging, audience demand, distribution, click-through rate, and retention. The factory can control clarity, polish, consistency, and technical correctness. It cannot guarantee popularity.

<<<HERMES_V1_ANALYSIS_END>>><<<HERMES_V1_OPTIONS_START>>>
Decision

RECOMMENDED — Retain the current rendering stack and establish Production Design System v1.0 around it.

Implement seven coordinated contracts:

Caption contract: semantic phrase subtitles, with word alignment retained only as internal timing metadata.

Typography and composition contract: resolution-aware design tokens, safe areas, layout constraints, and legibility verification.

Motion contract: a small vocabulary of intentional transitions and emphasis behaviors.

Editorial contract: narration-driven visual beats with a clear explanation structure.

Audio contract: dialogue-first mixing with optional, restrained music.

QA contract: deterministic technical gates, negative controls, and a separate editorial review.

Pipeline contract: pre-render validation, render-time verification, and output-specific delivery validation.

Delivery decision

Use one canonical transcript and produce two distinct publishing configurations:

Output

Default

YouTube landscape 16:9

Clean picture plus independently switchable SRT subtitles

YouTube Shorts / social vertical 9:16

Burned-in semantic phrase captions

Optional branded landscape variant

Burned-in phrase captions using the same overlay component

Internal alignment data

Word timestamps retained in structured metadata, never displayed individually by default

Always preserve the ability to export accessible sidecar captions. YouTube supports separately uploaded subtitle tracks.
YouTube Help

Burned-in captions may also accompany an accessibility track, but that creates a potential double-caption experience when the viewer enables closed captions. Therefore, the clean master should remain the default for conventional landscape publishing.

Alternatives rejected

Replace GSAP/HTML with another rendering engine: not justified. The observed issues concern authoring and component contracts, not demonstrated engine limitations.

Use single-word karaoke for everything: rejected. It introduces unnecessary visual change, increases competition with diagrams, and makes narration timing dictate typography.

Make every scene continuously animate: rejected. Stillness is a valuable communication tool.

Make background music mandatory: rejected. Music is an editorial choice, not a quality prerequisite.

Use an LLM visual judge as the final publishing gate: rejected. It may identify suspicious frames, but should not be treated as a reliable, deterministic arbiter of professional taste.

Immediate priorities

The ordering should be:

Fix caption coordinate ownership.

Introduce phrase segmentation and dual export.

Implement typography, safe-area, and motion contracts.

Re-edit the pilot into meaningful visual beats.

Validate audio and add optional sound design.

Run automated QA and an editorial review.

Render speed improvements are lower priority unless subsequent measurements reveal a material bottleneck.

<<<HERMES_V1_OPTIONS_END>>>
<<<HERMES_V1_EXECUTION_START>>>

Hermes Mission — Technical Explainer Production System v1.0
Mission objective

Upgrade the existing local video factory into a reproducible, production-quality authoring and rendering system for faceless technical explainers.

The target aesthetic is clear, restrained, technically sophisticated, readable at reduced resolution, and suitable for professional YouTube publishing.

Treat the following values as the channel's initial production standards, not universal laws of video editing.

Enforce objective invariants automatically. Expose editorial heuristics as warnings or review requirements unless a genuine mechanical failure can be demonstrated.

Do not replace functioning infrastructure without evidence that it cannot meet the specification.

Preserve the existing pilot and generate a revised candidate separately.

A. Subtitle and caption specification
A1. Architecture

The canonical data flow must be:

Plain text
Approved Narration Script

          v
      Kokoro TTS

          v
  Word-Level Alignment

          v
 Semantic Phrase Grouper

          v
   Canonical Caption IR

    +-----+-------+

    v             v
 SRT/VTT      HTML/CSS
 Exporter      Renderer

    v             v
 Clean Video   Burned-In
 + Sidecar      Variants

Whisper.cpp may provide alignment and transcription verification, but the approved narration script remains the canonical text source.

Do not silently replace the approved script with speech-recognition guesses.

Retain word timestamps as internal metadata.

Default caption animation: NONE.

No individual word popping, scaling, bouncing, changing opacity, or receiving an animated rectangular highlight.

A2. Phrase segmentation

Landscape 16:9

Property

Production value

Preferred words per cue

4–9

Normal maximum

11 words

Preferred characters per line

24–36

Hard characters per line

36

Maximum lines

2

Preferred duration

1.4–3.8 s

Hard minimum duration

0.9 s

Hard maximum duration

5.0 s

Preferred reading speed

12–17 characters/s

Hard reading-speed ceiling

20 characters/s

Target inter-cue gap during continuous speech

0–2 frames

Maximum single-word cues

5% of cues, only when semantically justified

Portrait 9:16

Property

Production value

Preferred words per cue

3–7

Hard characters per line

23

Maximum lines

2

Preferred duration

1.2–3.2 s

Minimum duration

0.9 s

Maximum duration

4.5 s

Preferred reading speed

11–16 characters/s

Hard ceiling

20 characters/s

The duration ceiling must never justify dropping spoken words. If the transcript cannot fit, the script or segmentation requires editorial revision.

A single-word caption is legitimate when the narration genuinely consists of a standalone expression such as "Why?" It is not legitimate merely because the alignment system generated a timestamp for that word.

Segmentation algorithm

Apply the following priority order:

Sentence boundary.

Strong punctuation boundary.

Clause boundary.

Natural syntactic break.

Width and reading-speed constraints.

Timing feasibility.

Avoid splits between articles and nouns, adjectives and nouns, auxiliaries and verbs, or other tightly coupled language units.

Do not balance lines by splitting words or destroying grammatical structure.

Prefer one line when it fits.

For two-line captions, prefer visually balanced lines with the second line equal to or slightly longer than the first.

Do not place a one-word fragment on an otherwise unnecessary second line.

Timing

Set cue start from the first spoken word and cue end from the last spoken word, with bounded padding.

Preferred start: 0–80 ms before the first word.

Preferred end: 80–160 ms after the final word.

Hard alignment tolerance: 120 ms at cue start and 200 ms at cue end.

Never display two consecutive cues simultaneously.

Clamp adjacent cue boundaries to avoid overlap.

Quantize burned-in visibility to output frames.

Export sidecar timestamps in milliseconds.

Do not use a global rule that inserts artificial pauses between all cues.

Pilot-specific expectation

The present pilot contains approximately 166 word cues.

A reasonable first resegmentation should produce approximately 24–42 phrase cues depending on the narration and punctuation.

This range is a pilot regression expectation, not a permanent rule for every 66-second video.

The real invariants are semantic segmentation, completeness, readable duration, and synchronization.

A3. Caption typography and styling

Property

16:9

9:16

Font size

48 px

52 px

Weight

600

650–700

Line height

1.18

1.16

Maximum lines

2

2

Horizontal plate padding

24 px

22 px

Vertical plate padding

16 px

18 px

Corner radius

14 px

16 px

Text alignment

Center

Center

Text color

Near-white

Near-white

Use a stable, dark caption plate where necessary to guarantee contrast.

Recommended default:

Plate: opaque #080D18 or an equivalently dark, sufficiently opaque treatment.

Text: #F6F8FC.

No glowing outlines.

No colored per-word boxes.

No animated typography effects on ordinary dialogue.

The plate may disappear between genuinely separate spoken phrases, but should not blink during continuous narration.

Emphasis styles

Three capabilities may exist, but only one is enabled by default.

Style

Policy

No highlighting

Default for landscape and portrait

Word emphasis

Explicit creative override only; emphasize a semantically important word without karaoke sequencing

Rectangular word highlight

Disabled in v1.0

For creative emphasis, use a restrained static weight or color distinction, not animated word tracking.

Allow no more than one emphasized span per cue, and only when approved by the authoring system's editorial layer.

Do not infer emphasis solely from speech amplitude.

A4. Caption positioning

All coordinates below refer to full-resolution composition coordinates, not a nested content area.

Landscape 1920 × 1080
Illustrative layout, scaled to fit. The subtitle plate occupies a separate bottom zone owned by the composition root.

Required bounds:

Plain text
Frame:                   1920 × 1080
Outer safe margin:       96 px horizontal
Outer safe margin:       72 px vertical

Primary content:
    x = 96..1824
    y = 72..790

Caption area:
    x = 240..1680
    y = 820..984

Bottom caption clearance:
    >= 96 px

A one-line caption should remain bottom-aligned within the caption zone rather than vertically centered inside the entire frame.

The subtitle plate must have zero intersection with the principal diagram region.

Portrait 1080 × 1920
Portrait preview: the caption is elevated above the bottom interface region and kept clear of right-side controls.

Required bounds:

Plain text
Frame:                   1080 × 1920

Primary content:
    x = 72..960
    y = 180..1220

Caption bounding box:
    x = 96..872
    y = 1270..1530

Bottom clearance:
    >= 390 px

Reserved right-hand region
during lower-screen content:
    x >= 900

Maximum caption lines:
    2

These portrait bounds are conservative house defaults, not universal platform requirements. YouTube Shorts and other mobile interfaces can change their overlays, and UI placement differs by device.

Implement separate safe-area profiles per publishing destination and check final previews against actual platform chrome.

Do not produce the portrait version by mechanically cropping the center of a landscape composition.

Reflow the diagram, hierarchy, caption zone, and callouts.

Structural invariant

The caption layer must be a direct child of the composition root or of a root-owned overlay portal.

No content panel, transform, crop, or content-layer inset may control its placement.

Plain text
CompositionRoot
├── BackgroundLayer
├── ContentLayer
│   ├── Diagram
│   ├── Labels
│   └── Callouts
└── OverlayLayer
    ├── Captions
    └── OptionalBrandMarks

The overlay's coordinate space must be identical to the full composition.

B. Typography and layout system
B1. Type scale

Define the following initial tokens for 1920 × 1080:

Role

Size

Weight

Line height

Hero statement

104 px

700

1.04

Scene heading

76 px

700

1.10

Section heading

60 px

650

1.12

Primary explanation

46 px

500

1.22

Diagram node label

42 px

600

1.15

Secondary explanation

38 px

450

1.25

Smallest essential label

36 px

500

1.20

Caption

48 px

600

1.18

Do not put essential technical information in text smaller than 36 px in the landscape master.

At one-third linear resolution, 36 px becomes approximately 12 px, while 48 px becomes 16 px.

This is a pragmatic legibility floor, not a guarantee of readability on every display.

If material cannot fit without shrinking below the minimum, remove, divide, or sequence information rather than shrinking everything.

Font families

Use at most two font families:

One clean, contemporary sans-serif for narration-linked explanatory text.

One monospaced font for actual code, terminals, file paths, numerical states, or syntax.

Do not use monospaced type merely to signal that something is technical.

Use real font weights, not browser-synthesized bold.

Ensure fonts are locally available and loaded before Chrome capture.

B2. Text density

Element

Limit

Hero heading

2 lines, preferably 3–7 words

Section heading

2 lines maximum

Explanation block

3 lines maximum

Diagram node label

1–2 lines

Meaningful on-screen statements

Usually 1 primary, up to 2 secondary

Distinct explanatory text blocks

Maximum 3 concurrently

Code example

Prefer 3–6 readable lines; split larger examples

Target explanation lines of approximately 25–42 characters, subject to actual rendered width.

Do not apply a universal character count to code identifiers or mathematically necessary expressions; measure rendered width and legibility.

Do not introduce a full paragraph to the screen simply because it fits.

B3. Spatial grid
Plain text
Canvas:                 1920 × 1080
Outer horizontal margin: 96 px
Outer vertical margin:   72 px

Columns:                 12
Column gap:              24 px

Base spacing unit:        8 px

Component spacing:
Small:                   16 px
Medium:                  32 px
Large:                   48 px
Section:                 64 px

Maintain a clear hierarchy:

Main claim.

Primary diagram.

Supporting explanation.

Secondary metadata.

Only one of these may be visually dominant at any moment.

B4. Panel design and elevation

Recommended dark theme:

Plain text
Canvas background:   #0B1020
Raised panel:        #151F33
Secondary surface:   #1B2940
Primary text:        #F6F8FC
Secondary text:      #C5D1E2
Accent:              #65DBE7

Colors are design starting points. Their final combinations must still pass measured contrast.

Panel contract:

Border radius: 16–24 px.

Border: 1–2 px at native resolution, with stronger differentiation where essential.

Shadow: subtle, broad, low-opacity.

Maximum apparent elevation levels: 3.

Prefer spacing and contrast over decorative shadows.

Maximum independently framed panels: normally 3 per composition.

Avoid nested cards within nested cards unless nesting communicates a real hierarchy.

Use no glassmorphism behind essential text unless final composited contrast is verified.

Contrast

Primary and caption text: target at least 7:1.

Secondary text: at least 4.5:1.

Essential diagram lines and graphical boundaries: at least 3:1 against adjacent backgrounds.

Color must not be the sole indicator of distinct technical states.

The 4.5:1 and 3:1 accessibility minima are based on WCAG; 7:1 is an additional channel-design target.
W3C
+1

B5. Reduced-resolution verification

Every release candidate must be downscaled to 640 × 360.

Inspect representative and transition frames for:

Readable text.

Distinguishable diagram connections.

Recognizable node hierarchy.

No collapsed spacing.

No visually merged accent colors.

No essential content hidden by captions.

The checker can verify minimum type sizes and diagram-stroke sizes from source metadata.

However, a mandatory human legibility check remains necessary because the actual visual outcome also depends on font rendering, compression, contrast, content familiarity, and display characteristics.

C. Motion grammar
C1. Standard motion tokens

Motion

Duration

Easing

Small text entrance

180–260 ms

power2.out

Main element entrance

260–420 ms

power3.out

Element exit

160–240 ms

power2.in

Highlight change

120–220 ms

power2.inOut

Diagram connection draw

300–650 ms

power2.inOut

State transformation

350–650 ms

power2.inOut

Shared-element scene transition

350–500 ms

power2.inOut

Full-screen cut

0 ms

Instantaneous

These are house values.

A complex diagram build may consist of multiple sequential motions, each within the appropriate range.

Do not apply a 650 ms transition independently to every element in a 12-node diagram.

C2. Movement constraints

Maximum 2 independent major motion groups simultaneously.

Only 1 group should demand active attention.

Avoid translating major layout groups by more than 80 px unless the movement communicates a spatial relationship.

Use approximately 8–24 px translation for ordinary entrances.

Use opacity and modest translation for labels.

Avoid routine scale bounces.

Never animate unrelated background decorations merely to fill time.

For diagrams:

Maintain node positions once the viewer has formed a spatial understanding.

Animate state or connections, not the entire diagram, when possible.

Keep arrows and connectors visible long enough to understand directionality.

Avoid repeatedly resetting a diagram that the viewer needs to remember.

C3. Scene transitions

Default transition: hard cut.

Use shared-element motion when it communicates a real conceptual relationship, such as:

A dataset becoming a vector representation.

A workflow expanding into an architecture.

A request moving from a client to a server.

A highlighted component becoming the next scene's subject.

Do not use camera zooms, wipes, or complex transitions as general scene separators.

Restrict decorative scene transitions to zero by default.

C4. Text reveal cadence

Connect text revelation to the narration's semantic segments.

Primary claim appears no more than 200 ms before the relevant spoken clause.

Supporting text appears when introduced, not several seconds beforehand.

A diagram's key label may appear slightly before narration if necessary for orientation.

Do not reveal entire multi-step explanations at the beginning of a scene.

Do not reveal each spoken word separately.

After an important concept finishes building, prefer approximately 1.0–2.0 seconds of uninterrupted viewing, measured from completion of the final animation.

A complex diagram may need 2–4 seconds.

Those holds should overlap useful narration where possible, rather than extending the runtime with unnecessary silence.

C5. Stillness policy

Do not implement a hard rule requiring something to move every X seconds.

That would incentivize decorative animation and actively damage technical explanations.

Instead implement:

Warning if a composition presents no meaningful visual change for more than 6 seconds during active narration.

Review required if the interval exceeds 9 seconds.

An explicitly declared intentional_hold can justify longer stillness.

Holds must be supported by the narrative or by a sufficiently information-dense visual.

A static diagram being explained is not automatically a failure.

A mostly empty screen with narration continuing for 10 seconds is likely a failure.

The detector must distinguish intentional holds from accidental timeline inactivity.

D. Editorial and pacing specification
D1. Recommended 66-second structure

Do not preserve three scenes merely because the rendering pipeline was initially organized around three scenes.

Three implementation scenes can be acceptable if they contain multiple meaningful visual beats. Three visual states spanning 66 seconds would generally be a weak starting structure for this particular short technical explainer.

For the revised pilot, use six editorial sections and approximately 10–12 visual beats.

Recommended 66-second edit

1

2

3

4

5

6

0–5 s

	Hook — one intriguing contradiction or result

5–13 s

	Problem — establish what needs explaining

13–34 s

	Mechanism — build the core explanation

34–52 s

	Example — show the mechanism operating

52–61 s

	Payoff — resolve the original question

61–66 s

	Close — memorable takeaway

This timeline is specific to the pilot-length format and should not be enforced blindly across unrelated subjects.

Visual beat definition

A visual beat is a meaningful change in information or focus.

Examples include:

Introducing a claim.

Revealing a new diagram component.

Demonstrating causation.

Comparing two technical outcomes.

Showing a failure mode.

Revealing the conclusion.

Changing a background color or moving an irrelevant ornament does not count as a visual beat.

For a 60–90-second technical explainer:

Target approximately 9–14 meaningful visual beats.

Favor beat durations of roughly 4–9 seconds.

Permit longer holds for genuinely complex explanatory visuals.

Avoid treating every spoken sentence as a compulsory scene transition.

These are editorial targets and should produce review warnings, not automatic release failure solely from counting.

D2. Diagram build versus immediate appearance

Build a diagram when:

The viewer needs to understand relationships forming.

Sequence matters.

Information depends on a previous step.

The explanation concerns flow, causality, or transformation.

Prefer 2–5 meaningful build stages.

Show a diagram immediately when:

The overall structure must be understood before discussing details.

The narration refers to an already-established system.

Step-by-step construction would waste time.

The visual comparison requires simultaneous context.

For example, a distributed-systems architecture can appear as an overview and then receive sequential focus highlights.

A request lifecycle may be more effective when built step by step.

Do not animate a chart bar by bar simply because the animation engine supports it.

D3. Professional explainer versus amateur explainer

The distinguishing feature is not motion density or the sophistication of the rendering engine.

Amateur tendency

Professional alternative

Starts with generic context

Starts with a specific curiosity, consequence, or contradiction

Narration explains everything while visuals decorate

Visuals carry part of the explanation

Every word receives animation

Attention changes at semantic boundaries

All scenes use identical pacing

Pacing follows information complexity

Diagrams show labels without mechanisms

Diagrams demonstrate relationships and transformations

Technical detail is equated with complexity

Complexity is selectively revealed

Conclusion repeats the introduction

Conclusion changes the viewer's understanding

Production polish replaces a useful idea

Production polish supports a useful idea

A professionally produced video with a weak idea can still underperform.

Topic selection, audience relevance, title, thumbnail, and the opening promise deserve separate consideration after the production factory is stable.

D4. Narration constraint

For this format, favor approximately 130–160 spoken words per minute, with naturally varying cadence.

The current 166 words across 65.8 seconds corresponds to approximately 151 words per minute, which is reasonable.

Do not automatically speed up Kokoro to improve perceived energy.

If an explanation feels slow, first inspect redundant writing, excessive setup, and unproductive holds.

If it feels overwhelming, reduce simultaneous information before slowing the entire video.

E. Audio specification
E1. Loudness

Use the following initial online-video house targets:

Measurement

Target

Final mix integrated loudness

-15 LUFS

Allowed final range

-16 to -14 LUFS

True peak ceiling

-1.0 dBTP

Preferred true peak target

-1.5 dBTP

Stereo output

AAC, 48 kHz

Spoken dialogue

Clearly dominant over music and effects

These values are channel delivery targets, not an assertion that YouTube requires exactly -15 LUFS.

For reference, the EBU R128 broadcast standard specifies -23 LUFS; web-video delivery practices often use a different operating target. FFmpeg's loudnorm and ebur128 facilities support the required measurement workflow.
EBU Technology & Innovation
+1

The current narration measurement of -14.89 LUFS and -1.9 dBTP is acceptable under the proposed policy.

Do not process it aggressively merely to make the number equal -15.00.

E2. Music policy

Music is optional, not mandatory.

A 66-second explainer with no music does not automatically sound unfinished.

A well-spoken, well-edited narration over clean, deliberate visual design may benefit from silence and minimal sound design.

When music is used:

Select licensed, instrumental material.

Avoid vocals beneath narration.

Avoid prominent rhythmic elements that compete with technical explanations.

Prefer subtle textures, low-density electronic arrangements, or minimal ambient beds.

Avoid constant bass-heavy energy and artificial cinematic impacts.

Recommended operational mix:

Condition

Music level

Narration active

Approximately 14–20 dB below dialogue, measured over comparable windows

Short deliberate narration gap

May rise by approximately 3–6 dB

Intro/outro without dialogue

May rise further if editorially appropriate

Important technical statement

Music may fade entirely

Voice intelligibility compromised

Reduce or remove music

Do not use integrated LUFS alone to validate music ducking. Compare speech and music stems over common windows.

Prefer sidechain-controlled gain reduction with smooth attack and release, followed by listening verification.

Suggested starting envelope:

Attack: approximately 100 ms.

Release: approximately 500 ms.

Avoid audible pumping between individual words.

Duck by phrase or speech region, not by every short phonetic gap.

E3. Silence policy

Do not fill all silence automatically.

Silence can communicate:

A meaningful realization.

The completion of a diagram.

A transition in the argument.

A deliberate final thought.

For automatic QA:

Unexpected opening silence over 0.5 s: fail unless declared.

Unexpected ending silence over 0.75 s: fail unless declared.

Undeclared interior silence over 1.2 s: review/fail according to the segment's expected audio.

Explicitly declared intentional silence: permitted.

Abruptly cut speech or musical tails: fail editorial/audio review.

Measure speech-aware gaps using the narration stem. Music in the final mix can conceal a missing narration segment, so full-mix silence detection alone is insufficient.

E4. Sound effects

Sound effects should communicate meaningful actions.

Suitable uses include:

A successful connection.

A state change.

A failed operation.

A diagram transformation.

A significant conceptual reveal.

Do not attach a whoosh or click to every entrance.

For the first pilot, a restrained design using no music and two or three purposeful effects could be preferable to an arbitrary continuous music bed.

F. Automated quality-assurance specification
F1. QA philosophy

Divide QA into three categories:

Hard gates: measurable defects that must block publication.

Warnings: suspicious patterns that require inspection but may be artistically legitimate.

Editorial approvals: subjective decisions that software should not falsely certify.

Negative controls must be tested against the validator itself. A negative control passes the test suite only when the intentionally broken fixture is correctly rejected.

Do not run destructive mutations against the canonical pilot or master output. Generate isolated test fixtures.

F2. Required hard gates

ID

Gate and pass threshold

Implementation

Negative control

Q01

Landscape 1920×1080, CFR 30 fps, expected codec/pixel format, no missing frames

ffprobe

Inject wrong dimensions or 29.97 fps

Q02

Rendered frame count matches timeline duration at 30 fps within 1 frame

ffprobe + timeline manifest

Truncate output by 10 frames

Q03

Caption box fully inside configured safe area at all sampled times

DOM getBoundingClientRect

Apply inherited 250 px bottom inset

Q04

Caption box never intersects protected content bounds

DOM geometry

Move diagram into subtitle zone

Q05

No essential text below defined font-size minimum

DOM computed style

Change a diagram label to 24 px

Q06

No text bounding boxes clipped or outside visible viewport, except declared transitions

DOM geometry

Position title beyond right edge

Q07

Essential text contrast ≥4.5:1 and primary/caption target ≥7:1

DOM computed colors and compositing checks

Change foreground to low-contrast gray

Q08

Essential diagram markers achieve ≥3:1 contrast

DOM/SVG color inspection

Replace an arrow with a low-contrast stroke

Q09

Subtitle lines ≤2 and character limits respected

Caption IR validator

Insert a 3-line, 55-character caption

Q10

Cue reading speed ≤20 characters/s, duration within policy

Caption IR validator

Force a 45-character cue into 0.8 s

Q11

Normalized cue text sequence matches approved transcript exactly

Text normalization and ordered-token comparison

Delete a spoken phrase

Q12

Cue start/end alignment within configured tolerances; no overlaps

Caption IR + word timings

Shift one cue forward by 500 ms

Q13

Single-word cues ≤5% for ordinary prose and all exceptions annotated

Caption IR validator

Restore the 166-cue karaoke output

Q14

No caption opacity/visibility flicker outside intended cue boundaries

Timeline event inspection

Toggle caption visibility every 2 frames

Q15

Final integrated loudness between -16 and -14 LUFS

FFmpeg loudness analysis

Attenuate final mix by 6 dB

Q16

Maximum true peak ≤-1.0 dBTP

FFmpeg true-peak analysis

Generate an over-limited test mix

Q17

No undeclared leading/trailing silence beyond limits

silencedetect on narration stem

Insert 2 seconds of silence at start

Q18

No undeclared interior narration gap >1.2 s

Stem analysis + editorial annotations

Remove 1.5 seconds of narration

Q19

All declared media resources exist; fonts loaded before capture

Pre-render DOM/resource audit

Remove the primary font or image

Q20

No production capture contains a failed asset placeholder or fallback state

DOM validation + asset manifest

Substitute a missing-image placeholder

Q21

No unintended full-black interval ≥0.3 s

blackdetect

Insert 0.5 seconds of black frames

Q22

Burned-in subtitles remain in the same root coordinate system throughout the render

DOM snapshots at cue and scene boundaries

Apply a transform to the parent overlay

Q23

If a music stem exists, speech-active intervals comply with the configured voice/music level relationship

Stem-level windowed analysis

Increase music by 12 dB under dialogue

Q24

Final delivered assets contain required video, audio, and caption files according to publishing preset

File manifest validation

Omit the sidecar SRT from the landscape export

Caption checks should inspect all cues, not just selected ones.

Layout checks should inspect animation boundaries, caption change boundaries, scene boundaries, and regular samples between those events.

For the current 65.8-second pilot, inspecting every fifth output frame plus all semantic boundaries is a reasonable first implementation.

For violations involving narrow transient states, inspect the intermediate frames around the reported boundary before declaring success.

Important testing distinction

The existing 90/90 contrast result should remain part of the suite, but it cannot replace collision detection, geometry validation, or checking the final composited frame.

A source color may satisfy contrast requirements while the final rendering places it over a gradient, image, or translucent layer that destroys readability.

F3. Motion and editorial warnings

The following are not universal release blockers.

ID

Warning threshold

Detection

Negative control

W01

No meaningful visual change for >6 s during active narration

Beat manifest / DOM state events

Remove all beat events for 8 s

W02

Visual inactivity >9 s without an intentional-hold annotation

Manifest + event inspection

Create an unannotated 10 s hold

W03

More than 2 major motion groups active simultaneously

GSAP/timeline metadata

Trigger 4 independent group entrances

W04

An ordinary entrance/exit is outside the configured timing ranges

Animation metadata

Set text entrance to 900 ms

W05

More than 3 independently framed panels at once

Semantic component registry

Insert 6 floating panels

W06

A visual beat has no meaningful information-state change

Beat metadata plus review

Add a decorative-only beat

W07

A 66 s pilot contains fewer than 8 or more than 15 declared meaningful beats

Editorial manifest

Replace its beat map with 3 or 25 beats

W08

Important explanatory information appears substantially before its narration cue

Narration linkage metadata

Reveal a final answer 5 s early

W09

An essential diagram state receives less than 0.8 s of stable presentation

Timeline metadata

Replace the diagram immediately after its build

W10

An unexplained transition uses decorative motion instead of a cut

Scene transition metadata

Add a random wipe between unrelated concepts

W06 requires human interpretation of whether a purported information change is meaningful. Do not invent an automatic classifier and call it definitive.

W07 is a pilot-specific cadence expectation. It must not become an arbitrary restriction on long-form videos.

F4. FFmpeg inspection commands

Use these as reference commands; integrate their outputs into a machine-readable validation report.

Stream and frame verification

Bash
ffprobe -v error \
  -count_frames \
  -show_entries \
  stream=index,codec_type,codec_name,width,height,avg_frame_rate,pix_fmt,nb_read_frames \
  -show_entries format=duration \
  -of json output.mp4

Verify timebase, reported duration, frame count, and actual rendered timeline manifest are mutually consistent.

Loudness and true peak

Bash
ffmpeg -hide_banner \
  -i output.mp4 \
  -af "ebur128=peak=true" \
  -f null -

Parse the integrated loudness and true-peak results. Do not confuse sample peak with true peak.

Silence detection

Bash
ffmpeg -hide_banner \
  -i narration.wav \
  -af "silencedetect=n=-40dB:d=0.5" \
  -f null -

Use narration-stem silence detections with the approved speech and intentional-pause timeline to determine which gaps violate policy. The threshold is a starting point and may need calibration for the voice material.

Unintended black frames

Bash
ffmpeg -hide_banner \
  -i output.mp4 \
  -vf "blackdetect=d=0.3:pix_th=0.05" \
  -an -f null -

Declare intentional black transitions in the timeline. Reject unapproved detections.

Frozen-image inspection

Bash
ffmpeg -hide_banner \
  -i output.mp4 \
  -vf "freezedetect=n=-60dB:d=6" \
  -an -f null -

Treat freezedetect as supporting evidence, not a direct editorial-quality gate. Deliberate static diagrams are valid, and subtle animations may defeat frame-freeze detection without constituting meaningful progress.

FFmpeg provides the relevant loudness, silence, freeze, and black-frame filters.
FFmpeg
+1

F5. Caption DOM test

Implement a root-relative geometry test.

Conceptual contract:

JavaScript
function validateCaption(caption, root, safeArea) {
  const box = caption.getBoundingClientRect();
  const frame = root.getBoundingClientRect();

  const relative = {
    left: box.left - frame.left,
    right: box.right - frame.left,
    top: box.top - frame.top,
    bottom: box.bottom - frame.top,
  };

  return (
    relative.left >= safeArea.left &&
    relative.right <= safeArea.right &&
    relative.top >= safeArea.top &&
    relative.bottom <= safeArea.bottom
  );
}

For the landscape profile, the bounding box must remain inside the defined caption zone.

For the portrait profile, use its separate caption zone.

Additionally assert that caption elements do not inherit unintended layout transforms or offsets from content containers.

Do not rely exclusively on the presence or absence of a CSS property; validate the actual resulting geometry.

F6. Negative-control test suite

Create a dedicated QA fixtures directory.

Every hard gate must have at least one failing fixture.

The suite passes only if:

A known-valid fixture passes.

The injected-defect fixture fails.

The failure identifies the correct rule.

The report identifies the offending timestamp, component, or asset.

The original valid fixture remains unchanged.

A validator that reports success for every input is itself a failed validator.

For the caption system, the two highest-priority negative controls are:

Reintroducing the 250 px coordinate-system offset.

Reintroducing one-word karaoke captions across the full narration.

Both must be rejected by the new release gates.

G. Pipeline changes
G1. Single-source design tokens

Centralize visual constants in a versioned production preset.

Example conceptual structure:

YAML
production_spec_version: "1.0"

video:
  fps: 30
  landscape:
    width: 1920
    height: 1080
  portrait:
    width: 1080
    height: 1920

captions:
  default_mode: phrase
  karaoke_enabled: false

  landscape:
    max_lines: 2
    max_chars_per_line: 36
    font_px: 48
    safe_box: [240, 820, 1680, 984]

  portrait:
    max_lines: 2
    max_chars_per_line: 23
    font_px: 52
    safe_box: [96, 1270, 872, 1530]

  min_duration_s: 0.9
  max_chars_per_second: 20

typography:
  hero_px: 104
  scene_heading_px: 76
  body_px: 46
  essential_min_px: 36

contrast:
  primary_target: 7.0
  body_min: 4.5
  meaningful_graphics_min: 3.0

motion:
  simultaneous_major_groups_max: 2
  idle_warning_s: 6
  idle_review_s: 9

audio:
  integrated_lufs: -15
  tolerance_lu: 1
  max_true_peak_dbtp: -1.0

The production preset should be schema-validated and immutable for a particular render.

Record the exact preset version in output metadata.

G2. Component contracts

Each rendering component should expose a small, explicit contract.

Caption component

Owns:

Caption typography.

Caption placement.

Safe-area enforcement.

Phrase visibility.

Caption plate treatment.

Must not own:

Transcript generation.

Word alignment.

Scene layout.

Editorial phrase decisions.

Diagram component

Owns:

Node layout.

Connection geometry.

Semantic state changes.

Layout/collision metadata.

Readable labels.

Must not assume:

The entire composition is available.

The caption zone can be used.

All diagram states must animate.

Scene component

Owns:

Composition of content.

Beat timeline.

Relevant narration references.

Declared transitions.

Intentional holds.

Must not override global caption geometry.

G3. Pre-render lint

Introduce a mandatory authoring preflight before launching expensive Chrome capture.

It should validate:

Design-token compliance.

Scene duration arithmetic.

Narration alignment completeness.

Caption segmentation and timing.

Font availability.

Component bounds.

Safe-area constraints.

Declarative motion metadata.

Media references.

Publishing-target requirements.

Preflight must block known-invalid compositions before attempting the 1,975-frame render.

G4. Render-time verification

The deterministic capture pipeline should expose inspectable state at selected timestamps.

At minimum, emit:

Plain text
frame timestamp
scene identifier
editorial beat identifier
active semantic components
component bounding boxes
active animations
caption identifier
caption bounding box
caption text
intentional hold state

Use this data for geometric validation and reproducible diagnostics.

Avoid attempting to reconstruct every semantic event from raw video pixels when the renderer already knows the component state.

Raw-frame analysis remains useful for detecting discrepancies between declared state and actual output.

G5. Post-render validation

After muxing, verify the actual deliverable:

Encoded stream properties.

Duration and frame count.

Audio levels.

Required media tracks.

Caption artifact validity.

Unexpected silence.

Black-frame defects.

Representative final-composite images.

Correct publishing preset.

The authoring checker must not be allowed to claim publication readiness based only on the HTML source.

G6. What must not be automated

Do not give the automated system final authority over:

Whether the video's idea is worth watching.

Whether the hook creates genuine curiosity.

Whether a diagram is conceptually accurate.

Whether the narration feels natural.

Whether the pacing feels engaging rather than merely active.

Whether music improves the result.

Whether the visual hierarchy supports understanding.

Whether a title or thumbnail makes an honest, compelling promise.

Models may assist with these judgments, generate alternatives, or identify likely weaknesses.

They should not silently certify creative quality based on arbitrary numeric scores.

H. Implementation strategy for Hermes
Step 1 — Inspect and isolate

Inspect the current pilot's project files, caption renderer, timeline representation, authoring checks, audio pipeline, and output artifacts.

Confirm:

The exact ancestor responsible for the 250 px caption offset.

Whether caption events are generated directly from word timestamps.

Where typography constants currently live.

Whether content panels and captions share coordinates.

Whether scene/beat metadata is available.

Which checks operate on source DOM versus rendered output.

Preserve the existing baseline.

Do not refactor working infrastructure unrelated to the identified defects.

Step 2 — Correct the caption subsystem

Mount the caption overlay in the composition-root coordinate space.

Introduce a canonical caption intermediate representation containing:

Plain text
cue_id
start_time
end_time
text
lines
word_ids
semantic_boundary
emphasis_spans
layout_profile

Implement phrase segmentation and output adapters for SRT and burned-in rendering.

Retain word timestamps for alignment.

Disable the original single-word renderer in the default preset without deleting its underlying timing information.

Validate both negative controls before continuing.

Step 3 — Introduce the design system

Implement typography, spacing, color, elevation, safe-area, and layout tokens.

Update existing components to use them.

Enforce minimum text sizes and root-relative bounds.

Add pre-render DOM snapshots for geometry validation.

Do not perform a wholesale visual redesign before the new tokens can be verified in a representative scene.

Step 4 — Introduce motion contracts

Add declarative metadata to GSAP timeline events where needed for inspection.

Standardize common entrance, exit, emphasis, and diagram-build primitives.

Remove unrelated decorative animation from the pilot.

Preserve purposeful movements that already communicate the subject effectively.

Ensure ordinary scenes default to cuts.

Step 5 — Re-edit the pilot

Rework the 65.8-second video around the six-section editorial structure.

Use approximately 10–12 meaningful visual beats.

Preserve technically correct and effective existing material.

Do not invent an unrelated narrative merely to satisfy the beat count.

Make the main technical mechanism visually demonstrable.

Ensure the hook, explanation, worked example, and payoff form one coherent argument.

If the existing script lacks a genuine example or a clear conclusion, revise the script and regenerate narration before attempting to solve the issue with animations.

Step 6 — Validate audio

Measure the existing narration against the specified target.

Since the reported baseline is already acceptable, avoid unnecessary normalization.

Produce an initial voice-led version.

Optionally produce one restrained musical alternative for editorial comparison, using licensed local material.

Do not make the musical version the default without listening-based evidence that it improves the explanation.

Step 7 — Implement QA and negative controls

Implement the Q01–Q24 hard gates and relevant warnings.

Where a rule depends on existing renderer metadata, extend the metadata representation rather than building a fragile computer-vision approximation.

Generate isolated negative-control fixtures.

Prove that the caption inset and single-word karaoke regressions are rejected.

Produce a machine-readable QA report.

Step 8 — Produce release candidates

Render:

Clean 1920×1080 video.

Matching SRT.

Burned-caption 1920×1080 inspection variant.

Reflowed 1080×1920 vertical variant, if the content supports portrait delivery without loss of explanatory clarity.

Downscaled 640×360 inspection version.

QA reports and representative frame samples.

The portrait version must not be generated by an unreviewed crop.

If the video does not translate well to portrait without substantial redesign, report that limitation rather than shipping a compromised version.

Step 9 — Editorial review

Run an internal review across four questions:

Comprehension: Can a technically interested viewer understand the mechanism without rereading or pausing at routine explanation points?

Visual attention: Does the video consistently direct attention to the information currently being discussed?

Narrative: Does the opening establish a question that the ending meaningfully resolves?

Polish: Are there any moments where the visual design, timing, sound, captions, or diagram quality visibly resembles an unfinished template?

Use adversarial reviewers if useful, but require timestamped, evidence-backed findings.

Do not equate agreement among LLM reviewers with objective production quality.

The release candidate should not publish automatically merely because all mechanical tests pass.

I. Required acceptance evidence

Hermes must report back with:

Deliverable

Evidence required

Caption root fix

Before/after geometry and captured frames

Phrase segmentation

Original cue count, revised count, duration/reading-speed distribution

Typography system

Token file, DOM audit, 360p legibility samples

Motion system

Timeline event audit, overlaps, long-hold report

Editorial revision

Beat map with timestamps and explanation purpose

Audio

Integrated LUFS, true peak, speech-gap report, optional music comparison

QA suite

Gate results and negative-control rejection evidence

Publishing outputs

Exact files, dimensions, duration, caption formats

Remaining concerns

Timestamped defects, not generic quality scores

Record validation evidence separately from claims about subjective visual quality.

Do not report a rule as implemented merely because its configuration value exists. Demonstrate that the checker actually enforces it.

Stop conditions

Stop the relevant workstream and report rather than continuing speculative changes if:

HyperFrames cannot expose or render stable root-relative coordinates as assumed.

The available alignment output is too inaccurate to support phrase timing.

The required font or media assets cannot be rendered deterministically.

An existing component's behavior contradicts the proposed metadata model in a material way.

Meeting an automatic rule would clearly damage narration accuracy or explanatory clarity.

A required change would affect unrelated projects or system-level configuration beyond the authorized factory scope.

Routine project-local implementation, testing, refactoring, and reversible dependency changes may continue autonomously.

Do not publish to YouTube, purchase assets, change external accounts, or overwrite approved masters without the operator's authorization.

Final acceptance standard

The revised pilot is technically releasable only when:

All applicable hard QA gates pass.

Every applicable negative control is correctly rejected.

The structural caption displacement is eliminated.

Word-level karaoke is absent from the default preset.

The frame, audio, subtitle, and geometry outputs are reproducible.

The release artifacts satisfy their intended format contracts.

Editorial review does not identify unresolved comprehension or presentation defects.

A technically releasable video is not automatically approved for publication.

The final report must distinguish technical release readiness, editorial readiness, and actual publishing authorization.

Final consultant judgment

The largest improvement available is not a more sophisticated animation engine or a more powerful model.

It is a change in the unit of production.

The current factory appears to think in terms of scenes, frames, and word timestamps.

The upgraded factory should think in terms of claims, explanations, visual states, and meaningful transitions, then compile those into scenes, animation events, subtitles, and frames.

That is the architectural distinction worth implementing.

The immediate objective is not to make every second visually busy. It is to make every second communicate something useful, with enough restraint that the viewer can understand it.

Ship the six-section, approximately 10–12-beat pilot as the reference implementation. Preserve the existing deterministic engine. Establish the production specification and its negative-control suite before scaling the factory to additional videos.

<<<HERMES_V1_EXECUTION_END>>>
<<<HERMES_V1_RESPONSE_END>>>