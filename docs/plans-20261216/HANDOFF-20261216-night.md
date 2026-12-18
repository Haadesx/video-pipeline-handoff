# Night handoff 2026-12-16 (for the new chat)

## Delegation capability (done, validated)

- `delegation.backend: model_map` (advanced-delegation plugin v1.2.1, already installed/enabled).
- Routes in `config.yaml` → `delegation.backends.model_map.options`:
  qwen4 (ai-rig qwen4-35b-uncensored-basalt), flashnext (ai-rig flash-next 125B),
  glm-flash (opencode-go glm-5.3-flash), deepseek (opencode-go deepseek-v4.1-flash),
  deepseek-high (same + reasoning_effort high). **Default route now = qwen4.**
- `delegation.oneshot_max_children: 4`.
- Validated: 3-task parallel batch with options qwen4/deepseek/glm-flash all completed with the
  right models (routes echoed); repeat dispatch left config byte-identical; no-option tasks
  route to qwen4 (3 parallel children, sums 527/629/697 correct, total 22.0 s).
- Evidence: /Volumes/Auxilary/Hermes/delegation-model-routes-20261216/ (VALIDATION.md + jsonl).
- Config backup: ~/.hermes/config.yaml.bak-delegation-20261216T230646.
- Skill updated: agent-delegation-orchestration ("Model routes — per-task model choice").
- Session pinning: a chat keeps the backend its tools were built with; new chats see `option`.

## Workstream B — Video Factory park: COMPLETED (verify)

- Branch `wip/vf-unshackle-1215` at commit `b2231b5`, 268 files changed (+49,906 / −125).
- `main` is clean (git status empty).
- Handoff note: /Volumes/Auxilary/Hermes/vf-astra-20261212-2038/WIP-STATE-20261216.md

## Workstream A — three.js hero-shot proof: IN PROGRESS

- Dir: /Volumes/Auxilary/Hermes/shorts-factory/experiments/three-proof/
  - exists: `shot.html` (584 KB, three.js inlined), `scene.js`, `shoot.py`, `check.py` (8 KB),
    `page.template.html`, `out/probe-sheet.jpg` + probe frames.
  - missing: `REPORT.md`, final mp4 / contact sheet (the deepseek subagent was stopped at 23:21
    while reviewing the probe sheet, at the operator's request).
- Brief: /Volumes/Auxilary/Hermes/plans-20261216/W-A-threejs-hero-proof.md (finish: check.py
  green — 120 frames 1080x1920, determinism re-render, mp4 ffprobe, WebGL proof; REPORT.md).

## Other state from the night

- shorts-factory: buffed animation settings (5 takes / 5 rounds) + 2 examples; vinyl film 8/10.
- Danny Why prompt rules applied (writer.md, package.py, video-factory script.md); notes in
  shorts-factory/notes/2026-12-16-dannywhy-monetization-video.md.
- Danny Why monetization rules incorporated; writer.md/topics unchanged beyond that.
