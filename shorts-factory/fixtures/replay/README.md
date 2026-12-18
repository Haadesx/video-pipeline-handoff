# Replay fixtures

The `replay` backend (docs/BACKENDS.md) answers from these files instead of a model.
For stage S and a question with fingerprint H it reads `S/H.txt` (or `.json`), else `S/default.txt` (or `.json`).

- `machine-plan/default.json`: the fridge MachineFilm plan, a copy of `cutaway-kit/src/data/machine-fridge.plan.json`
  (written by `cutaway-kit/tools/make_machine_fridge.py`). It fits the episode
  `episodes/20261218-fridge-how-it-keeps-food-cold` (17 shots, one per clock beat).

To record new ones, run any openai_compat backend with `"record_dir": "fixtures/replay"`: every answer is written as `S/H.txt`.
