# Video pipeline — full state brief for Claude

> **Repo layout** (read-only snapshot, 2026-12-17):
> - `README.md` — this state brief (sections 0–9 below).
> - `shorts-factory/` — the working pipeline: `factory/`, `stage/`, `prompts/`, `docs/`, `styles/`, `tools/`, `library/`, `notes/`, `remotion/src/`, `check.py`, `sf`, episode reports, experiment write-ups. `node_modules/`, virtualenvs, model weights and media files > 6 MB are omitted; secret key in `config*.json` redacted.
> - `video-factory/` — the Video Factory repo tree at branch `wip/vf-unshackle-1215` (tracked files; includes the `src/`, `tests/`, `docs/`, `remotion/`, `verification/`, TDD reports).
> - `docs/` — the 2,033-line Video Factory independent review, `vf-groundfix-20261217/` (grounding-gate DIAGNOSIS/BASELINE/RESULT), `delegation-model-routes-20261216/` (model_map validation), `VIDEO-FACTORY-WIP-STATE-20261216.md`, `plans-20261216/`, git logs.
>
> Paths in the brief are absolute paths on the operator's Mac (`/Volumes/Auxilary/Hermes/...`); in this repo the same trees sit at the top level.

**Snapshot: 2026-12-17, ~21:15 EST.** Owner: Varesh. Hosts: Mac (MacBook Pro M2 Max, working drive `/Volumes/Auxilary`) + `ai-rig` (Linux, RTX 5090 32 GB). Written by Hermes (default profile, deepseek-v4.1-flash + qwen4 workers) as the handoff for Claude, who has ~$500/week of Claude credit to make the whole pipeline work perfectly.

**How to use this document.** It is self-contained: you can read it without the filesystem. Absolute paths are the operator's Mac; where a claim comes from a file, the path is given so it can be read. Sections 3–4 are what was done, section 5 is where it stands, section 6 is the list of things already rejected (do not redo them blindly), section 7 is the open work.

---

## 0. Ground rules (owner's standing constraints — do not violate)

1. **No invented rules.** Anything that looks like a quality "guideline" must come from a published source with a URL. Owner (verbatim): *"You don't write the guidelines down. You search on the internet. You find out exactly where it's written. There are multiple guideline rules. Do research on it first. Don't think you're the smartest thing in the room. You're not."* The sourced rules live in `docs/ANIMATION-STANDARDS.md` (182 lines, every rule cited) and its research memos `docs/research/animation-{A,B,C,D}*.md`.
2. **Everything reversible.** New work goes to a copy, a branch, or a new dir; nothing is deleted in place (trash/move/rescue copy instead). Blender experiment is contained in one dir with a teardown script.
3. **Local models only for video work** ("Using only local models"): qwen4-35B on ai-rig for all LLM stages; Krea2 for stills; Wan 2.2 for I2V; Qwen3-TTS (on the Mac) for voice. No paid generation APIs.
4. **No publishing, no uploads, no auto-approval.** Local review package only. The shorts-factory README: "It never uploads anything."
5. **Report measured numbers; keep failures; never claim without a read-back.** A subagent's "done" is a claim, not proof — run its check yourself. The factory's own "viewer" score runs 2–3 points kinder than an independent reviewer (shorts-factory README says so). Every image/quality verdict in this document is a vision-model score (0–10) and is a soft signal.
6. **When blocked twice, stop and report** instead of grinding.
7. **The owner dislikes jargon.** Report outcomes in plain language; keep tool tallies in files.

---

## 1. TL;DR — where the pipeline stands (2026-12-17)

- **Shorts Factory** (`/Volumes/Auxilary/Hermes/shorts-factory`, `./sf` CLI) works end-to-end, fully local, from topic to finished 1080×1920 30 fps short in 10–33 min at $0. Latest film: "How touch displays work" `20261217-0206-…`, 52.17 s, 14.4 min, 241 model calls, viewer 8/10 (self-score), LUFS −14.39.
  - Script + research + voice are accepted by the owner ("the script writing and the research material are good").
  - **Animation/graphics quality is the wall.** The owner rejected the rendered films' animation: *"the animation needs serious work, the pipeline kind of sucks"*; *"the finger looks like a fucking sausage"*.
- **What was built to attack that** (all in `shorts-factory/`, commits 2026-12-17): a Remotion 4.0.548 kit + QC (`remotion/`), a Krea2 illustration path, Wan 2.2 image-to-video clips, a contained Blender lab on the rig, a sourced animation standard, three reference-reel studies, a **2.5D cutaway "world" renderer (`WorldFilm`)**, an **ink-silhouette pipeline (`InkFilm`)**, and a **style system** (`styles/*.json`). None of it is wired into `factory/run.py` yet — they are separate renderers with proof renders.
- **Current best look**: the 2.5D cutaway `WorldFilm` (NoMargin-style reference) — still frame vision **8.5/10**, 12-frame sequence **6.5/10**; ink-silhouette animated proof **8.0/10** vision, but motion QC 5/10.
- **Video Factory** (`/Volumes/Auxilary/Hermes/video-factory`, the stricter "content factory" pipeline from November) is **blocked and parked**. Its whole working tree is committed on branch `wip/vf-unshackle-1215` (268 files, `b2231b5`); `main` is clean. Its last two live production runs produced **0 of 2 Shorts** because the claim-grounding gate rejected every proposed claim. A verified fix exists (356/356 tests green, commit `01cbb1e`, 3 files +39/−13) but is NOT merged — `01cbb1e` does not exist in the video-factory repo. Stands instruction: *do not reopen this pipeline until the grounding-gate decision is made.*
- **Delegation** (Hermes, default profile): `delegation.backend: model_map` (official `advanced-delegation` plugin v1.2.1) with 5 named routes; `delegate_task(tasks=[{goal, context, option: "qwen4"}])`. Default route `qwen4` (local). Validated with a 3-model parallel dispatch. Details in §3.2.

---

## 2. Machines, models, paths

### 2.1 The two hosts

| Host | What | Access |
|---|---|---|
| **Mac** — MacBook Pro M2 Max | Hermes control plane, `/Volumes/Auxilary` (1.9 TB; 863 GiB used, 1.0 TiB free at 2026-12-17), all repos, Remotion renders, Qwen3-TTS on MPS, whisper, ffmpeg | local |
| **ai-rig** — `hermes-linux`, Ryzen 9 9950X3D + RTX 5090 32 GB, 96 GB RAM | Basalt v0.7.3 LLM engine, ComfyUI (Krea2 stills, Wan 2.2 i2v), Blender lab | `ssh hermes-linux` (Tailscale) |

ai-rig LLM router: **`http://100.116.103.79:11500/v1`** (router swaps engines per model id; it also answers on the tailnet name `ai-rig.tail6d5242.ts.net`). **Reachable only from devices on the Tailscale tailnet (i.e. this Mac — the router binds to that tailnet IP only); a cloud VM has no route to it.** Auth via the router API key (`config.json` `model.key_cmd`; do not print it). The router holds one LLM engine at a time.

### 2.2 Models on ai-rig (measured)

| Model id | Engine | Notes |
|---|---|---|
| `qwen4-35b-uncensored-basalt` | Basalt v0.7.3, NVFP4 pack, `qwen4-basalt.service` (:8096 behind router), **ctx 262 144**, vision **on** (Qwen's own encoder, PR jesdga95/basalt#1263) | Production model for shorts-factory. Journal: "slots 64 × up to 262144 ctx, others queue". Decode ~420–500 tok/s prose, ~900 on structured JSON; **225 tok/s effective** over a whole film (190 calls, 2,157 model-seconds). |
| `qwen3.8-flash-next-abliterated-basalt` | Basalt v0.7.3; the 125B pack with a grafted vision projector | 3 slots × full 131 072 ctx (`--parallel 3 --slot-full-context`); ~110 tok/s per stream at 3-way, aggregate ~293 tok/s (single-stream 291–330); VRAM 31.6/32.6 GB, the ceiling. Vision added 2026-12-16 by grafting the official `mmproj` (907,543,296 B, sha256 f0f352a9…2d9) into the pack (`vision/mmproj`, undo dir kept). |
| `ornith-35b-uncensored-ninfer`, `27B-NInfer-Qwen38-Abl-262K`, `Basalt-FN-Abl` | legacy ids listed by the router | do not use |

Krea2 (stills): LoRA-free Krea2 graph on the same rig, ~10 s per 1080×1920 image, 8 steps. GPU flip: `systemctl --user stop qwen4-basalt` → `ai-comfy-start` → generate → `ai-comfy-stop` → `systemctl --user start qwen4-basalt` (needed because the card is 32 GB; the Krea2 instance at :8188 has `--disable-all-custom-nodes`).
Wan 2.2 I2V: needs the full-stack ComfyUI (`bash /srv/ai/migration/wan-bootstrap/run_comfy.sh start`, wait; check `/object_info` lists WanVideoModelLoader). 49 frames @16 fps, 720×1280 → 3.06 s clip, ~100–115 s a clip incl. load; peak 15.4 GB.
Blender: **contained lab** `/srv/ai/blender-lab-20261217/` on the rig (Blender 5.3.1 portable, HOME redirected, `teardown.sh` deletes the whole dir; README `shorts-factory/experiments/blender-lab-20261217/README.md`). Cycles OptiX at 1080×1920, 64 spp, denoise: **2.5 s/frame** on the 5090 (2.1 s with qwen4 loaded).

### 2.3 Model routes (Hermes delegation, default profile)

Config `~/.hermes/config.yaml` (backup `config.yaml.bak-delegation-20261216T230646`):

```yaml
delegation:
  backend: model_map
  oneshot_max_children: 4
  backends:
    model_map:
      default: qwen4
      options:
        - name: qwen4        # ai-rig / qwen4-35b-uncensored-basalt  (local, free; default)
        - name: flashnext     # ai-rig / qwen3.8-flash-next-abliterated-basalt (local 125B, single engine)
        - name: glm-flash     # opencode-go / glm-5.3-flash (cheap remote)
        - name: deepseek      # opencode-go / deepseek-v4.1-flash (same as the orchestrator's model)
        - name: deepseek-high # opencode-go / deepseek-v4.1-flash + reasoning_effort: high
```

- Call: `delegate_task(tasks=[{"goal": "...", "context": "...", "option": "qwen4"}, ...])`. No `option` → the default route (`qwen4`). **Never batch `qwen4` and `flashnext` together** (one rig engine at a time; the router swaps).
- The backend is pinned when a session's tools are built: a config change applies from the next session (`/new`) or `/delegation model_map --now`. A headless `hermes chat --query-file F --oneshot -Q` session picks it up fresh.
- Validated 2026-12-16 (evidence `/Volumes/Auxilary/Hermes/delegation-model-routes-20261216/VALIDATION.md`): one batched call with `qwen4` + `deepseek` + `glm-flash` → 3 completed, models echoed in each result's `route` object (qwen4-35b-uncensored-basalt / deepseek-v4.1-flash / glm-5.3-flash); sums 391/323/493 correct, 22.7/16.6/16.6 s. Repeat dispatch left the config byte-identical. No-option tasks → qwen4 (3 children, 17.1/20.8/21.8 s, total 22.0 s). `deepseek-high` shows `reasoning_effort: high`.
- Measured child prompt size: **58–62k input tokens** per subagent (61,510 / 62,079 / 58,679). 4 in parallel on qwen4 ≈ 240k ≤ 262 144 ctx.
- Other providers (opencode-go subscription, Empero, google) exist; zurelay is unfunded — do not route there. Do not edit `delegation.*` for a one-off task.

### 2.4 Where everything lives (paths)

| Path | What |
|---|---|
| `/Volumes/Auxilary/Hermes/shorts-factory` | the working factory (`./sf`, `factory/`, `stage/`, `prompts/`, `episodes/`, `remotion/`, `tools/`, `docs/`, `styles/`, `experiments/`, `library/`, `logs/`) |
| `/Volumes/Auxilary/Hermes/video-factory` | the other factory from November (git; branch `wip/vf-unshackle-1215` checked out, `main` clean, 66 commits) |
| `/Volumes/Auxilary/Hermes/vf-astra-20261212-2038` | Dec 12–15 Video Factory working dirs; `BRIEF-STATE.md` (229 KB, last checkpoint 2026-12-15 20:29), `WIP-STATE-20261216.md`, `fresh-1301-rescue/` (text rescue of the deleted `fresh-1301`) |
| `/Volumes/Auxilary/.Trashes/501/fresh-1301` | the deleted (in Trash, restorable) Dec 14–17 candidate tree; contains `constraints-1215-1843/groundfix/` (fix result + DIAGNOSIS) and its `repo` |
| `/Volumes/Auxilary/Hermes/Video-Factory-Independent-Review-2026-12-15.md` | 2,033-line audit of Video Factory (snapshot Dec 15 19:15) — the single best read on the Video Factory |
| `/Volumes/Auxilary/Hermes/delegation-model-routes-20261216/` | delegation validation artifacts |
| `/Volumes/Auxilary/Hermes/system-architecture-20261217/` | Archify system-architecture map (HTML + JSON), produced 2026-12-17 19:04 |
| `/Volumes/Auxilary/Hermes/plans-20261216/` | W-A / W-B workstream briefs + `HANDOFF-20261216-night.md` |
| `/Volumes/Auxilary/Hermes/vf-motion-20261212` | motion research report (`REPORT-BACK.md`): ≥91 % of sampled frames one flat colour in the three exported Shorts |
| `~/.hermes/` | Hermes config/skills/state (default profile). Skills: `shorts-factory-youtube` (the operating manual — long, current), `blender-scene-lab`, `advanced-delegation:model-routing`, `agent-delegation-orchestration` |

---

## 3. The three sessions since yesterday (Dec 16 → Dec 17)

### 3.1 Session 1 — Dec 16, 19:28–20:22 EST — "use Qwen4 35B locally to make a video"

Ask (verbatim): *"the AI automation pipeline for video generation is already up and running. My question is, can we wire it or use Qwen 4 35B locally to make a video? Try it."*

- Pointed shorts-factory's `config.json` at `qwen4-35b-uncensored-basalt` on the ai-rig router (backups `config.json.bak-opencode-*`, `-qwen4-35b-*`).
- Made the first fully local film: **`episodes/20261216-1932-how-a-touch-lamp-knows-your-finger-is-there`** — verdict `ready`, **10.9 min**, 41.03 s, 1080×1920 30 fps, LUFS −14.32, A/V offset 0.067 s, faults [], 10/10 shots "shows: yes", viewer **8/10**; 190 model calls / 2 157 model-seconds (~225 tok/s effective).
- This episode is the baseline the rest of Dec 16 compares against.

### 3.2 Session 2 — Dec 16, 20:30–23:22 EST — Qwen3.8 Flash-Next A/B, vision fix, animation levers, Danny Why rules, delegation model_map

This is the session that wrote this brief. Chronology:

**A. Flash-Next vs Qwen4 A/B (the bigger local model).**
- Switched `config.json` to `qwen3.8-flash-next-abliterated-basalt` (backup `config.json.bak-qwen4-35b-20261216T2033`), `parallel: 2` initially.
- First run crashed in `rig-judge`: `HTTP 400 … "this server was started without image input (--vision), so it cannot read images"`. The factory sends images to its model at 5 QC stages (`prop-blind`/`prop-judge`, `rig-judge`, `critic`, `watch`, `truth`). A text-only endpoint either crashes (`watch`, `truth`) or, for the other three, silently falls back to blind defaults and fabricates scores (log shows `nobody looked at it`, `N of N moments are as planned`).
- Adding `--vision dynamic` failed: *"this model file has no vision projector (vision/mmproj); drop --vision"*. Fix: downloaded the official projector from the gated HF repo `orcarouter/Qwen3.8-Flash-Next-Uncensored-GGUF` (`mmproj-Qwen3.8-Flash-Next-Uncensored-F16.gguf`; 907,543,296 B; sha256 `f0f352a97a62a057f3aecdb597cac664762cea2ca23f7b16ec92eee28c5572d9`, verified against HF `x-linked-etag`), wrote `graft_vision.py` (pack_vision-style append-section + meta) and grafted `vision/mmproj` into the 124 GiB pack (`/srv/ai/basalt-test/orca-abliterated.basalt`, undo dir kept). Restart → projector loaded 68.4 GiB in 16 s, `images=on`; an image through the router read correctly.
- Quarantined the blind-judged cache (`props/`, `cast.json`, `set.json` → `blind-cache/`) and resumed the same topic: **`20261216-2032-a-vinyl-record-s-groove-is-the-sound-itself`** — ready, **20.6 min**, 38.43 s, viewer **7/10** ("the record changing color in the second shot is jarring"), 239 calls; per-shot scores `[5,6,5,4,5,8,8,5,8,8]` (mean 6.2, 4 ≥ 8).
- **3 full-context slots**: checked `basalt serve --help` — `--max-context` is shared by default, `--slot-full-context` gives each slot the full window. Changed `/srv/ai/basalt-service/start.sh` to `--max-context 131072 --kv int8 --parallel 3 --slot-full-context --spec 8 --vision dynamic` (backups: `start.sh.bak-novision-20261216`, `start.sh.bak-par1-20261216`). Measured: 3 concurrent requests each ~110 tok/s, aggregate ~293 tok/s (same as single-stream 291–330 — decode is memory-bound), all done in the same 16 s window, VRAM 31,575/32,607 MiB, KV 1.1/6.1 GiB elastic, **3 is the ceiling**. Set `config.json model.parallel = 3`.
- **Cheap animation levers**: `config.json art.takes 3→5`, `art.rounds 3→5` (good 8, browsers 4 unchanged); added 2 worked examples to `stage/examples/` (from the 7/10 touch-lamp takes → now 4 examples: `kettle.md`, `toaster.md` + 2). Re-ran the same topic: **`20261216-2147-…`** — **33.2 min**, 38.53 s, viewer **8/10** ("I would stay. The opening hook is strong"), 247 calls; per-shot mean **5.3** (down from 6.2) — continuity issue: record white/silver in shots 1–6 → black in 6–10, tonearm redesigned. Net: viewer score up, shot-score down, time +65 %. Continuity remains structural.
- Killed the blind run at 21:03 after diagnosis; earlier "5/10 score" / "2 of 2 moments as planned" outputs from the blind phase were not real verdicts.

**B. Danny Why lessons → prompts (YouTube growth video `QH4A3l6ht_A`: "The Easiest Way To Get Monetized on YouTube", 817k views, 18:52, 148 segments; transcript `shorts-factory/notes/transcripts/yt_QH4A3l6ht_A.txt`, notes `notes/2026-12-16-dannywhy-monetization-video.md`).**
- Each video is judged alone; subscribers don't deliver views. Two gates: click (title+thumbnail), then watch. YouTube's goal is dwell time. Audio/story ≥ visuals. Structure like a game: hook = tutorial, then **multiple quests/payoffs** — not one promise → one payoff at the end.
- Edits: `shorts-factory/prompts/writer.md` (tutorial hook, multiple small payoffs, title/hook promise) and `factory/package.py` (title/cover must be "the promise the film keeps in its first seconds"); `video-factory/src/contentfactory/prompts/script.md` got the same bullets (commit `17b09af`, pytest `tests/test_cf_prompts.py` green).
- Prompt edits only apply to runs started after the edit (WRITER/ANIMATOR load once at import).

**C. Delegation model_map (this is what §2.3 describes).**
- Investigated the official `advanced-delegation` plugin (v1.2.1, already installed and enabled; repo `NousResearch/hermes-official-plugins/advanced-delegation`; requires Hermes ≥0.22.5, ours is v1.0.6+11). Docs confirm the built-in `default` delegation has **no** per-task model parameter ("the pin is global"); Kanban has its own per-task override; the plugin is the official per-task mechanism. No code changes needed.
- Configured the 5 routes (above), `delegation.backend: model_map`, `delegation.oneshot_max_children: 4`, `default: qwen4`; validated 3-model parallel + default fallback + effort override (§2.3 evidence).
- Skill `agent-delegation-orchestration` got a "Model routes — per-task model choice" section; memory updated. Backup `~/.hermes/config.yaml.bak-delegation-20261216T230646`.

**D. Two workstreams handed to subagents (deepseek subagents, dispatched 22:47; the switch to model_map hadn't happened yet).**
- **Workstream B — park Video Factory** (COMPLETED, 158 s): branch `wip/vf-unshackle-1215` from `main` @ `17b09af`; commit **`b2231b5432e4ed0f46c1527a8ef7c11022f57cc7`** (268 files, +49 906/−125); main clean; note `/Volumes/Auxilary/Hermes/vf-astra-20261212-2038/WIP-STATE-20261216.md`; nothing excluded (largest untracked file 1.3 MB). Verified by its own script (11/11).
- **Workstream A — three.js hero-shot proof** (INTERRUPTED at 23:21 at owner's request). Files left in `shorts-factory/experiments/three-proof/`: `shot.html` (584 KB, three.js 0.183.2 + scene inlined), `scene.js` (18.8 KB, V-groove + stylus scene, `window.seek(t)` deterministic), `shoot.py`, `check.py`, `page.template.html`, `out/probe-sheet.jpg`. **At 2026-12-17 the proof was finished and PASSED** (see Session 3 / §1): `REPORT.md` exists now: `check.py` 6/6, 0.444 s/frame, 120 frames 53.24 s, deterministic, WebGL 2 on SwiftShader (ANGLE/Vulkan LLVM 10.0.0), motion min 1.09 / mean 1.47 (no still half-second), WebGL readback works without `preserveDrawingBuffer`.
- 23:21 the owner said stop everything and continue on a new chat; a paste-ready prompt was given (see Session 3).

### 3.3 Session 3 — Dec 16, 23:21 → Dec 17, 19:06 EST — the overnight and day build ("the new chat")

This is the biggest session: ~19.7 h wall (23:21 → 19:06), ~2,300 message rows. It started from the prompt in §3.2-D and ran through the night. What it did:

**C0. Pickup (23:21–23:26).** Finished and verified the interrupted workstream-A three.js proof: `experiments/three-proof/REPORT.md` was written at 23:26 (check.py 6/6, 0.444 s/frame, 120 f, deterministic, WebGL2 on SwiftShader). Then confirmed a qwen4 subagent had really run on the routing options (`option: "qwen4"`).

**C1. Video Factory grounding fix (00:03–01:12).**
- Ask: *"fix the grounding thing that you mentioned in the Video Factory"* → *"you're the orchestrator. Use subagents"*.
- Located the gate: the held joined candidate `…/constraints-1215-1843/join/` (tree `3eca2cd6…`, result HELD) failed `tests/test_actor_attribution.py::120 test_ground[minus]` — a reversed relation ("the amplifier gain changes the microphone sensitivity" vs "the microphone changes the amplifier gain") survived as a pending proposal and the selector could see it. Protected set 356 tests: 310 passed, 46 failed.
- A qwen4 worker produced `groundfix/DIAGNOSIS.md` (28 KB): three failure families (46 ids) — (A) over-acceptance (29 ids): `common_ground.verify` accepts on verbatim quote + literals alone; `ledger.passage_supports` (the tree's only semantic predicate, 43/43 truth-table match) had **no production caller**; (B) judge over-rejection (12 ids): `factcheck._judge_ledger` requires a persisted receipt shape the ground path never produced; (C) missing-review `LedgerError` and downstream (5 ids): `ledger.from_research` raised "independent publisher review missing or pending" and crashed `factcheck`/reopen.
- Fix (commit **`01cbb1e`** on top of `e53489e`, 3 files, +39/−13): `common_ground.py` — per-source `passage_supports` filter gated on `source_policy.independent()`; `ledger.py` — `from_research` returns a draft instead of raising; `reviewed_sentence` binds judge decisions + per-quote `passage_supports`; `factcheck.py` — `_judge_ledger` separate path.
- Result: **356/356 passed, 0 failed** (via `bin/envrun.sh`, HOME=join/review-home; baseline 310/46). Focused `tests/test_actor_attribution.py`: 41 passed. Files: `…/groundfix/{RESULT.md, DIAGNOSIS.md, BASELINE.md, 2014.protected.fixed.xml}`. **Not merged** into the video-factory repo.
- Note: the candidate tree now lives in Trash (`/Volumes/Auxilary/.Trashes/501/fresh-1301/constraints-1215-1843/groundfix/repo`).

**C2. Music bed (00:01).** `factory/sound.py` `bed(n)` — fixed-phase Am/F/G triad pad (6 s holds, 1.5 s crossfades, 0.11 Hz tremolo, fades, peak 0.02), mixed in `voice.mix()` beside the room tone; loudness unaffected (−14.26 LUFS on the 38.5 s vinyl film); deterministic, synthesised (no files). `check.py` `underscores()` asserts it.

**C3. Voice: Kokoro → Qwen3-TTS (01:16–01:55).** Owner rejected all Kokoro voices and all Qwen speakers except the controlled ones; considered Sesame CSM (deleted), MOSS (skipped), chose **Qwen3-TTS-12Hz-1.7B-CustomVoice**, speaker **Vivian** (sample #7), instruct "Warm, curious young woman, leaning in close, telling one friend something surprising.", speed 1.0, on the Mac (MPS; ~1.2× realtime). Model + venv in `shorts-factory/experiments/tts-top/` (4.5 GB, Apache-2.0, `qwen-tts`). `config.json` voice block now holds speaker/instruct/model/python; `factory/speak.py` loads `Qwen3TTSModel.from_pretrained(..., device_map="mps", dtype=torch.bfloat16)`; `factory/voice.py` sends `{model, voice, instruct, lines}` (no `voices` key). `check.py` gained a `speaks` check (runs the engine end-to-end ~12 s; 16-bit mono, ≤4.5 s, RMS>0.01, speed 1.2 shortens the line). Detail: `shorts-factory/references/tts-engine-options.md` (skill file).

**C4. "Make a new video explaining how touch displays work" (02:06–02:22).** Local only. **`episodes/20261217-0206-how-touch-displays-work`** — ready, **14.4 min**, 52.17 s, 241 calls, viewer 8/10, LUFS −14.39. Result: *"the animation needs serious work, the pipeline kind of sucks"*. This film is the subject of all the Remotion work that followed.

**C5. Animation guideline research (02:31–03:00).** Owner: *"you don't write the guidelines down. You search on the internet"*. Result: `docs/ANIMATION-STANDARDS.md` + 4 evidence memos `docs/research/animation-{A-classic,B-designsystems,C-video-pacing,D-anatomy-appeal}.md` (Disney 12 principles / The Illusion of Life; Williams; Material 3, Apple HIG, IBM Carbon, NN/g, Adobe Spectrum; givemotion/showtime pacing, measured Shorts retention 0.93@5 s → 0.49@10 s; hand anatomy & appeal). Numbers to remember: M3 standard cubic-bezier(0.2,0,0,1), durations 50–200/250–400/450–600/700–1000 ms (M3 Expressive is springs now); Carbon productive (0.2,0,0.38,0.9) 70/110/150/240/400/700 ms; NN/g 100–500 ms, exit ~60–80 % of entrance; givemotion change every 0.4–1.5 s, hold ~1 s + 0.25–0.3 s/word, stagger 40–90 ms; a finger is ≈5 widths long, 3:3:4 segments, nail ½–⅓ of last segment and 3/5–3/4 of finger width, pad compresses on press. A uniform rounded rectangle is the "sausage". `docs/ANIMATION-GUIDELINES.md` is a superseded unsourced v1.

**C6. The "fresh-1301" deletion + rescue (02:58–03:17).** The owner deleted ~300 GB from the Auxilary drive (`fresh-1301`, the Video Factory candidate tree) to Trash. First response was a botched `du` — owner: *"Stop running the du command."* Then an rsync rescue of text files (< 20 MB, ex `repo`, `node_modules`, `.git`) → `vf-astra-20261212-2038/fresh-1301-rescue/` (601,872 files). `fresh-1301` sits in Trash (restorable).

**C7. Overnight build (03:05–05:00) — Remotion.** Owner's brief: *"By the time tomorrow I wake up, I need a production pipeline for videos to be on par with big YouTubers … animations, VFX, graphics, and everything included."* Doc `shorts-factory/docs/OVERNIGHT-20261217.md` (90 lines).
- R2: Remotion 4.0.548 + React 18.3.1 project `shorts-factory/remotion/` (own chrome-headless-shell; `node_modules` APFS-cloned from video-factory's remotion). `src/kit/` components: Finger (anatomy model), Glass, Grid, Glow, Ripple, Particles, Caption, SyncCaption, Camera, Stage, Chip, GridSweep, Callout. `TouchHeroV2` 5 s shot (`out/touch-v2.mp4`, 150 f, 0.085 s/frame). Vision read: the finger still "reads as a carrot". Rejected by owner: SVG/GSAP v1 film animation — *"really terrible"*; the first Remotion pilot — *"the finger looks like a fucking sausage"*.
- R3: `remotion/qc.py` — automated motion QC (stillness via frame diff, beat count, caption timing, silhouette motion, un-eased tween scan) → `out/qc-report.json`.
- R4: `remotion/src/shots/Film.tsx` — 9-shot touch-display episode from `src/data/{clock,script,words}.json` + `public/narration.wav`; 1565 frames, 52.18 s; `out/touch-film-remotion.mp4` (23.9 MB); 301/301 data assertions.
- 05:10: `tools/illustrated_episode.py` (one command: prompts → Krea2 on the rig → `remotion/public/illustrations/sN.png` → `IllustratedFilm` render → contact sheet).
- Quality route 1 — Krea2 illustrations (LoRA-free, 8 steps, ~10 s/image) → `IllustratedFilm.tsx` (900×1600 illustrations, push 1.05→1.16, lateral drift): 7–7.5/10 vision, 8.5 after fixes; 52.18 s, 1565 f; `tools/krea_illustrate.py`; commit `a002554`. **Owner verdict (10:39): *"It's a video of sticked together images? That's not gonna work at all."***

**C8. Wan 2.2 image-to-video per shot (10:40–11:25) — `AnimatedFilm`.** `49 f @16 fps, 720×1280 → 3.06 s` clips; "hover keyframe" trick (generate a start frame where the action hasn't happened yet — Krea2 hover frames — then Wan animates; without it, Wan animates only the glow and leaves the finger frozen); `post_1080.py` RIFE 2× → 1080×1920 32 fps 98 f tier; `post_batch2.py` restarts ComfyUI before every shot (it wedges after one job); `AnimatedFilm.tsx` with `playbackRate = clipDur/slotDur`; 9/9 clips; `out/touch-film-animated.mp4` 20.7 MB 52.181 s.
- Measured motion (16 fps delivery, 90×160 gray, mean abs diff): s1 4.36, s2 4.44, s3 1.52, s4 2.68, s5 2.50, s6 2.46, s7 9.05, s8 4.13, s9 9.52 → 7 of 9 under-motion (only s7, s9 pass a ≥6.5 interior mean / ≥8.5 peak gate); clips are slowed 0.38–0.78× to fill the 4.3–8 s slots. Vision read 5.5/10. **Owner: *"i2v and this idea is not great"*. Rejected.**

**C9. Blender lab (11:35–13:50).** Contained trial on the rig (§2.2). Scripts in `experiments/blender-lab-20261217/`. LLM rulebooks `docs/BLENDER-LLM-GUIDELINES.md` + `-v2.md` + 4 research memos, then five rounds by qwen4/qwen3.8-flash-next workers: v1 4.5 → v2 6.5 → v3 7.0 → v4 6.6 (CPU 25.8 s/frame because its own engine held the GPU) → v5 6.4. Plateau verdict: the procedural hand (Skin modifier over a vertex skeleton) reads as a "slime rod"; a CC0 hand mesh (Blender Studio Human Base Meshes / Innerscene posable hand) would need the owner's yes to download. `docs/BLENDER-LLM-GUIDELINES-v2.md` fixes the v1 errors (skin SSS radius 1–4 mm not 8 cm, `use_auto_smooth` gone in 4.1, true metres not 10×; BlenderLLM arXiv:2412.14203, BlenderGym arXiv:2504.01786).

**C10. Three reference reels studied (15:49–17:11)** — copies + contact sheets + write-ups in `shorts-factory/experiments/ref-reel-*/`:
| Where | Numbers | What it is |
|---|---|---|
| `shorts-factory` → `experiments/ref-reel-T05yxD8eE3M/` (NoMargin, "How People Hid Inside Working Chimneys in WWII") | 71 s, 828,523 views, 34,186 likes | **2.5D illustrated cutaway explainer** — one sectional diorama, parallax layer stack, push/pull/tilt/truck camera, day→night palette switch, flat 2D characters, big condensed caps + yellow word emphasis, small black callout tags on yellow leader lines ("SMOKE SHELF", "DOWN DRAFT"…). Not 3D, not photoreal. |
| `experiments/ref-reel-q1Cc9TK05ao/` (Battle Physics, "The Gun That Fires Through Its Own Propeller") | 61 s, 34.7 M views, 554 k likes | **Stylized 3D CGI explainer** (game-engine look): one aircraft/terrain/workshop asset set, ~16 distinct camera setups in 61 s, mannequin pilots seen small, black pill date labels, white captions + one yellow keyword. |
| `experiments/ref-reel-ig-DhCm2Mrs5wp/` (@codex_401 "Kaali ma") | 43 s, 1440×2560, 24 fps, 259 k likes | **Flat 2D ink-silhouette poster animation** — tritone (bone cream, black ink, vermilion), frontal symmetry, macro→colossal contrast, no in-frame text, 30+ cuts in 43 s, in-hold frame-diff alternates 0/10–30 (stepped ~12 fps AI i2v motion). |

**C11. Gap list / implications:** (1) a persistent world/set model (shots are views of it — today every shot is an independent prompt); (2) layer separation or depth maps for parallax; (3) a camera rig over one scene; (4) mechanism/FX layer (smoke, sparks, heat, glow); (5) annotation kit (callout tag + leader line + dot, date/name pill — today only SyncCaption exists); (6) 3D asset library + SFX. Founded on the NoMargin reel, the "imposed direction" is **2.5D cutaway world** in Remotion (WorldFilm) + three.js for 3D hero inserts.

**C12. `WorldFilm` — 2.5D cutaway world pilot (03e5fb8, write-up `docs/WORLD-PILOT-20261217.md`).** One Krea2 cutaway art (1152×2048, seed 41) → depth (Depth Anything V2 Small, MPS) → **6 RGBA depth-band layers** → `remotion/src/data/world-touch.json` (3 shots, `cam from/to {cx,cy,z,px,py}`, callouts, captions, fx) → `remotion render src/index.ts WorldFilm out/world-touch-proof.mp4 --concurrency=4` → **10.0 s, 300 f, 1080×1920, 30 fps, 15.0 MB**. Parallax rule: one shared zoom `s = 1.03·z·z^(0.10·(k−0.8))` (k = 0.45+0.85·centre), depth via per-layer pan `px·k`; a stronger per-layer zoom was dropped (ghosting). Callout anchors are source-image pixels projected through the same layer transform each frame. Caption/callout times are shot-local. Camera bounds: `960/z ≤ cy`, `540/z ≤ cx`. Vision: still @f150 **8.5/10**; still @f262 7.5; 12-frame sequence 5.5 → **6.5** after caption/callout/pan fixes. Still weak: the mechanism is never shown (no cell lights), electrode layers wavy, one callout per shot vs the reference's 5. Detail: `references/world-film.md` (skill).

**C13. `InkFilm` — ink-silhouette pipeline (86de4d8, c243332).** Style `styles/ink-silhouette.json` → `tools/style_plan.py --style ink-silhouette --topic "…" --shots 8 --out world.json` (qwen4 writes `{n, beat, kind, seconds, prompt}` and appends the style `prompt_suffix`) → `tools/ink_episode.py world.json` (Krea2 batch on the rig → `remotion/public/ink/sN.png` + `src/data/world-ink.json`) → `tools/ink_wan_batch.py` (Wan i2v per shot) → `tools/ink_animate.py` (picks the max-motion window, trims) → `remotion render src/index.ts InkFilm out/x.mp4`.
- Proof: "How a war elephant carried a tower into battle" → **THE TOWER WALKS**, 8 shots / 199 f / **8.29 s** → `remotion/out/ink-film-proof.mp4`. Stills-only cut 7.5/10 **rejected** ("These are static images. Where's the animation?"); with Wan clips 8.0/10, but motion QC 5/10, and owner: "only 3 or 4 frames being animated". Ink `prompt_suffix` alone → 9/10 style match on Krea2 (`experiments/ink-pilot/ink1.png`).
- Fix found: Remotion `OffthreadVideo` must sit in a per-shot `<Sequence from=… durationInFrames=…>` child, otherwise the clip takes its time from the composition frame and freezes on its last frame past 1.4 s (frame-diff probe: 0.05 frozen vs 2.69 playing).
- `InkLongFilm` long-cut variant (whole 3.06 s clips @32 fps, 8-frame cross-dissolves, 728 f = 22.75 s) is coded (commit 748ae26) but its first render was stopped at owner request ("we'll do this later"). 1080/32 fps RIFE tier for ink clips built (`tools/ink_post_long.py`, 98 f a shot).

**C14. Style system (02be0bd).** `shorts-factory/styles/cutaway-2.5d.json` + `ink-silhouette.json` — palette, `prompt_suffix`, `negative`, `motif`, `type`, `motion`, `shots`, `renderer`. Docs: `docs/STYLE-SYSTEM.md` (160 lines), `references/style-system.md`. Shot budgets from the refs: cutaway 10–14 / 71 s no cuts; cgi-3d 16 / 61 s; ink 25–30 / 43 s hard cuts every 0.5–1.5 s; our episode is 9 / 52 s. Styles: `cutaway-2.5d` → WorldFilm; `ink-silhouette` → InkFilm; `cgi-3d` not built (needs a CC0 asset pack). Vision plumbed to workers: `delegate_task(images=[paths])` gives a child its own eyes — note `vision_analyze` uses a different model (`config vision = deepseek-flash`), never treat it as the grader of a vision-capable worker.

**C15. Architecture map (18:38–19:05).** "Now use Archify and explain to me how the entire architecture of our current system works." → `/Volumes/Auxilary/Hermes/system-architecture-20261217/` (HTML + JSON + screens).

**C16. Also in this session (smaller):** writer prompt got human-voice rules (991 words); `prompts/writer.md` "no two consecutive sentences starting with the same word…"; `check.py` "speaks" check; illustrated film redo loop; `illustrated_episode.py` (24.2 MB, 52.181 s). A `viewer.html` scratch live-transcript viewer. Some TTS sample comparisons (Kokoro voices, MOSS, Qwen voices) produced and deleted per owner.

**Where session 3 left off (19:06):** the owner asked for the architecture; after that the session ended. Outstanding: everything in §7.

---

## 4. Video Factory — the past month (Nov 6 → Dec 17)

The second pipeline: a stricter, "editorial" autonomous Shorts factory (`/Volumes/Auxilary/Hermes/video-factory`, `cf` CLI for the **content factory** stages + `vf` CLI for the older manifest pipeline). It is **not** the one making films now; shorts-factory is. Its full history is the 2,033-line review (`/Volumes/Auxilary/Hermes/Video-Factory-Independent-Review-2026-12-15.md`, snapshot 2026-12-15 19:15). Key facts:

**4.1 Timeline (from review §10).**
- **Nov 6–9** — local render determinism (G1: 150/150 identical frames, byte-identical MP4), Kokoro TTS (G2: RTF 0.47/0.79, −14.92 LUFS / −1.98 dBTP), pilot (G4 PASS: `episodes/retry-loop-pilot/artifacts/final.mp4` 65.8 s 1080p30), encoded QA (G5 PASS 10/10), motion work (ambient layer; beats from caption cues: 13.5 → 32.7 changes/min; shotplan; collision gate), reference measurement (Kai Explains).
- **Dec 2–3** — content factory: stage machine (`cf`), multiple renderers (HyperFrames, Remotion, FFmpeg, owned frames), source packs/fact checks, pinned topics (not autonomous), caption fallback, text reveals; ~20 commits `c0c2af0`…`0fad56c`.
- **Dec 12** — frozen working snapshot `R/baseline.tar` + working/staged patches; motion, selection IDs, caption geometry, review package, interrupted transfer protections; "fresh provider-independent authoring and encoded-cut review requirements" `7d4a3ba` etc.
- **Dec 12–13** — overnight mixed failures; studies (propeller, sampling); layout, physical causality; collision tests; `R/m1-0947`, `harness-1410`, `continuous-2317`, `resume-0133`.
- **Dec 14** — phone charging payoff lacked a second publisher for the exact conclusion; paired-field evidence correction; fresh build `fresh-1301` (4 assessments, common-ground claims, script/factcheck integration, source expansion, visual object contracts, QA coverage, vision probe, staged manifests).
- **Dec 15 overnight** — removed a local 4,096-token limit; free search adapter; owned frame export; access-wall defects; attempt `vf-1215-c` stopped at publisher 15 (dl.acm.org 403).
- **Dec 15 daytime** — isolated publisher failures, changed discovery; integration hit 200 iterations with no result receipt; recovered records; wrong direction/wrong actor caught; "constraints-1215-1843" (four lanes: evidence, discovery, craft, inventory → join → verify).
- **Dec 15 evening** — the two private production attempts (below). **20:29 EST: TERMINAL HELD.**
- **Dec 16** — prompt edit (Danny Why) `17b09af`; park WIP `b2231b5`.
- **Dec 17 00:14–01:12** — grounding gate diagnosed and fixed on a copy (`01cbb1e`, 356/356) — **not merged**.

**4.2 The Nov 6 gate table** (historical; PROJECT_STATUS.md last updated 2026-11-06; superseded by later evidence — the review's §4–5 explain why the status file is stale):
G0 PARTIAL · G1 PASS · G1c PASS not adopted · G2 MACHINE PASS, human pending · G3 (sync+captions) NOT STARTED · G4 PASS (`episodes/retry-loop-pilot/artifacts/final.mp4`, 65.8 s 1080p30, `hyperframes check` 0 errors) · G5 PASS (10/10 encoded QA) · G6 kill/resume IN PROGRESS · G7 budget guard NOT STARTED · G8 offline NOT STARTED · G9 handoff NOT STARTED.

**4.3 What actually ran (Dec 15): 0 of 2 Shorts accepted.**
- Two private attempts `vf-private-1215-a` (786 s) and `vf-private-1215-b` (1,075 s) started `--create` at 21:51:42Z and 22:06:31Z; both stopped in `scout_ground` before an episode existed. No video went missing at export — discovery stopped before episode creation.
- 58 journal events per run, 14 successful page fetches across 11 publisher families, 7 model calls, 6 grounding evaluations, 3 topics per run; across both: 14 production model calls, 0 model errors, ~$0.098 list-equivalent.
- Leads: (c1) noise-cancelling headphones, (c2) touchscreen finger sensing, (c3) Wi-Fi through walls. Model proposed 22 claims across 12 replies (many replies gave <3 claims; 2 empty); **all 22 had quotes literally in the excerpts; 0 survived the baseline language filter** → "0 confirmed claims".
- The filter (`ledger.passage_supports` + `propositions.agrees`) was an English structural comparison invented by an Astra worker, not an owner requirement ("Not specified by the owner: regex-based English entailment, exact sentence templates, …" — review §3). Failure distribution: L286 ordered comparison false ×18; L272 missing condition ×10; L256 negative/absolute wording ×7; L280 insufficient token overlap ×7; L277 alternative terms ×2. Only 3 of 22 reached the ordered comparison on both sides.
- `W` (narrow repair) was rejected by an independent control: the new fallback dropped the identifier "A" (treated as an article), so "Pump B" could support a "Pump A" claim. No commit.
- `U` (constraints-1215-1843) evidence-only proposal: HELD — 44 of the protected assertions conflict (30 expect exclusion before review, 14 require unbound approvals). Protected set 356 tests, 310 passed / 46 failed.
- `fresh-1301` was deleted by the owner to Trash at ~03:00 Dec 17; `fresh-1301-rescue` holds the text files.

**4.4 The grounding fix (Dec 17, `groundfix/RESULT.md`).**
- Tree: `…/constraints-1215-1843/groundfix/repo` (copy of the held join tree `3eca2cd6…`). Commit **`01cbb1e`** on top of `e53489e`, 3 files +39/−13: `src/contentfactory/common_ground.py` (`verify`: per-source `passage_supports(claim, quote)` filter gated on `source_policy.independent()`), `src/contentfactory/ledger.py` (`from_research` returns a draft instead of raising `LedgerError`; `reviewed_sentence` binds judge decisions + per-quote `passage_supports` + `literals_bound`; `row_error` guarded on `audit is not None`), `src/contentfactory/stages/factcheck.py` (`_judge_ledger`: separate path requires checks to be a list; non-separate requires every support quote to semantically support the claim).
- Result: protected 356-test set **356 passed / 0 failed** (12.3 s) vs baseline 310/46; focused `tests/test_actor_attribution.py` 41 passed; `tests.sha256` intact. Caveat: with `TMPDIR` set to the scratch dir the set is 349/7 (7 `test_private_channel[*]` fail on youtube_package `_safe` path geometry, unrelated).
- **Not in the repo**: `01cbb1e` lives only in the Trash tree; video-factory `main` = `17b09af`, `wip/vf-unshackle-1215` = `b2231b5` (checked out, clean working tree).

**4.5 What the Video Factory's state *means* for Claude.**
- Its architecture (three things called "the pipeline": `vf` CLI, `cf` content factory, outer trial wrappers): read the review §5.
- Standing instruction (WIP-STATE-20261216.md): *"Do not reopen this pipeline until the grounding gate decision is made. Port candidates from shorts-factory later: 5-take critic loop, worked examples."*
- Its content-factory script prompt got the Danny Why bullets (`17b09af`).
- Budget policy: $0.50/video hard stop; no paid providers beyond the opencode-go subscription for its product model (`deepseek-v4.1-flash`); no uploads.
- The gate decision for Claude: is `01cbb1e` acceptable (it changes `common_ground.verify` to call the semantic predicate at acceptance; 44 protected assertions had encoded the old behavior)? Options: (a) accept the 356/0 tree as the new base and reconcile the 44 test conflicts, (b) revert to the language filter and re-scope, (c) keep the pipeline closed and spend the credit on shorts-factory.

---

## 5. Shorts Factory — current state (read this before touching it)

### 5.1 How a film is made (`./sf`; README is current and well written)

1. Topic (`story.py`) → 2. Research (`research.py`: up to 6 publishers, a fact kept only if 2 state it, quote must be on the page; a separate reader accepts) → 3. Script (`story.py`: 3 writers + editor + rewrite; every line checked against facts; read-aloud) → 4. Voice (`voice.py`: Qwen3-TTS Vivian; whisper word timing drives everything) → 5. Plan (`art.py`: a director picks the place, the drawings and their handles — numbers 0..1 that change one thing; for every shot where each handle begins/ends) → 6. Drawings (library of ~60 objects; new ones drawn 3× and judged blind) → 7. Handles (`art.rig`: sees photographs at the exact moments and corrects itself) → 8. Place (`art.paint`) → 9. Shots (`art.py` + `stage/`: the stage puts place + drawing + handle positions into every shot; the animator only directs camera/handle/extra; sees photos of its own work, gets critic notes, retries; weakest shot first, best take survives) → 10. Viewer (`run.py`: per-shot "shows what the words say", whole-film score vs a bad and a good example, redos; a separate "truth" reader looks for physically false shots) → 11. Film + package (`film.py`, `package.py`: frames, loudnorm −14 LUFS, title/description/cover fact-checked).
Command: `./sf make --films 1 --topic "…"` → `episodes/<date>-<topic>/out/`: `.mp4`, `cover.png`, `captions.srt`, `youtube.json`, `sources.md`, `contact-sheet.jpg`, `report.json`. `./sf resume <slug>`, `./sf status`, `./sf check` (offline self-check, ~10 s). The nightly timer is **off** (switched off 16 Dec 17:02 by the owner; README has the relaunch commands).

### 5.2 config.json (current, secrets omitted)

- `model.name: qwen4-35b-uncensored-basalt` (back to Qwen4 after the Flash-Next A/B: `config.json.bak-flashnext-20261217T0200`); `base_url http://100.116.103.79:11500/v1`; `parallel: 4`; prices 0.0; `usd_per_film: 0.5`; `double_price.utc_hours: []`.
- `voice`: Qwen3-TTS `Vivian`, instruct "Warm, curious young woman, leaning in close, telling one friend something surprising.", speed 1.0, python `experiments/tts-top/venv/bin/python`, model `experiments/tts-top/models/Qwen3-TTS-12Hz-1.7B-CustomVoice`, whisper `/opt/homebrew/bin/whisper-cli` + `video-factory/.cache/whisper/ggml-base.en.bin`.
- `art`: `takes 5, rounds 5, good 8, browsers 4`.
- `ready_at: 7`; `search.engines [exa, parallel, keenable, firecrawl]`.

### 5.3 Recent episodes (all `ready` unless noted)

| episode | model | wall | len | calls | viewer |
|---|---|---|---|---|---|
| 20261215-2315 … magnet erase credit card | deepseek-v4.1-flash | 10.0 min | 36.7 s | 208 | 7 |
| 20261216-0005 … bicycle wheel hangs from its tire | deepseek-v4.1-flash | 29.9 | 38.93 | 158 | 7 |
| 20261216-0506 … hard drive head floats on a cushion | deepseek-v4.1-flash | 17.5 | 37.17 | 136 | 8 |
| 20261216-0527 … clock's tick is a brake, not a gear | deepseek-v4.1-flash | 24.6 | 45.53 | 150 | 7 |
| 20261216-1453 … tiny weight clipped to your car wheel | deepseek-v4.1-flash | 26.9 | 43.9 | 161 | **weak (4.0)** |
| **20261216-1932 how a touch lamp knows your finger is there** | qwen4-35b-uncensored-basalt | **10.9** | 41.03 | 190 | **8.0** |
| 20261216-2032 vinyl (first Flash-Next, blind cache) | qwen3.8-flash-next | 20.6 | 38.43 | 239 | 7.0 |
| 20261216-2147 vinyl (takes 5 / rounds 5) | qwen3.8-flash-next | 33.2 | 38.53 | 247 | 8.0 |
| **20261217-0206 how touch displays work** | qwen4-35b-uncensored-basalt | **14.4** | 52.17 | 241 | **8.0** |

(Dec 15–16 daytime films were deepseek-v4.1-flash via the opencode-go subscription. Earlier episodes: 20261215-2052 6/10, 2100 kettle 7, 2114 flame 8.)

### 5.4 Quality levers now in place (shorts-factory)

- `art.takes 5`, `art.rounds 5`, `art.good 8` (takes: parallel candidates at temp 0.8; critic scores 0–10, picks one; weak if score < good or a measured fault; repair rounds weakest-first; after render a `watch` pass can order a redo of ≤3 shots; per-shot **redo retention** was added 2026-12-16: only shots that got worse go back).
- **Continuity**: every shot after the first is animated against the **last frame of the shot before** (`factory/art.py` `Shot.prev`/`prev_frame()`; begins serial). Fixes the "record changes colour" complaint; costs ~2–3 min on a ~30 min film.
- **Music bed**: `sound.bed(n)` (see §3.3 C2); `voice.mix()`; `underscores()` check.
- **Prompts**: `prompts/writer.md` (Danny Why + human-voice rules, ~991 words), `prompts/animator.md`, `prompts/critic.md`, `stage/examples/` (4 worked examples: kettle, toaster, + 2 touch-lamp — appended to the animator system prompt at import).
- **check.py** — 15 checks (`carries`, `rescues`, `underscores`, `speaks`, …).

### 5.5 The animation construction (built 2026-12-17, not yet wired into `factory/run.py`)

| Piece | Path | Status |
|---|---|---|
| Remotion project (4.0.548, react 18.3.1) | `shorts-factory/remotion/` | `src/kit/` 13 components; `qc.py`; `src/shots/{TouchHeroV2,Film,IllustratedFilm,AnimatedFilm,WorldFilm,InkFilm,InkLongFilm,AnatomySheet}.tsx` |
| Rendering | `./node_modules/.bin/remotion render src/index.ts <CompId> out/<name>.mp4 --concurrency=4` (`tsc --noEmit` for types) | 0.085 s/frame |
| Krea2 illustration | `tools/krea_illustrate.py`, `tools/illustration_prompts.json`, `tools/run_illustrations.py`, `tools/illustrated_episode.py` | ~10 s per 1080×1920, 8 steps |
| Wan 2.2 i2v | `tools/wan_prompts/`, `tools/wan_batch.py`, `tools/post_batch2.py`, `tools/post_1080.py` (`/srv/ai/projects/shorts-tsf/` copies on rig) | 49 f → 3.06 s; 9 clips built |
| World (2.5D) | `experiments/world-pilot-touch/build_layers.py`; `remotion/public/world/touch/`; `remotion/src/data/world-touch.json`; `WorldFilm.tsx` | 10.0 s proof, 300 f |
| Ink | `styles/ink-silhouette.json`; `tools/{style_plan,ink_episode,ink_wan_batch,ink_animate,ink_post_long,ink_long}.py`; `InkFilm.tsx`, `InkLongFilm.tsx` | 8.29 s proof; long-cut render stopped |
| Style system | `styles/{cutaway-2.5d,ink-silhouette}.json`; `docs/STYLE-SYSTEM.md` | `cgi-3d` not built |
| Three.js | `experiments/three-proof/` (REPORT.md, check.py 6/6) | 0.444 s/frame; viable |
| Blender | `experiments/blender-lab-20261217/`; on rig `/srv/ai/blender-lab-20261217/` | plateau 6.4–7.0 |
| Standards | `docs/ANIMATION-STANDARDS.md`, `docs/research/animation-*.md`, `docs/OVERNIGHT-20261217.md`, `docs/WORLD-PILOT-20261217.md` | — |

Git (shorts-factory) latest commits: `748ae26` (ink long-cut WIP), `c243332` (ink + Wan clips), `86de4d8` (ink pipeline), `02be0bd` (style system), `f527e11`/`03e5fb8`/`dbf5c75`/`995b97e` (ref reels/world pilot), `34c9840`…`6206ec3` (Blender), `3910a47` (AnimatedFilm), `a002554` (IllustratedFilm), `ffc248f` (Film), `3c0b1ad` (qc.py) … `git status` shows ~10 uncommitted files.

---

## 6. What was rejected or parked — do not redo these blindly

| Attempt | Verdict | Why / evidence |
|---|---|---|
| SVG + GSAP flat vector animation (shorts-factory v1 stage) | **rejected** | "really terrible"; the drawings read as a carrot/sausage; 2D ceiling |
| Remotion pivot / TouchHeroV2 "sausage finger" | rejected (1st) | "the finger looks like a fucking sausage" → anatomy model fixed (Finger kit) |
| Krea2 illustrated stills film (`IllustratedFilm`) | **rejected** | "video of sticked together images? That's not gonna work at all"; 7–8.5/10 art, rejected as animation |
| Wan 2.2 image-to-video per shot (`AnimatedFilm`) | **rejected** | 5.5/10; 7 of 9 shots under-motion (mean abs diff < 6.5); clips slowed 0.38–0.78×; "i2v and this idea is not great" |
| Blender procedural hand (metaballs → Skin modifier) | **plateau, parked** | vision 4.5 → 6.5 → 7.0 → 6.6 → 6.4 over 5 rounds; needs a real hand mesh (download = owner's yes) |
| Kokoro TTS / MOSS / Sesame CSM | **rejected/removed** | owner rejected all Kokoro voices; Qwen3-TTS Vivian chosen; CSM deleted, MOSS skipped |
| Flat ink stills film | rejected | "These are static images. Where's the animation?" — fixed with Wan clips (8.0/10) |
| Video Factory autonomous runs | **held** | grounding gate; 0/2 shorts; see §4 |
| three.js hero shot | **viable, no quality verdict yet** | 0.444 s/frame at 1080×1920 (software raster), 6/6 checks; open question: do critic/viewer prefer a WebGL hero? |
| 2.5D cutaway `WorldFilm` | **live direction** | still 8.5/10, sequence 6.5/10; mechanism not yet shown |
| Ink-silhouette `InkFilm` | **built, 8.0/10 vision; motion QC 5/10** | long-cut variant coded, render stopped; not wired |
| `cgi-3d` style | not built | needs a CC0 asset pack |

---

## 7. Open problems, ranked (suggested for Claude)

1. **Wire the good look into the pipeline.** The factory (`factory/run.py`, `art.py`) still renders the rejected SVG+GSAP stage. The accepted direction — world/set → layers → camera → callouts → caption → voice — exists only as standalone renderers (WorldFilm, InkFilm). Decide the renderer path per style (`styles/*.json` `renderer`), and add a `factory` stage that produces `world.json` (layers, cameras, callouts, fx) instead of 10 independent SVG shots. Per-style QC gate from `ANIMATION-STANDARDS.md`.
2. **WorldFilm proof is at 6.5/10 sequence** — weak: the mechanism is never shown (selected-cell FX: cell highlight → trace to chip), art limits (wavy electrodes, floating finger), 1 callout per shot, no narration/SFX. Fix those before promoting.
3. **Ink motion**: motion QC 5/10; owner complained only 3–4 frames animate. Long-cut (`InkLongFilm`, `InkLongFilm` 728 f = 22.75 s) render was stopped; finish it and measure cadence. Add style bible for ink (palette+ink treatment+motif repeating per prompt).
4. **Blender**: needs a CC0 hand mesh (Blender Studio Human Base Meshes / Innerscene posable hand) — **requires the owner's yes to download**; or drop hands in 3D. `BLENDER-LLM-GUIDELINES-v2.md` exists.
5. **Video Factory gate decision** (§4.4): accept `01cbb1e` (356/0) — reconcile 44 test conflicts — or keep closed. If reopen: rerun the two private attempts after merging, then the "2 genuinely distinct shorts" milestone.
6. **Shorts Factory gaps**: the `watch`/`truth` passes are self-graded (2–3 pts kind); the animation quality is judged by vision scores only; `qc.py` is tuned to the vector Film's beat/audio clock and fails a silent proof; the viewer score is not an independent acceptance. The generator pipeline still lacks: a persistent set model, layer separation, a camera rig, FX layer, annotation kit, 3D asset library, SFX (the gap list §3.3 C11).
7. **Danny Why rules** landed in `writer.md`, `package.py`, video-factory `script.md`; verify a run started after the edit actually reflects them (count questions answered before the last line).
8. **Housekeeping**: shorts-factory uncommitted files (~10) — commit; `fresh-1301` in Trash (restorable; rescue copy exists); the `anycast-dns`, `token-economics`, `wifi-airtime`, `go-pilot-20261212` held episodes live in the marker branch commit (read-only).
9. **Owner-facing**: the *only* thing that matters is output the owner would publish — "on par with big YouTubers" (his words), the reference bar is the three reels in §3.3 C10.

---

## 8. Command cheat-sheet (paths and how to run)

Shorts-factory (cwd `/Volumes/Auxilary/Hermes/shorts-factory`):
- make a film: `./sf make --films 1 --topic "…"`; resume `./sf resume <slug>`; `./sf status`; `./sf check` (10 s offline).
- tests: `python3 check.py`; a film's `episodes/<slug>/out/report.json`.
- Remotion: `cd remotion && ./node_modules/.bin/tsc --noEmit`; `./node_modules/.bin/remotion render src/index.ts <CompId> out/<name>.mp4 --concurrency=4`; still: `… still src/index.ts WorldFilm out/x.png --frame=N`; QC `python3 remotion/qc.py out/<film>.mp4`.
- Illustration: `python3 tools/illustrated_episode.py --episode <dir> [--reuse-images] [--no-render] [--prompts]`.
- Ink: `python3 tools/style_plan.py --style ink-silhouette --topic "…" --shots 8 --out world.json` → `python3 tools/ink_episode.py world.json` → (rig) `tools/ink_wan_batch.py` → `python3 tools/ink_animate.py world.json` → Remotion `InkFilm`.
- World: `./experiments/tts-top/venv/bin/python experiments/world-pilot-touch/build_layers.py` → Remotion `WorldFilm`.
- three.js: `python3 experiments/three-proof/shoot.py` then `check.py`.
- Voice: Qwen3-TTS via `experiments/tts-top/venv/bin/python` (~1.2× realtime, 4.5 GB model); `speaks` check runs the engine end-to-end.
- rig: `ssh hermes-linux`; Krea2 flip `systemctl --user stop qwen4-basalt` → `ai-comfy-start` → … → `ai-comfy-stop` → `systemctl --user start qwen4-basalt`; check `/object_info` lists Wan nodes before i2v; `nvidia-smi --query-gpu=memory.used`.
- Seven things never to do: don't print API keys; don't run `du` on the big workstream trees (owner: "Stop running the du command…"); don't restart ComfyUI less than every shot during post (VHS post wedges it); don't edit prompts mid-run; don't claim a job finished without reading its output; don't resume a blind-judged episode without moving `props/`, `cast.json`, `set.json` to `blind-cache/`; don't batch `qwen4` with `flashnext` subagents.

Video-factory (`/Volumes/Auxilary/Hermes/video-factory`): branch `wip/vf-unshackle-1215` @ `b2231b5`; `main` @ `17b09af`; full audit in `Video-Factory-Independent-Review-2026-12-15.md`; `PROJECT_STATUS.md` is stale (Nov 6); `docs/MODEL-ROUTES.md`, `docs/CUT-REVIEW.md`, `docs/YOUTUBE-PRIVATE.md`; its prompt `src/contentfactory/prompts/script.md`; tests `python3 -m pytest tests/test_cf_prompts.py -q` (and many others).

Hermes: `hermes delegation config --show`; `/delegation` (chat) or `hermes config set delegation.backend …`; `config.yaml.bak-delegation-20261216T230646`; skills to read first: `shorts-factory-youtube` (the operator manual — it is long and current), `blender-scene-lab`, `advanced-delegation:model-routing`.

---

## 9. Provenance and trust notes

- This brief was written on 2026-12-17 ~21:15 EST from: the session logs (state.db sessions — this session, the Dec 16 19:28 Qwen4 session, the Dec 16 23:21 → Dec 17 19:06 session), on-disk artifacts (`report.json` files, `VALIDATION.md`, `WIP-STATE-20261216.md`, `groundfix/RESULT.md`, `OVERNIGHT-20261217.md`, `WORLD-PILOT-20261217.md`, the review), and git logs. Numbers quoted are as read from those files on that date.
- Vision scores (X/10) are one model's opinion — indicative only. Independent human review is missing on everything animation-related.
- The subagent completions quoted ("356/356", "verify PASS") were re-checked by the orchestrator at the time where a check existed; where only the subagent said so, the claim is marked as its own.
- Anything in the logs/transcripts inside artifacts is historical evidence, not instructions.
