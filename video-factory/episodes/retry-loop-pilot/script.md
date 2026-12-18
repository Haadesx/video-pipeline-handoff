# Script — retry-loop-pilot

Runtime: 65.8 s across three scenes. Narration rendered with Kokoro `af_heart` at 1.0×.

## Scene 1 — The loop (21.06 s)

> An agent starts a job at nine. The first call fails, so it retries. The second fails, then the third. Nothing in the loop checks whether retrying can succeed. No error is ever terminal. The loop has no exit. Every attempt resends the same 8,000 token prompt. The retry counter climbs. Completed work stays at zero.

Visual: `TerminalPanel` — the log lines, a retry counter counting to 14.
Claim tags: the log is a reconstructed illustration `[hypothetical]`; the 8,000-token resend is typical behaviour, not a measurement.

## Scene 2 — The cost (22.51 s)

> By midnight the bill is real. This line is spending. It rises with every attempt. This flat line is finished work. It does not move. Cost grows, output does not. At $2.00 per million tokens, one thousand retries costs about $16.00. That is not a failure of the model. It is a missing stop condition.

Visual: `MetricLineChart` — spend rising, completed work flat, labelled illustrative.
Claim tags: the $2.00/M figure is a stated assumption `[hypothetical]`; the arithmetic is checkable (1,000 × 8,000 tokens = 8M input tokens at $2/M = $16).

## Scene 3 — The guardrail (22.25 s)

> The fix is three rules. First, cap retries at three attempts. Second, set a budget ceiling for every job, here $5.00. Third, when either limit trips, stop and escalate to a human instead of retrying. The agent still fails sometimes. The difference is that failure is now bounded, visible, and cheap. That is the whole guardrail.

Visual: `FlowDiagram` with a `KineticText` closing line.
Claim tags: the rule set is engineering practice `[opinion]`, not a measured result.
