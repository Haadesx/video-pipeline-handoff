# YouTube growth lessons (Danny Why — "The Easiest Way To Get Monetized on YouTube")

Source: https://www.youtube.com/watch?v=QH4A3l6ht_A (channel Danny Why, ~818K views, 18:52).
Local copy of the transcript: `/Volumes/Auxilary/Hermes/shorts-factory/notes/transcripts/yt_QH4A3l6ht_A.txt`;
distilled notes: `notes/2026-12-16-dannywhy-monetization-video.md`.

## The algorithm, as described

- **Every upload is judged on its own** (TikTok-style). YouTube shows a video to a small group
  (first: people who already know the channel), and only widens the audience if that group likes it.
  Subscriber count no longer delivers views; a channel with 30 videos stuck at 200 views can still
  have one video at 1M.
- **Platform goal is dwell time** (ads): the video must hold the viewer to the end and chain them
  to another video. That is why the old subscriber-notification model lost out — a bad video sent
  viewers off the platform.
- Implication: chase **consistency** (10K, 10K, 20K, 8K, 15K…) rather than one viral hit, and put
  all the effort into the single video.

## Two gates

1. **Click** — a title and thumbnail someone who has never heard of you wants to click.
2. **Watch** — the video must give exactly what the click promised.

## Structure the video like a game for the viewer

- The intro/hook is the **tutorial**: short, tells the viewer what they will get and why to stay.
  Long, boring intros are the common failure.
- Then **multiple quests**: several problems and payoffs inside the video — not one promise that
  pays off only at the end. Each mini-goal is raised and resolved along the way.

## Production

- **Video quality and editing are the core** ("YouTube is a video platform"): fix the video before
  titles, tags or thumbnails.
- He uses **Golpo** (video.golpoai.com) for animation: script or voice-over in → animated video
  out; multiple styles (educational, cartoonish, editorial); a photo reference can define a
  custom channel style.
- **Audio/story matters as much as visuals** — good animation cannot save a boring script.
- **Build a system** (video-game thinking): predefined quests, feedback, and a place for titles,
  scripts and packaging — the shorts-factory is that system.

## Mapping to the shorts-factory

- `prompts/writer.md`: the hook rule (first line, wrong-feeling true claim, no greeting) + the tutorial-hook sentence; "each line answers a question and raises the next one"; **#4 small payoffs on the way — at least two questions the viewer is already asking get answered before the end**; the turn; a last line that adds something new. Review a script by counting the questions answered before the last line.
- `factory/package.py` page prompt: each title/cover is "the promise the film keeps in its first seconds" — the click gate (click → watch).
- The same structure bullets are in the other pipeline's prompt: `/Volumes/Auxilary/Hermes/video-factory/src/contentfactory/prompts/script.md` (its test asserts only the JSON contract keys).
- Golpo's photo-reference style maps to our `worlds.json` palettes and the art stage: a fixed
  house look is a channel asset.
- The critic scores pictures only; script line quality and the TTS voice are a separate quality
  axis to review before calling a film `ready`.

## Getting the transcript (yt-dlp 429 fallback)

Both `yt-dlp --write-auto-subs` and the agent-reach `youtube subtitle` action can hit HTTP 429 on
YouTube's subtitle endpoint. Fallback that worked: open the watch page in the logged-in local
browser (`browser_exec` local=True), click the button whose text is "Show transcript", and read
the panel — segments are `.ytwTranscriptSegmentViewModelHost` elements (the old
`ytd-transcript-segment-renderer` selector is gone), each innerText = timestamp line + text.
Scroll the panel in a loop and collect by timestamp (dedupe: it virtualizes), stop when the
latest timestamp stops growing. Length comes from
`ytInitialPlayerResponse.videoDetails.lengthSeconds` — `document.querySelector('video').duration`
reads the ad's length while an ad is playing. Save the transcript + distilled notes under
`shorts-factory/notes/` (transcripts/ + a `YYYY-MM-DD-<source>.md`).
