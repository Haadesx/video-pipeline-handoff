# Workstream B — Park the Video Factory uncommitted work on a WIP branch

Assigned to: sub-agent B (model: opencode-go / deepseek-v4.1-flash)
Repo: /Volumes/Auxilary/Hermes/video-factory (git)

## Context

The Video Factory pipeline is PARKED. Its last checkpoint is 2026-12-15 20:29 EST
("TERMINAL HELD" — see /Volumes/Auxilary/Hermes/vf-astra-20261212-2038/BRIEF-STATE.md):
the joined candidate was rejected by review, the two live production slots produced 0/2
Short's, and the blocking gate is claim-grounding (test_actor_attribution), not animation.
Nothing has been touched since, but the repo still carries ~229 uncommitted entries from
the Dec 12–15 work (17 modified tracked files and ~212 untracked: MotionScene,
motion/visual prompts, tests, pilot/scout/youtube modules, reports).

Goal: move that work OFF the working tree onto a named branch so the original branch is
clean, without deleting or losing anything.

## Steps

1. Inspect: `git -C /Volumes/Auxilary/Hermes/video-factory branch --show-current`,
   `git status --porcelain=v1 | wc -l`, and the full `git status --porcelain` list.
   Record the original branch name.
2. Size check the untracked files: list any untracked path larger than ~20 MB or any
   media/cache/episodes/venv-like directory. Do NOT commit large binaries or caches —
   exclude them (note them in the report; do not delete). Check .gitignore.
3. `git switch -c wip/vf-unshackle-1215` (use switch, NOT checkout).
4. `git add -A` (minus the exclusions from step 2) and commit with message:
   `WIP: VF motion-scene + unshackle work held at 2026-12-15 terminal-held checkpoint (0/2 shorts, candidate not deployable)`
   Body: list the four new modules (motion_scene.py, cut_review.py, model_routes.py,
   pilot.py, scout.py, youtube.py — whichever exist) and note "parked; see
   vf-astra-20261212-2038/BRIEF-STATE.md".
5. `git switch <original branch>` and confirm `git status --porcelain` is EMPTY.
   Do NOT delete the branch. Do NOT push. Do NOT reset/rebase/clean.
6. Write the handoff note OUTSIDE the repo:
   /Volumes/Auxilary/Hermes/vf-astra-20261212-2038/WIP-STATE-20261216.md
   with: branch name, commit hash, number of files in the commit (+/– lines), what is in
   it in one paragraph, the Dec-15 checkpoint path, the known blocker
   (claim-grounding / test_actor_attribution: exclusion before selection, 0 confirmed
   claims), and: "Do not reopen this pipeline until the grounding gate decision is made.
   Port candidates from shorts-factory later: 5-take critic loop, worked examples."
7. Verification (write it as a small script first, RED then GREEN — e.g. in the
   vf-astra dir, named verify-wip-20261216.py): asserts (a) branch wip/vf-unshackle-1215
   exists and its HEAD commit is the new one; (b) original branch is clean
   (git status --porcelain empty) and still at the same commit as before switching;
   (c) the commit contains >150 files; (d) the note file exists and is non-empty.
   Run it and paste the output in your report.

## Boundaries

- Only write inside /Volumes/Auxilary/Hermes/video-factory (the branch commit) and the one
  note file + verify script under /Volumes/Auxilary/Hermes/vf-astra-20261212-2038/.
- No deletes, no reset --hard, no checkout over modified files, no push, no tests.
- Report: original branch, new branch + commit hash, file count and insertions/deletions
  (`git show --stat | tail -1`), proof the original branch is clean, note path, verify
  script output, and any excluded big files.
