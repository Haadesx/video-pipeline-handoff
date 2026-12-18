# Retention targets for a 2.5D cutaway explainer Short (1080x1920, 30-75 s)

Compiled 2026-12-18. Rule followed: every guideline cites a published source with a URL and a short quote.
Anything we worked out from data ourselves is marked **[measured by us]** with the numbers. Where no source
exists, section (d) says so; nothing there is filled in by guesswork.

Method notes
- vidIQ read tools were skipped: every one lists "Cost: 5 credit(s) per call".
- Video stats and transcripts came via Firecrawl Alexandria: ScrapeCreators `youtube/video` (views, likes, duration,
  YouTube "Most replayed" heatmap), Fiber AI `youtube/transcript` (timestamped auto-captions), youtube-com `channel_shorts`.
  Pulled 2026-12-18; view counts keep moving.
- youtube.com and i.ytimg.com are blocked from this sandbox's shell, so we could not download frames or storyboards.
  **No frame-level cut count was measured.** Shot/cut numbers for the reference reels below are the owner's notes.
- Transcript timings are YouTube ASR segments; sentence ends use ASR punctuation, so beat timings are +/- ~0.5 s.

## (a) Targets

| Metric | Target | Source URL(s) | Quote / basis |
|---|---|---|---|
| Length | 55-75 s for this format; never > 180 s | https://blog.youtube/news-and-events/tall-updates-coming-to-shorts/ ; https://techcrunch.com/2023/08/25/youtube-demystifies-the-shorts-algorithm-views-and-answers-other-creator-questions/ ; peer table (c) | YouTube: "Starting on October 15, you can upload Shorts up to 3 minutes long." YouTube Shorts product lead Todd Sherman (as reported by TechCrunch): no particular length helps; creators should use the length the story needs. **[measured by us]** Battle Physics' 4 biggest Shorts are 61-80 s (34M, 13.3M, 6.3M, 2.5M views); NoMargin's 951K Short is 71 s. |
| Length (counter-evidence, weak) | Treat <30 s as an A/B option, not the default | https://www.adobe.com/express/learn/blog/youtube-shorts-length-study ; https://vidiq.com/blog/post/youtube-shorts-algorithm/ | Adobe (survey of 507 creators, self-reported): "53% identified under 30 seconds as the top-performing format." vidIQ citing Nate Black (35B views): "Shorts that are either 13 or 60 seconds long tend to perform best." Neither is retention data. |
| Primary success metric | Optimise "stayed to watch" / engaged views, not raw views | https://support.google.com/youtube/answer/9314355?hl=en ; https://support.google.com/youtube/answer/12220281 ; https://techcrunch.com/2025/03/26/youtube-is-changing-how-youtube-shorts-views-are-counted | "Stayed to watch: The percentage of times viewers stayed to watch past the initial seconds of a Short." Engaged views: "How many times viewers stayed to watch past the initial seconds, not including any loops." Since 31 Mar 2025, "Shorts views will now count the number of times a creator's Short starts to play or replay." |
| Hook: premise spoken by | <= 2.5 s; first full sentence ends <= 2.5 s | https://vidiq.com/blog/post/youtube-shorts-algorithm/ ; reference reels (b) | vidIQ citing Nate Black: "the first three seconds of your Short are crucial for capturing viewer interest." **[measured by us]** Battle Physics (34.7M) finishes its hook sentence at 2.1 s; NoMargin states the premise ("Hide inside a chimney while soldiers search below") by 2.7 s. YouTube's Most-replayed intensity on the 34.7M Short falls from 1.00 at 0 s to 0.28 at 3 s. |
| Hook framing | 2nd-person, present tense, danger/paradox in line 1 | none published; pattern only | **[measured by us]** 3 of 3 Battle Physics/NoMargin transcripts open in 2nd person: "Pull this trigger and you'll shoot your own propeller off", "Hide inside a chimney...", "You just emptied a machine gun into a ship full of hydrogen". Not a published rule. |
| Narration rate | 3.0-3.7 words/s (180-220 wpm) | reference reels (b) | **[measured by us]** NoMargin 3.35 w/s (239 words / 71.4 s); Battle Physics 3.66 w/s (220 / 60.1 s); Battle Physics 13.3M Short 2.93 w/s; Zack D. Films 256M Short 2.36 w/s. |
| Beat / sentence length | new sentence every ~3 s (median 3.1-3.6 s), max ~7 s | reference reels (b) | **[measured by us]** median seconds per ASR sentence: Battle Physics 3.12, NoMargin 3.61, Battle Physics 13.3M Short 2.61. Longest sentence 5.2-7.0 s. |
| Payoff / turn spacing | a reveal or a complication every 5-10 s; named-mechanism payoffs every ~10-25 s | reference reels (b) | **[measured by us]** see timestamps in (b). Mayer's segmenting effect supports chunking: https://www.doi.org/10.1007/S10648-018-9456-4 "reveals a significant segmenting effect with small to medium effects for retention and transfer performance". |
| Ending / loop | last line calls back to the hook so the replay reads as continuous | https://techcrunch.com/2025/03/26/youtube-is-changing-how-youtube-shorts-views-are-counted ; reference reels (b) | Replays count as views (quote above), but engaged views exclude loops. **[measured by us]** Battle Physics closes "It was pulling the trigger" (opening: "Pull this trigger"); its Most-replayed curve rises from 0.001 (~55 s) to 0.008 (~58 s). |
| Shot length (cut rate) | ASL 3-4 s (0.25-0.33 cuts/s) -> 16-22 setups per 60 s | https://pmc.ncbi.nlm.nih.gov/articles/PMC3485803 ; https://pmc.ncbi.nlm.nih.gov/articles/PMC5849648 ; owner's note | Cutting et al. 2011: "ASLs of about 10 s in the 1930s and 1940s falling to below 4 s after 2000." Cutting et al. 2018: "about 4 s/shot in 2010". Owner's note: Battle Physics ~16 camera setups in 61 s = 3.8 s/setup. Shorts-specific cut data: only unsourced claims (see d). |
| Visual change between cuts | inside a held shot, change something (camera move, part motion, callout in) at least every sentence (~3 s) | https://pmc.ncbi.nlm.nih.gov/articles/PMC5849648 | "Image changes (transients cause by cuts), motion changes (with and across shots), and sound changes attract attention." The ~3 s interval is our measured sentence pace, not from this paper. |
| Callouts per shot | 1 callout tied to the noun being spoken; add only callouts the narration names | https://link.springer.com/article/10.1007/s10339-020-01002-5 ; https://tecfa.unige.ch/tecfa/teaching/methodo/Moreno_Mayer00.pdf | Beege et al. 2021: "signaling is beneficial for transfer performance" (eta-p2 = .05; no effect on retention). Count of 1/shot is our reading of the reference reels (owner's notes), not a published number. |
| Caption reading rate | <= 20 characters/s; captions at 160-180 wpm are the broadcast norm, our narration runs faster, so chunk short | https://partnerhelp.netflixstudios.com/hc/en-us/articles/217350977-English-USA-Timed-Text-Style-Guide ; https://clevercast.com/bbc-subtitling-guidelines | Netflix: "Adult programs: Up to 20 characters per second". BBC summary: "The recommended subtitle speed is 160-180 words-per-minute (WPM)". **[measured by us]** 3.35-3.66 w/s x ~6 chars/word incl. space = ~20-22 chars/s, i.e. at the Netflix ceiling. |
| Caption block | max 2 lines, <= 42 chars/line; prefer 1 line; break before conjunctions/prepositions | Netflix URL above | "42 characters per line"; "Maximum two lines."; "Text should usually be kept to one line"; "The line should be broken: ... before conjunctions ... before prepositions". |
| Caption minimum on-screen time | >= ~0.3 s per word (1.2 s for 4 words) | https://clevercast.com/bbc-subtitling-guidelines | "a minimum period of around 0.3 seconds per word" (secondary summary of BBC guidelines). |
| Captions always burned in | yes | https://www.nexttv.com/news/mobile-videos-often-watched-without-audio-study-finds | Verizon Media/Publicis 2019: "92% view videos with the sound off on mobile"; "80% of consumers are more likely to watch an entire video when captions are available." |
| Integrated loudness | master at about -14 LUFS (YouTube's playback reference) | https://productionadvice.co.uk/youtube-loudness/ | Ian Shepherd: YouTube "changed this in 2019 and have been using exactly -14 LUFS since then." Not a YouTube-published number. |
| Speech-content loudness (alternative) | -18 LUFS is the AES distribution target for speech | https://productionadvice.co.uk/td1008/ | Summary of AES TD1008: speech/"Assorted" content "the recommended online Distribution Loudness is -18 LUFS". YouTube turns loud audio down to its reference; mastering at -14 avoids being quieter than neighbours (our inference). |
| Music bed under voice | music >= 20 dB below narration (strict); duck under every spoken line | https://www.w3.org/WAI/WCAG22/Techniques/general/G56.html ; https://tecfa.unige.ch/tecfa/teaching/methodo/Moreno_Mayer00.pdf | WCAG G56: foreground speech "20 db louder than the background sound". Moreno & Mayer 2000: "groups receiving music performed worse than groups not receiving music". |
| SFX density | only SFX that mark an on-screen event (cut, part movement, impact); no ambient filler | https://tecfa.unige.ch/tecfa/teaching/methodo/Moreno_Mayer00.pdf ; https://pmc.ncbi.nlm.nih.gov/articles/PMC5849648 | "groups receiving sounds performed worse (only in Experiment 2) than groups not receiving sounds." Cutting 2018: "sound changes attract attention." No published count per second. |

## (b) Reference reel measurements

All stats: ScrapeCreators `youtube/video`, pulled 2026-12-18. Transcripts: Fiber AI `youtube/transcript`.

| | NoMargin T05yxD8eE3M | Battle Physics q1Cc9TK05ao |
|---|---|---|
| Title | How People Hid Inside Working Chimneys in WWII | The Gun That Fires Through Its Own Propeller |
| Published | 2026-12-13 | 2026-11-15 |
| Duration | 71 s | 61 s |
| Views / likes / comments | 950,894 / 40,819 / 94 | 34,723,776 / 554,535 / 1,400 |
| Likes per view [measured by us] | 4.3% | 1.6% |
| Channel subs (youtube-com, same day) | 481 | 14.9K |
| YouTube AI label | none ("Auto-dubbed" audio) | "Made with AI" |
| Words (ex. [music]) / speech span | 239 / 0.18-71.56 s | 220 / 0.20-60.26 s |
| Words per second [measured by us] | 3.35 (201 wpm) | 3.66 (220 wpm) |
| Words spoken in first 3 s | 14 | 15 |
| ASR sentences / median s per sentence | 21 / 3.61 s | 20 / 3.12 s |
| Camera setups (owner's note, not measured) | not counted | ~16 in 61 s (3.8 s/setup) |
| Most-replayed data | not returned | 100 markers x 0.61 s; 1.00 at 0 s, 0.28 at 3.05 s, 0.12 at 6.1 s, 0.06 at 12.2 s, ~0 at 50-55 s, 0.008 at 58 s |

Structure, NoMargin (timestamps = ASR segment starts) [measured by us]
- 0.2-2.7 hook premise ("Hide inside a chimney while soldiers search below") -> 2.7-6.1 threat (flashlight hits your boots)
- 6.1-11.3 move -> **payoff 1 ~9.5-11.3 named term "the smoke shelf"**
- 11.3-15.6 complication (they light the fire) -> 15.6-21.0 move (into the cold kitchen flue)
- 21.0-27.5 complication (downdraft drags smoke onto you) -> 27.5-34.1 move -> **payoff 2 ~34.1 "a chimney extender"**
- 34.1 "Wait." complication (scent to the dog) -> 40.2-44.3 fix (damper) -> 44.3 "Then night falls" complication
- 48.4-55.6 move -> **payoff 3 ~55.6 "a flue liner"** -> 57.5 complication (hot pipe) -> **payoff 4 ~62.7 "a heat shield"**
- 64.6-71.6 closer back to the stakes ("people survived right here while enemy soldiers slept inches away")
- Pattern: problem -> fix -> named term, 4 times; a turn roughly every 5-7 s; named payoffs at ~10, 34, 56, 63 s.

Structure, Battle Physics [measured by us]
- 0.2-2.1 hook ("Pull this trigger and you'll shoot your own propeller off.") -> 1.5-7.6 why (1915, aim the whole plane)
- 7.6-16.7 attempt 1 (gun on top wing; mini-payoff 13.2-16.7 pilot hanging from the gun)
- 18.5-24.1 attempt 2 (Garros' steel wedges) -> **payoff 24.1-28.8 "it worked. In 18 days, he shot down three planes"**
- 26.6-33.1 twist (engine quits, Germans get his plane) -> 34.4-39.6 failed copy (steel-jacket bullets)
- 39.6-52.0 real solution (cam + rod) -> **payoff 50.6-54.0 "a gap that opened 40 times a second"**
- 54.0-57.2 consequence ("Fokker Fodder") -> 57.2-59.1 button that calls back to the hook ("It was pulling the trigger.")
- Pattern: three attempts, each with its own mini-payoff; turns every ~5-10 s; last line closes the loop on line 1.

Other transcripts pulled for comparison [measured by us]
- Battle Physics iOjSfnPil6U (13.3M views, 76 s): 2.93 w/s, median 2.61 s/sentence, opens "You just emptied a machine gun into a ship full of hydrogen, and nothing..."
- Zack D. Films ttuKeS5k4Uo (256M views, 32 s): 2.36 w/s, 5 long sentences (median 6.5 s), opens on the procedure itself.

Channel format check (does the long version win on these channels?) [measured by us]
- Battle Physics: 47 videos, all top Shorts 61-80 s -> long explainer Shorts are the winning format there.
- NoMargin: 7 Shorts, 61-71 s; the chimney Short (951K) is 19x the next best (49.6K).

## (c) Peer channels (top Shorts by YouTube "popular" order unless noted; pulled 2026-12-18)

| Channel | Subs | Style | Top Shorts: views / length |
|---|---|---|---|
| Battle Physics @BattlePhysics | 14.9K | stylized 3D, military engineering | 34.7M/61 s; 13.3M/76 s; 6.3M/80 s; 2.5M/66 s (AI-labeled) |
| NoMargin @NomarginDocs | 481 | 2.5D cutaway diorama, survival engineering | 951K/71 s; 49.6K/69 s; 45.4K/61 s |
| Zack D. Films @zackdfilms | 30M | 3D animated "how it works" | 256M/32 s; 217M/31 s; 167M/24 s |
| Jared Owen @JaredOwen | 4.46M | 3D cutaway "inside of" | 2.4M/60 s; 2.4M/60 s; 1.3M (Titanic, length not pulled) |
| Hidden Vault @HiddenVault-b6w | 49.9K | realistic 3D weapon mechanisms | 9.6M/132 s; 2.3M/130 s; 1.7M (length not pulled) |
| The Art Of War @theartofwarrr | 1.67M | animated WWII stories | 53.4M/23 s (search result, not channel-sorted) |
| Engineer Explain in hindi | n/a | 3D mechanism, Hindi | 1.8M/15 s (search result) |

Reading [measured by us]: the giant counts (Zack D., Art of War) sit at 23-32 s; mechanism/military explainers in our exact niche
reach 2-35M at 60-132 s. Length alone does not separate winners from losers here.

## (d) Open questions: no published source found

- **Shorts-specific cut rate.** Only unsourced vendor claims exist, e.g. OpusClip (https://opus.pro/blog/ideal-youtube-shorts-length-format-retention):
  "high-performing Shorts average one cut every 2-4 seconds" and "a new visual or story beat every 5-7 seconds". No sample or method is given,
  so we do not use them as targets. Fix: measure ourselves once frames can be pulled (ffmpeg scene detection on the two reference reels).
- **Camera-move frequency and types** (push-in, orbit, parallax dolly): no published study. Owner's notes only.
- **Callouts per shot / per second**: signaling research supports callouts, but gives no count for vertical video.
- **Caption size, position, words per screen, emphasis colour** for Shorts: YouTube publishes no safe-area or caption-style spec we could find.
  Broadcast rules above (42 chars, 2 lines, 20 cps) are the only numeric sources; "one yellow keyword" is the reference reels' style, not a rule.
- **SFX per second / SFX level**: none. Only the coherence-effect caution.
- **Viewed-vs-swiped-away benchmark** (what % is "good"): YouTube publishes the metric, not a benchmark. Vendor numbers (e.g. OpusClip
  "50-60% of viewers who drop off do so within the first three seconds") are unsourced.
- **True-peak ceiling for YouTube** (-1 dBTP is common practice): the AES77/TD1008 pages we could read do not show the value.
- **YouTube's -14 LUFS** is an independent measurement (Production Advice), not a YouTube-published spec.
- **Most-replayed heatmap** is not a retention curve; YouTube does not document it as one. Used here only as a shape signal.
- **Hook timing with numbers from YouTube itself**: none; "first three seconds" comes from vidIQ citing a third-party analyst.
