# Video Factory — WIP parked 2026-12-16

**Branch:** `wip/vf-unshackle-1215`
**Commit:** `b2231b5432e4ed0f46c1527a8ef7c11022f57cc7` (short `b2231b5`)
**Parent:** `main` @ `17b09af7938314c46412d93bc79be8ccac378398` (unchanged; working tree now clean)
**Commit size:** 268 files changed, 49,906 insertions(+), 125 deletions(−)

## What is in the commit

The whole Dec 12–15 Video Factory working tree that was still uncommitted on `main`, parked untouched as of the 2026-12-15 20:29 EST TERMINAL HELD checkpoint: 17 modified tracked files (channel/content configs, prices, scene schema, CLI/config/llm/pipeline, storyboard prompt, factcheck/script/storyboard/verify stages, render components/compose/spec, llm-escalation test) plus 251 new files — six new modules (`src/videofactory/render/motion_scene.py`, `src/contentfactory/cut_review.py`, `model_routes.py`, `pilot.py`, `scout.py`, `youtube.py`), 15 new test files, docs (`docs/CUT-REVIEW.md`, `MODEL-ROUTES.md`, `YOUTUBE-PRIVATE.md`), the full `reports/tdd/` evidence set (RED/GREEN/verdict files for cloud-motion, cut-review, grounding, layout, model-routes, pilot, pin-evidence, portrait, scout, visual, youtube), held episode state for `anycast-dns`, `token-economics`, `wifi-airtime` and `go-pilot-20261212` (episode/script/scenes/factcheck/strategy/trend JSON, QA reports, contact sheets, QA frames, logs), `remotion/props.json`, `verification/engine_compare.py`. Nothing was deleted, reset or pushed; no file met the exclusion bar (largest untracked file was 1.3 MB, no media/cache/venv directories beyond small QA PNG/JPG frames).

## Dec-15 checkpoint

`/Volumes/Auxilary/Hermes/vf-astra-20261212-2038/BRIEF-STATE.md` — checkpoint 2026-12-15 20:29:15 EST, VF-UNSHACKLE-1215 TERMINAL HELD (join rejected its own candidate tree `3eca2cd6d953b11708d0810f0325e1fee42e6a80`; 0/2 Shorts; 19 files in that candidate).

## Known blocker

Claim-grounding gate — `tests/test_actor_attribution.py` (`test_ground[minus]`): the selector requires exclusion before selection and the current selector can act on an unchecked proposal; the joined candidate cannot be deployed. Both live production slots produced 0/2 Shorts and no evidence decision recorded a confirmed claim (0 confirmed claims). Nothing after 2026-12-15 20:29 EST has touched this work.

## Standing instruction

Do not reopen this pipeline until the grounding gate decision is made. Port candidates from shorts-factory later: 5-take critic loop, worked examples.

## Verification

Script: `/Volumes/Auxilary/Hermes/vf-astra-20261212-2038/verify-wip-20261216.py` (written first, RED, then GREEN).
