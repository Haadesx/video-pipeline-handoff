"""Prompt contracts — the model cannot satisfy a schema the prompt never states."""

from __future__ import annotations

from pathlib import Path

PROMPTS = Path(__file__).resolve().parents[1] / "src" / "contentfactory" / "prompts"


def test_script_prompt_states_the_top_level_output_contract() -> None:
    text = (PROMPTS / "script.md").read_text(encoding="utf-8")
    for key in ('"title"', '"hook"', '"beats"', '"claims"'):
        assert key in text, f"script prompt must name the required top-level key {key}"
    assert "JSON" in text and "Return" in text, "script prompt must tell the model what to return"
