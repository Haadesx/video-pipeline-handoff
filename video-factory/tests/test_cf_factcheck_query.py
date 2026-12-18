"""Fact-check queries — a sentence is not a search query."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from contentfactory.contracts import StageContext  # noqa: E402
from contentfactory.stages import factcheck  # noqa: E402


class FakeLLM:
    def json(self, *args, **kwargs):
        return {"query": "wifi airtime fairness slow client"}


def test_claim_text_is_turned_into_a_short_search_query(tmp_path: Path) -> None:
    ctx = StageContext(
        episode_dir=tmp_path,
        slug="factcheck-query-test",
        channel={},
        config={},
        stage="factcheck",
        llm=FakeLLM(),
    )
    claim = {
        "id": "c1",
        "text": "Your router shares one 5 GHz channel with every neighbour's router in the building.",
        "kind": "mechanism",
    }
    query = factcheck._search_query(ctx, claim)
    assert query == "wifi airtime fairness slow client"
    assert len(query.split()) <= 10, "the search query must be a query, not a sentence"


def test_a_supplied_query_is_kept_verbatim(tmp_path: Path) -> None:
    ctx = StageContext(
        episode_dir=tmp_path,
        slug="factcheck-query-test",
        channel={},
        config={},
        stage="factcheck",
        llm=FakeLLM(),
    )
    claim = {"id": "c1", "text": "long sentence", "kind": "mechanism", "query": "802.11 airtime fairness"}
    assert factcheck._search_query(ctx, claim) == "802.11 airtime fairness"
