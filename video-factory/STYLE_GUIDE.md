# Style guide

## Look

Dark technical canvas, high contrast, generous negative space. The frame is a diagram, not a slide: one idea per scene.

- Background: near-black `#0B0D10`, panels `#14181D`, hairlines `#2A313A`.
- Text: primary `#F2F5F8`, secondary `#9AA7B4`, accent `#4CC2FF`, warning `#FFB454`, danger `#FF6B6B`, success `#54D6A0`.
- Type: Inter for prose, JetBrains Mono for code and terminal content. Minimum on-screen size 28 px at 1920×1080 (≈2.2 % of frame height) — smaller text fails the legibility gate.
- Grid: 64 px baseline, 96 px outer margin, 24 px gutters. Nothing sits closer than 48 px to any edge.

## Motion

- One idea per beat, 0.4–0.8 s entrances, ease-out; exits are cuts, not fades, unless a scene is closing a chapter.
- Nothing animates while narration is silent for more than 1.5 s unless it is a deliberate hold.
- Text is readable for at least 1.2 s per 12 words.
- Transitions: cut, wipe (horizontal), or match-cut on a shape. No spinning, no zoom-blur, no random particle fields.
- Motion is seek-safe: every animation is a function of time, never of wall-clock state. Determinism is a render gate.

## Narration

- Second person, present tense, concrete nouns. "You start a job. It retries. The bill climbs."
- Numbers are spoken the way they are written on screen — never a different figure.
- No hype adjectives ("insane", "game-changing"), no promises about the future.
- Every claim in the script carries a tag: `[measured]`, `[published]`, `[hypothetical]`, `[opinion]`. The visual must not contradict the tag; illustrative data is labeled on screen as illustrative.

## Structure (60–90 s pilot)

| Beat | Seconds | Content |
| --- | --- | --- |
| Hook | 0–6 | the concrete failure, stated plainly |
| Setup | 6–18 | what the system was supposed to do |
| Mechanism | 18–45 | how the loop forms, animated diagram |
| Detection | 45–62 | the signal that reveals it, metric/chart |
| Fix | 62–80 | the stop condition, code/terminal visual |
| Close | 80–88 | one-line takeaway, no CTA |

## Identity rules

- Original artwork and code only. No third-party footage, no cloned voices, no scraped channel assets.
- Every external asset gets a row in `licenses/assets.csv`: path, source URL, license, attribution text.
- Channel mark: a small monospace tag in the lower third (`// measured on M2 Max`), used only when the scene shows measured data.
