ChatGPT said:

<<<HERMES_V1_ANALYSIS_START>>>

Production assessment: voice, storytelling, sound, and editorial strategy
Executive judgment

The operator's rejection is justified. The rendering system is producing technically correct videos without a sufficiently directed performance or compelling editorial premise.

There are four distinct problems:

Narration: Kokoro is being used as a text reader rather than a voice performer.

Writing: The script explains an event but does not make the viewer care about its consequences.

Sound: The absence of an intentional soundtrack or sonic punctuation leaves the visuals carrying nearly all the emotional information.

Editorial selection: A generic retry-loop explanation is weaker than a specific, surprising experiment drawn from the operator's real engineering work.

These problems should not be collapsed into a single TTS-model replacement project.

The immediate production recommendation is to retain the existing deterministic video renderer, evaluate two expressive local TTS candidates against a properly directed Kokoro baseline, and move the channel toward evidence-driven engineering stories.

The most promising first episode is:

“My AI Generates 600 Tokens a Second. So Why Isn't It My Smartest Agent?”

This premise must be supported by a fresh, reproducible comparison before publication. Its advantage is that it connects an unusually fast local model to a much more interesting question: whether inference speed translates into useful autonomous work.

Important measurement correction

The reported RMS measurements contain a consistency problem.

If the three scenes partition the same audio signal, with no change in gain or processing, the full-file RMS cannot exceed the RMS of every constituent scene.

Yet the supplied figures are:

Full file: −15.01 dB

Scene 1: −22.343 dB

Scene 2: −22.307 dB

Scene 3: −22.356 dB

This is mathematically impossible for an exhaustive partition of the same samples.

The likely explanations include measuring different stages (narration stem versus normalized final export), different channel handling, or an RMS calculation error.

Resolve this discrepancy before treating the numerical baseline as authoritative.

More importantly, the 0.05 dB scene-level spread does not prove emotionally flat delivery. A skilled narrator can sound alarmed, skeptical, or relieved at almost identical RMS levels. Emotion is carried primarily by intonation, timing, articulation, emphasis, and context—not overall amplitude.

Similarly, a reported 94.3 dB dynamic range may mostly describe the difference between speech and digital silence.

The diagnosis of flat delivery is supported by the operator's listening judgment and the reported uniform pacing, but not conclusively by these RMS statistics.

A. Voice performance
1. Ranking local TTS options

The ranking below prioritizes suitability for expressive, single-speaker technical narration on a 32 GB M2 Max, not generic model leaderboard position.

Performance is expressed as RTFx = generated audio duration ÷ synthesis wall time. Thus 2× produces audio twice as fast as real time, while 0.5× takes twice the audio duration.

Published Mac measurements below come from an independent May 2026 Apple M4/16 GB benchmark. They are reference points, not measurements of the operator's M2 Max. Model variants and backends matter substantially.
GitHub

Rank

Engine

Expressiveness

Setup

Published Mac RTFx

1

Qwen3-TTS 1.7B CustomVoice

Very high; natural-language direction

Medium–high, MLX

Not independently established for this exact variant

2

Chatterbox Original

High; adjustable exaggeration

Medium, MPS/MLX

~0.5×

3

Chatterbox Turbo

High; expressive tags, fast generation

Medium, MPS/MLX

~1.1×

4

Kokoro-82M

Moderate; mainly text and speed driven

Already installed

~13.8×

5

Orpheus 3B

High potential; emotive and nonverbal tokens

High on Mac

Not reliably established

6

Dia 1.6B

High for dialogue and dramatic exchanges

High; Mac support requires investigation

Not reliably established

7

StyleTTS2

Moderate–high; style-focused architecture

Medium–high

~3.8× CPU

8

Pocket TTS

Good natural speech; limited direct emotion steering

Low

~8.8× CPU

9

XTTS-v2

Useful reference-conditioned delivery

Medium

~2.0× MPS

10

F5-TTS

Strong reference-style transfer

Medium–high

≤0.1× in cited Mac test

There are consequential qualifications.

Qwen3-TTS officially supports an instruct parameter on its CustomVoice models, making it especially appropriate for differentiating urgency, explanation, and resolution through explicit language. The 1.7B VoiceDesign variant can also generate a reusable narrator identity from a description. The official reference implementation emphasizes CUDA, but community MLX implementations exist. Their numerical performance must be verified locally.
GitHub
+1

Chatterbox Original exposes exaggeration and cfg_weight, with the project's own guidance suggesting approximately 0.7 exaggeration and 0.3 guidance weight for more dramatic delivery. Turbo instead supports explicit nonverbal tags such as [sigh], [gasp], and [chuckle]. The upstream Chatterbox project announced that it was no longer maintained as of August 2026; its MIT-licensed code remains available.
GitHub
+1

Orpheus supports explicit emotional/nonverbal tags, but a credible M2 Max production benchmark is missing. Dia's original implementation was principally demonstrated on CUDA hardware and is more appropriate for conversation than controlled single-narrator exposition.
GitHub
+1

Commercial licensing matters: F5-TTS's official pretrained weights are CC-BY-NC, and XTTS-v2 uses the Coqui Public Model License. Neither should become the commercial channel's default without reviewing applicable rights. StyleTTS2 pretrained weights also carry voice-use and disclosure conditions.
GitHub
+2

The decision: test three engines, not ten

Select these candidates:

Kokoro: Controlled baseline, using improved script chunking and pauses.

Qwen3-TTS 1.7B CustomVoice: Primary candidate for nuanced direction.

Chatterbox Turbo: Practical expressiveness/speed alternative.

Chatterbox Original is the fourth candidate only if Turbo does not provide sufficiently convincing delivery.

Do not benchmark the entire available TTS ecosystem unless these candidates fail.

For prerecorded video, synthesis slower than real time is acceptable. A 240-second video generated at 0.5× RTFx needs approximately eight minutes of synthesis, before retries. The production bottleneck is listener quality, not interactive response latency.

The M2 Max must independently measure cold loading, warm RTFx, peak unified memory, pronunciation defects, and regenerations per accepted passage.

2. Kokoro's actual control mechanism

Standard Kokoro inference generally exposes voice selection and global or per-call speed. It does not provide a reliable native, universal interface for semantic instructions such as “sound worried about this cost.”

Some wrappers have implemented SSML-like extensions, including per-segment prosody, pitch/tempo post-processing, and timed breaks. Those capabilities belong to the specific wrapper—not necessarily the underlying Kokoro checkpoint. For example, KokoroTTS exposes a custom SSML implementation, while Kokoro-FastAPI's SSML translation explicitly ignores pitch and volume attributes.
GitHub
+2

Therefore the production system must distinguish:

Model controls

Voice identity.

Generation speed.

Text and punctuation.

Where model-supported, style or emotion conditioning.

Audio-editor controls

Phrase spacing.

Silence placement.

Pitch-preserving time adjustment.

Pitch shifting.

Fades and crossfades.

Gain, compression, and EQ.

An <emphasis> tag or Markdown bold formatting must not be assumed to produce spoken emphasis. Keep emphasis metadata separate from the speech text.

Exact Kokoro direction for the current three-scene pilot

Section

Performance direction

Initial controls

Intended perceptual change

1. Failure loop

Tense, quick, controlled

Sentence speed 1.04–1.10; reduce to 0.88–0.94 before the reveal

A sense that something is happening too quickly

2. Cost chart

Serious, quieter-feeling, deliberate

Speed 0.89–0.97; 300–500 ms pause before the important number

The consequence lands

3. Fix

Clear, confident, relieved

Speed 0.99–1.05; final sentence 0.90–0.96

Stability and resolution

These are initial control settings, not guaranteed speaking-rate outcomes.

Use 8–22-word synthesis chunks rather than a single pass per entire scene. Keep one stable narrator voice across the video. Generate 2–3 alternatives per important sentence when naturalness is inconsistent.

For punctuation:

Period: default sentence resolution.

Comma: modest internal phrasing.

Em dash: potential interruption or contrast; test per model.

Ellipsis: optional hesitation, not a reliable duration control.

Explicit silence: preferred for exact editorial timing.

Recommended inserted pause durations are 100–180 ms between tightly connected thoughts, 220–350 ms for normal rhetorical breaks, and 400–650 ms immediately before a major reveal.

Avoid automatically adding breaths. Synthetic inhalation before every sentence is a common way to make AI speech less natural.

Pitch shifting should not become the primary emotion mechanism. If needed, use a pitch-preserving time stretcher for timing edits and limit pitch adjustments to approximately ±0.5 semitone during the first experiment. Extreme pitch manipulation distorts timbre while doing little to create genuine emotional expression.

For the Qwen candidate, use direct textual instructions:

Section

Qwen delivery instruction

Failure

“Speak with restrained urgency. You have just noticed a process behaving dangerously. Keep the pace brisk, articulate the technical words clearly, and do not shout.”

Consequence

“Sound sober and thoughtful. Slow slightly before the numerical consequence. Deliver the number plainly, then leave a moment for it to register.”

Resolution

“Sound confident and quietly satisfied. The problem has been understood. Speak with clarity, not triumph. Give the last sentence a deliberate final cadence.”

Generate an entire short thought per instruction rather than issuing a different emotional command for every word.

B. Writing scripts that produce performance

The script is the biggest controllable variable.

An emotional performance should arise naturally from the underlying thought. The TTS engine should be asked to interpret a sentence that already has tension, not rescue lifeless prose through arbitrary pitch variation.

The script rules

Dimension

Production rule

Hook

In the first 5 seconds, introduce a contradiction, risk, unexpected measurement, or visible failure

Sentence lengths

Mix 3–7-word punches with 10–18-word explanations; cap most sentences at 24 words

Stakes

State what the viewer loses: time, money, reliability, performance, or the ability to detect a failure

Second person

Use “you” or “your” when a takeaway transfers directly to the viewer, not in every sentence

Contrast

Include at least one “looks like X, actually Y” reversal in each major section

Numbers

Prefer one dominant number per spoken sentence; put supplementary metrics on screen

Jargon

Define unfamiliar technical terms at first use with a consequence or concrete analogy

Reveal

Place a short pause immediately before information that changes the audience's understanding

Closing

Deliver a memorable principle, not a generic recap or subscription request

The opening five seconds should not start with an introduction to the channel, a model name without context, or “Today we're going to explore…”

It should make the viewer predict one thing, then threaten or overturn that prediction.

Example: flat versus performable

Flat:

The autonomous agent entered a retry loop and continued invoking the same tool, which resulted in unnecessary API expenditures.

Performable:

The task was finished.

The agent didn't stop.

Every few seconds, it made another call.

Nothing changed—except the bill.

The second version changes the cognitive experience, not merely the language.

It introduces an unexpected situation, interrupts the rhythm, offers repetition, then reveals the cost.

A suitable opening for the next episode:

Six hundred tokens. Every second.

That sounds like a brilliant AI.

But speed doesn't tell you whether it made the right decision.

This wording must be paired with an authentic throughput measurement. It does not claim that a specific model failed a test that has not yet been run.

Closing-line requirement

The final sentence should express a useful decision principle that survives outside the video.

For the model-routing episode:

“The fastest model isn't the one that finishes the job fastest.”

Only use that exact conclusion if the measured experiment supports it. If the faster model also wins on end-to-end completion time and reliability, the ending must reflect that result rather than preserve the intended narrative.

C. Sound design and mixing

A 66-second technical explainer with no score or sound design is not inherently unfinished. There are excellent voice-only educational videos.

However, an animated explainer relying on generated narration benefits from restrained sonic contrast. In this pilot, sound design is especially valuable because the story has three clear phases: instability, consequence, and resolution.

The recommendation is one minimal music bed, three or four carefully placed effects, and purposeful silence.

Proposed 65.8-second sound map

Time

Sound event

Purpose

0–2 s

No music; voice starts immediately

Make the opening line stand alone

~7–9 s

Small digital repeat/click

Reinforce the visible loop

~12 s

Introduce a low, restrained tonal bed

Establish growing concern

~24–27 s

Short, subdued impact on the cost reveal

Give the number weight

~39–43 s

Brief reduction or disappearance of the bed

Signal the reasoning turning point

~45–46 s

Soft transition when the fix is applied

Indicate state change

~58–65.8 s

Bed resolves or fades; final line given space

Produce closure

These are illustrative positions. The actual hit points should follow the revised voice edit rather than force the script into the old timings.

Levels and technical targets

Use these as starting mix settings:

Dialogue: approximately −18 to −16 LUFS when assessed as the active narration stem.

Music beneath dialogue: approximately 18–22 LU quieter than the narration; for example, −35 to −39 LUFS against −17 LUFS dialogue.

Important spoken numbers: duck the music an additional 3–5 dB.

Effects: audible but subordinate; avoid peaks that overpower consonants.

Final stereo export: approximately −16 LUFS integrated, with true peak ≤ −1.5 dBTP.

The mix should be monitored at low playback volume on laptop speakers and headphones. Integrated LUFS is only one diagnostic; do not force every scene to have identical short-term loudness.

FFmpeg supports EBU R128 measurement and double-pass loudness normalization, including integrated loudness and true-peak constraints.
FFmpeg

Use original synthesized tones or properly licensed local sound assets. Do not introduce a paid music or sound API.

Room tone: No artificial room tone for clean synthetic narration. A constant noise floor is unnecessary unless deliberately matching recorded material.

Breath sounds: Leave natural model-produced breaths when convincing. Do not sprinkle stock breathing sounds over every pause.

Sound effects: Do not apply a whoosh to every GSAP transition. The listener should associate sonic changes with meaningful events rather than ordinary motion.

D. Topic selection: ten ranked episodes
Selection framework

Score each candidate on these weighted criteria:

Criterion

Weight

Unique firsthand evidence

25

Curiosity, contradiction, or stakes

20

Practical value to viewers

20

Ability to show proof visually

15

Differentiation from existing videos

15

Production feasibility

5

Total

100

These weights are an editorial rubric, not a predictive YouTube algorithm.

The scores below are provisional opportunity assessments. “Not saturated” means that the specific experiment or first-person evidence offers a differentiated angle; it does not mean competing videos do not exist.

General RTX 5090 local-model benchmark videos already exist, including a July 2026 production with substantial viewership. A generic GPU setup or benchmark walkthrough therefore has meaningful competition.
YouTube

Ranked ideas
1. My AI Generates 600 Tokens a Second. Why Isn't It My Smartest Agent?

Editorial opportunity score: 92/100 — SHIP FIRST, subject to proof

Hook: “My local AI can generate hundreds of tokens a second. But I wouldn't give it the final decision.”

Tension: Throughput looks impressive, yet a fast worker might make more mistakes, repeat actions, or require supervision.

Viewer learns: How to separate fast execution models from reasoning and verification models; when routing provides better end-to-end performance.

Visual proof: Real throughput counter, task timeline, tool-call traces, success/failure comparisons, routing diagram, and latency-per-success chart.

Differentiation: A firsthand multi-agent workflow with genuine task outcomes, rather than another standalone GPU speed test.

Evidence requirement: Measure the reported 600-token/s performance and evaluate representative tasks. Do not invent failures to sustain the hook.

2. My AI Agent Was Spending Money While Doing Nothing

Score: 90/100

Hook: “My autonomous agent kept running. The work was already done.”

Tension: A process that appears healthy can consume resources without producing useful outcomes.

Viewer learns: How to recognize duplicate scheduling, unproductive invocations, idempotency failures, and runaway background work.

Visual proof: Actual invocation counts, spend over time, board state, and before/after scheduler behavior.

Differentiation: A real operational incident with a verified causal chain, rather than a hypothetical retry-loop animation.

The current pilot could become a supporting Short for this episode, but it should not be published as a standalone generic explanation in its present form.

3. I Let Two AI Agents Modify the Same Codebase. Here's What Broke.

Score: 87/100

Hook: “Two agents finished their tasks. The result was worse than either one working alone.”

Tension: More parallel workers do not necessarily produce more completed work.

Viewer learns: Write-conflict handling, task ownership, isolation, integration tests, and concurrency economics.

Visual proof: Two execution lanes, conflicting file edits, failing tests, and corrected coordination.

Differentiation: Reproducible agent-collision cases using actual code changes. The hook is conditional on a verified failure.

4. Your 5090 Is Fast—Until the Context Window Gets Huge

Score: 85/100

Hook: “The same model. The same GPU. A very different response time.”

Tension: Real-world inference performance may diverge dramatically from short-prompt headline numbers.

Viewer learns: Prefill versus decode, KV-cache pressure, memory residency, and long-context performance.

Visual proof: Context-length sweep, prefill timings, decode rates, and memory-use animation.

Differentiation: Controlled, reproducible full-context workloads on one known machine, not a generic leaderboard.

5. I Tried to Trick My Own AI Agent With a Fake Tool Response

Score: 84/100

Hook: “The command looked harmless. The tool's output was the trap.”

Tension: An autonomous agent can confuse untrusted external content with instructions.

Viewer learns: Prompt-injection boundaries, tool-output validation, and safe isolation.

Visual proof: Controlled fake responses, agent decision traces, and comparisons between protected and unprotected runs.

Differentiation: A local defensive experiment with observable outcomes rather than abstract security warnings.

6. Why My Fastest AI Worker Sometimes Finishes Last

Score: 83/100

Hook: “It answered faster. So why did the task take longer?”

Tension: Raw generation speed can be offset by retries, extra verification, and failed execution.

Viewer learns: End-to-end latency, reliability-adjusted throughput, and how to compare models as workers.

Visual proof: Side-by-side agent trajectories, retry counts, acceptance rates, and wall-clock completion times.

Differentiation: Measures useful completed work, not tokens alone. This should not be released too close to episode 1 unless the evidence demonstrates a clearly separate lesson.

7. I Built a Video Factory Without Paying for Media APIs

Score: 81/100

Hook: “Every frame of this video was rendered locally. Here's the part that almost ruined it.”

Tension: Deterministic animation is relatively straightforward; convincing narration and editorial judgment are not.

Viewer learns: Local narration, scripted animation, caption alignment, mixing, and quality gates.

Visual proof: The actual HyperFrames/GSAP pipeline, render timeline, revisions, audio A/B comparisons.

Differentiation: The finished video itself demonstrates the workflow, including its mistakes.

8. I Made My AI Agent Prove It Was Actually Finished

Score: 80/100

Hook: “The agent said 'done.' The tests disagreed.”

Tension: Natural-language completion claims are not execution evidence.

Viewer learns: Independent verification, artifact validation, adversarial checks, and completion criteria.

Visual proof: Claimed completion versus actual test results and inspected artifacts.

Differentiation: Evidence-first completion testing against real agent outputs.

9. I Stopped Leaving My AI Rig Running All Day

Score: 77/100

Hook: “Why keep a powerful GPU awake when the work doesn't need it?”

Tension: An always-on local inference box has convenience costs, while power cycling introduces latency and reliability problems.

Viewer learns: Demand-driven scheduling, remote wake-up, idle policies, and break-even analysis.

Visual proof: Power measurements, warm/cold start comparisons, and job arrival timeline.

Differentiation: A Mac-plus-remote-GPU workflow with measured operating tradeoffs.

10. Can a Small Local Model Catch a Bigger Model's Mistakes?

Score: 76/100

Hook: “What if the model checking the answer is smaller than the model that produced it?”

Tension: A verifier may be cheap and fast but insufficiently reliable—or may catch simple deterministic failures effectively.

Viewer learns: Task-specific verification, independent tests, false positives, and limitations of LLM judges.

Visual proof: Verified benchmark cases, confusion matrix, reviewer trajectory, and error taxonomy.

Differentiation: Concrete verification workloads with ground truth, instead of model-versus-model opinion.

First episode decision

Ship candidate 1 as the first full episode if the measured comparison supports an interesting conclusion.

Otherwise ship candidate 2, reframed around the actual operational incident rather than a generic retry mechanism.

This is a critical editorial invariant: the investigation determines the story, not the other way around.

E. Format and duration

The current 65.8-second video is a useful production test, but the wrong default format for teaching an engineering concept that needs evidence, comparison, and a practical payoff.

A 16:9, 1920×1080, 66-second video is also not automatically a YouTube Short. YouTube categorizes eligible square or vertical videos up to three minutes as Shorts. A dedicated Short requires a vertical or square composition, including appropriately redesigned diagrams and captions.
YouTube Help

Recommended first release

Four minutes, approximately 3:45–4:15, at 1920×1080/30.

Time

Beat

Purpose

0:00–0:08

Cold-open contradiction

Establish the surprising premise

0:08–0:27

Stakes

Explain why the question matters

0:27–0:55

The system

Briefly establish the real setup and experiment

0:55–2:10

Evidence

Show test outcomes and concrete observations

2:10–3:10

Explanation

Reveal the mechanism behind the outcomes

3:10–3:45

Actionable takeaway

Show when to choose each approach

3:45–4:00

Closing principle

Leave one memorable idea

At approximately 130–145 spoken words per minute, this supports roughly 520–580 words, allowing for deliberate pauses and visual sequences.

A separate 40–65-second vertical cut can be derived from the same evidence, but should be scripted and laid out specifically for Shorts.

Do not begin with an 8–12-minute reference video. That duration could become appropriate when the topic has enough measured evidence and explanatory depth. Lengthening the current pilot to fill chapters would compound the editorial weakness rather than solve it.

F. Measurable gates for narration and sound
Principle: automated metrics detect defects, not authenticity

There is no scientifically universal RMS, pitch, or pause threshold that separates human-sounding narration from cheap synthetic narration.

A factory can enforce technical quality, rhythmic diversity, and consistency. It cannot infer convincing emotional performance solely from acoustic statistics.

Use three layers:

Hard gates: Technical defects, clipping, unacceptable transcription errors, broken audio, and invalid synchronization.

Diagnostic gates: Pace, pitch, pause distribution, dynamics, and section contrast.

Human acceptance: Naturalness, emotional credibility, and whether the video earns continued attention.

These provisional thresholds are suitable engineering defaults for the pilot and must be recalibrated against the accepted narrator voice.

Proposed numerical gates

Measurement

Initial target or gate

Negative control

Final integrated loudness

−16 ± 1 LUFS

Artificially increase gain on an unchanged flat recording

True peak

≤ −1.5 dBTP

Create clipped peaks, then normalize RMS

Active sentence speech rate

Typically 125–180 WPM, excluding inserted silences

Uniformly time-stretch every sentence

Sentence-rate variability

CV ≥ 0.10, initially target 0.12–0.30 across eligible sentences

Randomly vary speed without semantic alignment

Pitch range

On sentences with sufficient voiced audio, target P90–P10 F0 spread ≥ 3 semitones for at least 60%

Impose artificial vibrato on otherwise flat speech

Pause coverage

Approximately 7–18% of narration runtime

Insert long arbitrary silences to satisfy the percentage

Pauses ≥ 0.30 s

Approximately 4–12 per spoken minute

Insert pauses after arbitrary word boundaries

Rhetorical reveal pause

At least one intentional 0.40–0.65 s pause at a marked reveal

Put an equivalent pause where no information is revealed

Speech-stem crest factor

Approximately 8–20 dB; investigate outside range

Heavily limit the narration or add a transient click

Scene loudness consistency

Dialogue-only sections within approximately ±1.5 LU of the median after leveling

Change section gain; emotional quality remains unchanged

Transcription accuracy

WER ≤ 5%, with zero incorrect critical numbers, model identifiers, and named technical terms after human check

A fluent but semantically incorrect rendition

Caption synchronization

At least 95% of tested cue boundaries within ±120 ms of the verified alignment

Shift every cue by 200 ms

Ending integrity

No clipped final phoneme; intentional end hold 0.3–0.8 s

Truncate the final waveform

Local generation speed

Median warm throughput ≥ 0.5× real time for production convenience

Time only cached output or exclude slow failed runs

The WER threshold is a screening heuristic. Technical tokens may confuse an ASR system even when pronounced correctly, so the final pronunciation check remains human.

Do not enforce an RMS-spread minimum across scenes. That would reward arbitrary gain automation instead of emotional delivery.

Section-specific rhythmic tests

Compare actual speech segment durations, excluding intentional silence.

For the three pilot sections, configure these hypotheses:

Failure section: median speech rate at least 8% faster than the cost-reveal section.

Cost section: longest explicitly marked meaningful pause between 0.40 and 0.65 seconds.

Resolution section: final sentence at least 5% slower than the median of the preceding two resolution sentences, when the prose naturally supports that cadence.

These are performance-direction tests, not universal naturalness criteria. A voice that clearly conveys the intended emotion without meeting a direction hypothesis should not be rejected solely for that reason.

Implementation details

Analyze the isolated narration stem before music and sound effects.

Use voice activity detection to identify speech intervals, then calculate:

Speech-only RMS and crest factor.

Voiced-frame fundamental frequency, converted to semitones.

Sentence-level speaking rate from verified word timings.

Pause lengths and positions relative to semantic markers.

Short-term loudness variation.

Leading/trailing silence and clipped samples.

For pitch, reject unvoiced and unreliable frames, limit the expected narrator F0 range, and guard against octave errors.

For timing, distinguish punctuation pauses from hesitation within an utterance. The supplied 21 pauses of at least 250 ms are not enough, by themselves, to determine whether the delivery is excessive; their locations and duration histogram are required.

Representative commands:

Bash
# Final loudness and true-peak analysis
ffmpeg -hide_banner -i final.mp4 \
  -af "ebur128=peak=true" -f null -

# Pause detection on the isolated narration
ffmpeg -hide_banner -i narration.wav \
  -af "silencedetect=noise=-42dB:d=0.25" -f null -

The −42 dBFS silence threshold is an initial setting, not an invariant. Calibrate it against the recording's actual noise floor and narration level.

Essential human gate

Conduct an equal-loudness, randomized blind comparison:

Kokoro flat baseline.

Kokoro directed.

Qwen3-TTS directed.

Chatterbox Turbo directed.

Use the same script and the same amount of editorial processing.

Have at least 10 listeners evaluate the narration without knowing its model identity. Ask them which is more natural, which conveys the intended emotional changes, and whether they would continue listening.

As an initial screening rule, seek at least 7 of 10 listeners preferring the candidate to the flat baseline. This is not statistically strong proof of superiority; it is an editorial acceptance screen.

If listeners strongly prefer a version that misses a diagnostic pitch or pacing threshold, revisit the threshold. Do not alter a convincing performance merely to satisfy a numerical target.

G. What must remain human

The factory can generate, compare, analyze, and recommend. It should not autonomously decide everything that determines the channel's identity.

Reserve final human authority over:

Topic selection and publication. A technically impressive topic may still be uninteresting.

The central claim and its framing. A result must not be exaggerated to manufacture a hook.

Narrator identity and voice aesthetics. Consistency and authenticity matter more than novelty.

Emotional credibility. Algorithms can measure variation, but they cannot certify that urgency feels earned.

Factual and ethical judgment. Especially claims about costs, benchmarks, security, competing products, and other people's systems.

The final listening and viewing test. The operator must experience the entire video without relying on its production dashboard.

Publishing approval. The system should produce a candidate, not decide whether the channel's reputation should stand behind it.

Everything underneath those decisions—including script alternatives, TTS generation, loudness normalization, alignment, caption verification, rendering, and quantitative screening—can be automated.

<<<HERMES_V1_ANALYSIS_END>>>
<<<HERMES_V1_OPTIONS_START>>>

Decision and alternatives
RECOMMENDED: Preserve the renderer and replace the narration/editorial workflow

Do not rewrite HyperFrames, GSAP animation, or caption layout. The production engine has already demonstrated that it can create deterministic, visually acceptable output.

The next investments should be:

First: Rebuild the 65.8-second pilot's script and voice performance without changing its visual architecture. Establish whether a directed script and an expressive voice solve the operator's immediate objection.

Second: Select the best local TTS backend through a controlled listening comparison. Qwen3-TTS 1.7B CustomVoice is the leading expressive candidate. Chatterbox Turbo is the practical alternative; Kokoro is the fast fallback.

Third: Add a constrained audio mix and explicit performance metadata to the scene specification. Avoid an expensive or overly elaborate music system.

Fourth: Produce a new 4-minute evidence-driven episode about local model speed versus useful agent performance, provided authentic measurements support the premise.

Alternatives

Alternative A — Keep Kokoro permanently. Appropriate if directed Kokoro reaches the same subjective acceptance as the heavier engines. This is the least disruptive outcome and should remain possible.

Alternative B — Use Chatterbox as the default. Appropriate if Qwen is materially slower or operationally unreliable on the M2 Max without producing a clear listening advantage.

Alternative C — Human-recorded narration. The strongest authenticity fallback. A faceless channel does not require a synthetic voice. Recording even a small number of high-impact lines can be more persuasive than trying to synthesize urgency, provided the operator wants that creative approach.

Rejected for now: Cloud TTS, fine-tuning a narrator model, rewriting the animation factory, deploying the RTX 5090 as a mandatory TTS service, and building a large multi-model routing framework before the listening test.

No paid API is justified by the current evidence. If cloud synthesis is reconsidered later, quote the current provider rate as cost per accepted finished minute, including generated characters, discarded takes, and retries—not only the advertised per-character price.

<<<HERMES_V1_OPTIONS_END>>>
<<<HERMES_V1_EXECUTION_START>>>

Mission to Hermes: Production Performance and Editorial Upgrade
Objective

Upgrade the local faceless YouTube production factory from technically correct narration to intentionally performed, factually grounded, publishable engineering storytelling.

The immediate deliverables are a revised 65.8-second pilot, a reproducible comparison of local TTS engines, a measurable audio quality system, and a validated production plan for the first full-length episode.

The work runs on the operator's M2 Max MacBook Pro with 32 GB unified memory. The Ubuntu RTX 5090 rig may provide source evidence for engineering episodes, but must not become a dependency for video rendering or narration.

The factory must remain local-first and require no paid media API.

Existing invariants

Preserve the deterministic HyperFrames + GSAP rendering system.

Preserve 1920×1080 at 30 fps for landscape productions.

Preserve caption safe-box validation and deterministic scene timing.

Do not replace the caption renderer to solve an audio problem.

Retain Kokoro-82M af_heart as the baseline voice.

Never publish fabricated benchmarks or staged failures as genuine observations.

Preserve existing functioning configurations and assets.

Do not create a cloud API dependency.

Do not train or fine-tune a model during this mission.

Use appropriately licensed assets and model weights.

Do not impersonate or clone a person's voice without appropriate authorization.

1. Audit the current audio pipeline

Locate the actual narration source files, per-scene renders, audio post-processing commands, normalization stages, caption alignments, and final encoded pilot.

Inspect the discrepancy between whole-file RMS and the three scene RMS measurements.

Recalculate on a consistent set of source files:

Whole and per-scene RMS.

Integrated and short-term LUFS.

Peak and true-peak levels.

Crest factor in linear ratio and dB.

Active speech intervals.

Pause histogram.

Voiced F0 distribution.

Sentence-level speaking rate.

Actual generated audio duration.

Caption alignment error.

Determine whether normalization, scene padding, or an error in the measurement code explains the inconsistency.

Create a machine-readable baseline report.

Do not modify production audio until the baseline is recorded.

2. Create a performance-directed script representation

Introduce the smallest additional metadata necessary to describe performance independently of the speech text.

Suggested structure:

JSON
{
  "id": "scene_02_impact",
  "text": "Nothing changed. Except the bill.",
  "performance": {
    "intent": "restrained_alarm",
    "speed": 0.91,
    "emphasis": ["bill"],
    "pause_before_ms": 180,
    "pause_after_ms": 480,
    "direction": "Sober realization. Slow before the consequence. No shouting."
  },
  "editorial": {
    "claim_id": "cost_001",
    "requires_verification": true,
    "beat": "consequence_reveal"
  }
}

Treat these as renderer-independent directions.

For Kokoro, implement only supported controls. Speed maps to the native generation parameter; explicit silence maps to the audio editor. Emphasis is a direction for script rewriting or alternate-generation selection, not unsupported markup.

For Qwen3-TTS, map the emotional direction to the supported instruct input.

For Chatterbox, map supported controls or tags where appropriate. Do not assume that different engines accept interchangeable markup.

Maintain a common narrator identity across all scenes.

Generate manageable utterance chunks, initially 8–22 words, with safe fallback splitting at sentence boundaries.

Avoid audible discontinuities at chunk boundaries. Apply short fades/crossfades only where necessary, and do not crop phonemes.

3. Rewrite and re-cut the pilot

Preserve the underlying real lesson: an autonomous agent can continue consuming resources without making useful progress.

Rebuild its narrative around the following sequence:

The agent appears to be doing its job.

Something unexpected continues after useful progress stops.

The repeated behavior creates a measurable consequence.

The hidden cause is identified.

A specific intervention stops the unproductive activity.

The final lesson distinguishes activity from useful work.

Use actual operator-approved metrics if available. If the exact numbers cannot be verified, either omit them or clearly label an illustrative scenario.

The opening must present the contradiction within five seconds.

Use the performance directions already specified:

Failure: brisk and controlled.

Consequence: slower and deliberate.

Fix: clear and assured.

Keep the first re-cut near the original duration unless the revised script genuinely requires a different length.

Regenerate captions and scene timing from the accepted audio. The old phrase boundaries and safe-box verification are not sufficient evidence for newly synthesized timing.

4. Implement the local TTS bake-off

Test only:

Directed Kokoro-82M.

Qwen3-TTS 1.7B CustomVoice, using a Mac-compatible MLX implementation where practical.

Chatterbox Turbo on a verified Apple Silicon path.

Optionally include Chatterbox Original if Turbo does not provide sufficient control.

Keep runtimes and dependencies isolated from the stable production environment. Pin revisions, package versions, model identifiers, and checksums where practical.

Use three identical evaluation passages, each with a different intended emotion:

Urgency.

Deliberate realization.

Confident explanation.

Use approximately 15–25 seconds of finished speech per passage.

For each candidate, record:

Plain text
model_id
backend
model_revision
runtime_versions
device
peak_memory_gb
cold_start_seconds
warm_generation_seconds
audio_duration_seconds
realtime_multiplier
rejected_takes
pronunciation_errors
missing_or_repeated_words
subjective_preference

Run warm generation repeatedly enough to report a median rather than a single favorable sample. Begin with five timed repetitions per passage.

Control generation parameters and random seeds when supported, but do not assume deterministic seeding guarantees identical audio across engines.

Do not equate the model's weight size with total process memory.

Normalize listening samples to matched perceived loudness before A/B comparison.

A candidate should replace Kokoro only if it delivers a clear improvement in naturalness or emotional expression without introducing unacceptable pronunciation, memory, stability, or editing costs.

The preferred operational threshold is at least 0.5× real-time production throughput, but this is a convenience target, not a reason to reject compelling offline audio.

If a dependency requires CUDA, incompatible custom operations, paid services, or disproportionate compatibility patches, stop that candidate and record the blocker rather than redesigning the Mac environment around it.

5. Implement restrained sound design

Add one optional background bed and a sparse sound-event track.

The system must allow events to attach to semantic story beats or verified audio timestamps rather than hard-coded original scene offsets.

Initial configuration:

YAML
audio_mix:
  master_integrated_lufs: -16
  master_tolerance_lu: 1
  max_true_peak_dbtp: -1.5

  bed:
    enabled: true
    target_below_dialogue_lu: 20
    extra_duck_db_on_reveal: 4
    fade_in_ms: 500
    fade_out_ms: 1000

  effects:
    max_per_66_seconds: 4
    semantic_trigger_required: true

  synthetic_room_tone: false
  automatic_breath_insertion: false

Do not treat the bed level as an unconditional target independent of the actual mix. Preserve intelligibility and validate on a normal listening system.

Use locally generated tonal elements or licensed sound assets.

Avoid stock-sounding transition effects and repetitive impacts.

6. Implement quality gates with adversarial controls

Build a validation command that produces a structured JSON report and a readable HTML or Markdown summary.

Implement hard technical failures for:

Clipping or excessive true peak.

Unintended missing narration.

Broken output duration.

Unacceptable caption synchronization.

Missing or duplicated critical spoken content.

Broken asset references.

Unverified external claims marked as publication-critical.

Implement diagnostic checks for:

Phrase and sentence duration diversity.

Sentence-rate variation.

F0 distribution and voiced pitch range.

Pause density, duration, and placement.

Speech-only loudness consistency.

Crest factor.

Speech/soundtrack separation.

Intro and ending silence.

Use the numerical defaults from section F as a configuration baseline, not immutable universal truth.

For every metric, construct a negative control that can demonstrate whether the measurement can be gamed.

In particular:

A global gain change must not count as improved emotion.

Artificial vibrato must not count as convincing intonation.

Random speed changes must not count as better phrasing.

Arbitrary silence must not count as meaningful dramatic timing.

A low automated transcription error must not replace a technical-term pronunciation check.

A technically compliant but obviously unnatural recording should receive a diagnostic PASS and a human performance FAIL.

The quality report must preserve that distinction.

7. Conduct the listening comparison

Generate loudness-matched anonymous clips from the accepted revised script.

Use randomized playback order.

The operator should first compare versions without knowledge of the synthesis engine, then examine model identity and performance costs.

If accessible, collect results from approximately ten independent listeners. Otherwise document the smaller sample honestly; do not pretend the factory has conducted an audience study.

Evaluate:

Does the voice sound natural?

Is the urgency credible rather than theatrical?

Are the numbers and technical terms understandable?

Does the resolution feel different from the failure?

Which version would you willingly watch for several minutes?

Select one production voice backend based on the results.

If the directed Kokoro version is preferred, retain Kokoro and stop the model search.

If Qwen wins, make it the primary narration engine, but preserve the Kokoro fallback.

If Chatterbox wins, use it instead.

Do not keep all engines in production merely because they were installed.

8. Develop the first full-length episode

Working premise:

“My AI Generates 600 Tokens a Second. So Why Isn't It My Smartest Agent?”

Do not immediately commit to the title as a factual conclusion.

First create a reproducible comparison showing how a very fast local model behaves on useful agent tasks relative to a stronger reasoning model or a routed system.

Include representative tasks that have deterministic or independently verifiable completion criteria.

Measure:

Model and engine version.

Hardware used.

Input/output token counts.

Context length.

Prefill and decode timing.

Tokens per second.

Tool-call count.

Retry count.

Task success.

End-to-end wall-clock duration.

Cost where applicable.

Intervention or verification burden.

Compare completed useful work rather than only generation throughput.

The experiment must not rely on selecting only cases where the fast model loses.

Preserve failed, successful, and ambiguous cases in the evidence record.

If the faster model is both faster and more reliable, revise the premise and tell that story. If routing improves useful throughput, explain why. If results are inconclusive, do not publish a confident architectural recommendation.

After evidence review, produce a 3:45–4:15 landscape episode following the seven-beat budget in section E.

Prepare a separate, independently composed vertical Short only if the central finding can be communicated without losing its meaning.

Do not pad the full episode to 8–12 minutes.

9. Required report-back

Return a consolidated production review with these artifacts and observations:

Narration evidence

Corrected original audio measurements.

Explanation of the RMS inconsistency.

TTS benchmark results on the actual M2 Max.

Anonymous comparison clips.

Recommended engine and fallback.

Actual memory and synthesis performance.

Pilot evidence

Old and revised scripts.

Revised narration-only audio.

Revised mixed video.

Caption-alignment report.

Quality-gate results and negative-control results.

Editorial evidence

Top-ten topic ranking with evidence status.

First-episode experiment design and measured outcomes.

Selected title and defensible central claim.

Four-minute beat sheet.

Explicit list of facts requiring operator review.

Production decision

What changed.

What remained untouched.

Which objective metrics improved.

What listening feedback supports the improvement.

Which remaining weaknesses are subjective.

Any licensing or compatibility blockers.

Do not report completion merely because all files render successfully.

A successful technical render and a convincing video are separate outcomes.

Stop conditions

Stop and consult the operator when:

The proposed headline depends on evidence that cannot be verified.

The only acceptable candidate requires a paid cloud service.

Voice use, model licensing, or sound licensing would create an unresolved publication restriction.

The revised narration does not show a convincing listening improvement.

A materially new runtime incompatibility requires replacing working production architecture.

The work would require destructive changes to the existing factory.

Do not change the underlying video renderer unless an observed defect specifically requires it.

Final directive

The factory's product is not an animated transcript.

Its product is a compelling, truthful engineering explanation supported by firsthand evidence.

Use automation to reduce production labor. Use measurements to prevent technical mistakes. Use human editorial judgment to decide whether the result deserves someone's attention.

The correct production sequence is:

Interesting observation → verified evidence → compelling script → directed performance → supporting visuals → restrained sound → technical validation → human approval.

Do not optimize the TTS engine so aggressively that the factory becomes excellent at producing videos nobody wants to watch.

<<<HERMES_V1_EXECUTION_END>>>
<<<HERMES_V1_RESPONSE_END>>>