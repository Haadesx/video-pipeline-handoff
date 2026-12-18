# Shorts factory

Makes faceless animated Shorts about the hidden mechanism inside everyday things. From no input at all to a folder you can review. It never uploads anything.

## Use it

```
./sf make --films 2 --hours 8      # before bed
cat MORNING.md                     # in the morning
```

| Command | What it does |
| --- | --- |
| `./sf make --films N --hours H` | Finishes whatever was interrupted, then keeps making films until N are good enough or the time is up. |
| `./sf make --films 1 --topic "Why ..."` | Makes your idea first. |
| `./sf resume <folder name>` | Continues an interrupted film where it stopped. |
| `./sf status` | What was made, dropped or left unfinished. |
| `./sf check` | Ten seconds of self-checks, offline. |

Each film lands in `episodes/<date>-<topic>/out/`: the film (`.mp4`), `cover.png`, `captions.srt`, `youtube.json` (titles, description, tags), `sources.md` (every line with the passages that prove it), `contact-sheet.jpg` and `report.json` (measurements, scores, cost).

## Every night

**Switched off since 16 December 2026, 17:02, by the owner, who schedules it again.** The file is still there. To turn it on:

```
launchctl enable gui/$(id -u)/local.shorts-factory.nightly
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/local.shorts-factory.nightly.plist
```

A macOS timer, `~/Library/LaunchAgents/local.shorts-factory.nightly.plist`, runs `make --films 2 --hours 8` at 23:00. The Mac must be on, plugged in, and you logged in. If it was asleep, the run starts when it wakes.

```
launchctl bootout gui/$(id -u)/local.shorts-factory.nightly                                              # off, until the next login
launchctl disable gui/$(id -u)/local.shorts-factory.nightly                                              # off for good (enable turns it back on)
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/local.shorts-factory.nightly.plist               # on
launchctl kickstart gui/$(id -u)/local.shorts-factory.nightly                                            # run it now
```

Its log is `~/Library/Logs/shorts-factory.log`. It starts Python directly and logs to the internal disk because macOS lets a timer do neither through `bash` nor on an external drive.

**Waiting is normal.** On weekdays the provider charges double from 01:00 to 04:00 and 06:00 to 10:00 UTC (in New York winter time 8 to 11 pm and 1 to 5 am). No film starts then, or within 45 minutes before. This also holds when you start it by hand. To ignore it, empty `double_price.utc_hours` in `config.json`.

**One night costs at most four films**, about $2 at list price. It stops after two ready ones, or after four that were weak or ran out of money. It asks the provider's free usage meter before every film and starts nothing once your plan is used up. If a reply is ever charged to your balance instead of the plan, the run stops at once, and nothing runs again until you delete `logs/balance-charged`.

## How a film is made

1. **Topic** (`story.py`). Fourteen ideas from six random fields, ranked by a second reader. Nothing close to `history.jsonl` is repeated.
2. **Research** (`research.py`). Up to six independent publishers. A topic that one of them disputes is dropped. A fact is kept only if two of them state it, each with a quote that is really on the page and that a separate reader accepts.
3. **Script** (`story.py`). Three writers with three angles, one editor, one rewrite. Then every line, spoken and shown, is checked against the facts while someone else reads it aloud for stumbles. Only rejected lines are rewritten, and they and their neighbours are judged again. A line that never becomes true goes back to its last proven version or is cut.
4. **Voice** (`voice.py`). Local Qwen3-TTS voice (speaker Vivian, warm leaning-in instruct). Whisper finds when each word is spoken. That clock drives everything after it.
5. **Plan** (`art.py`). A director picks the one place where the film happens, the drawings, and their handles. A handle is a number from 0 to 1 that changes one thing in a drawing: `flap` is 0 when it is shut and 1 when it is open. For every shot the director writes where each handle stands when it begins and when it ends. So a valve that was shut stays shut until somebody opens it, in every shot of the film. Before anything is drawn, a second reader holds the plan against the words and against reality. It looks for moments that cannot exist (a flame burns while its gas is shut off), for jumps that nobody explains, and for movements filmed from a side where nobody can see them. The director repairs its own plan, up to twice. This takes ten to twenty-five minutes of the hour a film needs, and it is where most mistakes are caught.
6. **Drawings** (`art.py`, `library/`). About sixty everyday objects are on the shelf, most of them whole and cut open. Anything else is drawn three times by an artist who sees two good drawings and everything this film already has. One reader who is not told what it is has to name it, another looks for missing and loose parts, and it is corrected up to twice. Good new ones join the shelf.
7. **Handles** (`art.rig`). The model writes what each handle does to a drawing. Then it sees photographs of the drawing at exactly the moments the film will use, and corrects itself.
8. **Place** (`art.paint`). What the object stands on and what is behind it is painted once, for the whole film.
9. **Shots** (`art.py`, `stage/`). The stage puts the place, the main drawing and the positions of its handles into every shot, so no two shots can contradict each other. The animator only directs: where the camera is, which handle moves on which word, and small extras such as steam or a hand. The stage sees to the rest by itself: every handle ends where the next shot begins, a cause moves before its effect, the camera is close to whatever moves, a view from inside fills the picture, and a label sits beside its part and goes with it. It learns from two finished shots (`stage/examples/`), sees photographs of its own work, gets a critic's notes, and tries again. The weakest shot is served first, and the best take always survives.
10. **Viewer** (`run.py`). One tough viewer says for every shot whether the picture shows what the words say, and which objects changed their look. Then it scores the whole film next to a bad example (the old GPS film) and a good one (the old propeller study), and names the weakest shots. Those are redone, and the better version stays. Do not trust its number alone: it has been two to three points kinder than independent reviewers.
    A second reader looks only for truth. It sees four to eight pictures of every shot, thinks, and names the shots that are not how the thing really works. They are redone first. A film that stays false is kept, but marked weak with the reason. It found the false shot in the clock film of 16 December twice out of two, and raised nothing on the hard drive film, which is true. It does not catch everything, so look at a film before you publish it.
11. **Film and package** (`film.py`, `package.py`). Every frame is rendered, sound is brought to -14 LUFS, the file is measured, and title, description and cover words are fact-checked.

## What stops what

Nothing stops the night except five crashes in a row, or a missing program at the start. A failed line is rewritten, a failed shot is redrawn, a failed topic is dropped for the next one, and an outage is waited out without giving up the film. A killed run loses only what was being made at that moment. A film below the bar (`ready_at` in `config.json`) is kept and marked weak, and another one is started.

## Settings (`config.json`)

Which model, voice and painter answer is chosen in a settings file: `SF_CONFIG=profiles/rig.json ./sf make ...` (the rig), `SF_CONFIG=profiles/cloud.json` (no model at all), or a `config.local.json` of your own. See [docs/BACKENDS.md](docs/BACKENDS.md).

`model` (any OpenAI-style endpoint; `parallel` is how many requests it sends at once, 8 of the 20 your plan allows), `double_price` (when no film starts), `usd_per_film` (hard cap at list price, counted from what the provider reports), `art.takes` and `art.rounds` (how hard it tries per shot), `ready_at` (the bar), `voice.name`, `search.engines`.

It borrows three things from elsewhere on this Mac: the voice and Whisper models in `../video-factory`, the free search adapter in `~/.hermes/hermes-agent`, and the headless Chrome in `~/.cache/hyperframes` (or set `SF_CHROME`).
