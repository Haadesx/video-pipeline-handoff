"""Independent fact-checking stage.

The model may propose verdicts; it may not invent sources. Every URL written to
factcheck.json must have been fetched into the evidence list first. Search
failures degrade a claim to ``not_checkable`` instead of fabricating support.
"""

from __future__ import annotations

import importlib
import inspect
import re
from datetime import datetime, timezone
from typing import Any, Iterable, Mapping
from urllib.parse import urlsplit

from .. import search
from ..contracts import StageContext, StageError, StageResult

VERDICTS = {"supported", "contradicted", "unsupported", "not_checkable"}
# Only checkable quantities block a release. An unsupported mechanism is a
# warning: explanatory prose rarely has one page that states it verbatim, while
# a wrong number or date is a factual defect. Contradictions always block.
CRITICAL_KINDS = {"number", "date"}
# A pilot claim is grounded or it does not ship: numbers, dates, mechanisms and
# named entities must all be supported by a quoted passage from a cited fetch.
PILOT_BLOCKING_KINDS = {"number", "date", "mechanism", "name"}
MIN_QUOTE_CHARS = 12
LINE_ANCHORS = ("title", "hook", "payoff")
KIND_ALIASES = {
    "number": "number",
    "numeric": "number",
    "stat": "number",
    "statistic": "number",
    "date": "date",
    "year": "date",
    "mechanism": "mechanism",
    "causal": "mechanism",
    "process": "mechanism",
    "statement": "statement",
    "fact": "statement",
    "opinion": "statement",
    "name": "name",
    "entity": "name",
}

EXTRACT_SCHEMA = {"required": ["claims"], "types": {"claims": "list"}}
QUERY_SCHEMA = {"required": ["query"], "types": {"query": "str"}}
JUDGE_SCHEMA = {
    "required": ["verdict", "reason", "evidence_quote"],
    "types": {
        "verdict": "str",
        "reason": "str",
        "evidence_quote": "str",
        "sources": "list",
    },
}

EXTRACT_SYSTEM = (
    "You extract atomic factual claims from short video scripts. "
    "Return only the requested JSON object."
)
QUERY_SYSTEM = (
    "You write short, precise web search queries. "
    "Return only the requested JSON object."
)
JUDGE_SYSTEM = (
    "You are a strict, evidence-bound fact-checker. You never assert anything "
    "that the supplied evidence does not show. Return only the requested JSON object."
)


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _kind(value: Any) -> str:
    return KIND_ALIASES.get(_text(value).casefold(), "statement")


def _severity(kind: str) -> str:
    return "high" if kind in CRITICAL_KINDS else "medium"


def _llm_json(ctx: StageContext, prompt: str, schema: dict, system: str, temperature: float):
    llm = getattr(ctx, "llm", None)
    if llm is None:
        raise StageError("factcheck: ctx.llm is required but was not provided")
    call = getattr(llm, "json", None)
    if call is None:
        raise StageError("factcheck: ctx.llm has no json() method")
    try:
        parameters = inspect.signature(call).parameters
    except (TypeError, ValueError):
        parameters = {}
    names = list(parameters)
    if "stage" in names and "prompt" in names:
        # Production adapter: json(stage, system, prompt, schema, ...).
        return call(
            getattr(ctx, "stage", None) or "factcheck",
            system,
            prompt,
            schema,
            temperature=temperature,
        )
    if "messages" in names and "prompt" not in names:
        return call(
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            schema=schema,
            temperature=temperature,
        )
    try:
        return call(prompt, schema=schema, system=system, temperature=temperature)
    except TypeError:
        # Adapter variant without a system kwarg; the prompt carries the role.
        return call(prompt, schema=schema, temperature=temperature)


def _normalize_claims(raw: Any, start: int = 0, prefix: str = "c") -> list[dict[str, str]]:
    if not isinstance(raw, list):
        return []
    claims: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in raw:
        if isinstance(item, str):
            text, kind, claim_id, query, line = item.strip(), "statement", "", "", ""
        elif isinstance(item, Mapping):
            text = (
                _text(item.get("text"))
                or _text(item.get("claim"))
                or _text(item.get("statement"))
            )
            kind = _kind(item.get("kind") or item.get("type"))
            claim_id = _text(item.get("id"))
            query = _text(item.get("query"))
            line = _text(item.get("line")) or _text(item.get("beat_id")) or _text(item.get("beat"))
        else:
            continue
        if not text:
            continue
        dedupe_key = " ".join(text.casefold().split())
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        record = {
            "id": claim_id or f"{prefix}{start + len(claims) + 1}",
            "text": text,
            "kind": kind,
            "query": query or text,
        }
        if line:
            record["line"] = line
        claims.append(record)
    return claims


def _normalized(value: Any) -> str:
    return " ".join(str(value or "").casefold().split())


def _squashed(value: Any) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", str(value or "").casefold()).split())


def _quote_found(quote: str, evidence: list[dict[str, str]]) -> bool:
    needle = _normalized(quote)
    if len(needle) < 4:
        return False
    for item in evidence:
        haystack = _normalized(item.get("text") or item.get("snippet") or "")
        if needle in haystack:
            return True
    return False


def _spoken_claims(script: Mapping[str, Any], start: int) -> list[dict[str, str]]:
    raw: list[dict[str, str]] = []
    for key in ("hook", "payoff"):
        text = _text(script.get(key))
        if not text:
            continue
        raw.append(
            {
                "id": key,
                "text": text,
                "kind": "number" if re.search(r"\d", text) else "statement",
            }
        )
    return _normalize_claims(raw, start=start)


def _merge_claims(base: list[dict[str, str]], extra: list[dict[str, str]]) -> list[dict[str, str]]:
    claims = list(base)
    seen = {" ".join(claim["text"].casefold().split()) for claim in claims}
    for claim in extra:
        key = " ".join(claim["text"].casefold().split())
        if key in seen:
            continue
        seen.add(key)
        claims.append(claim)
    return claims


def _collect_claims(script: Mapping[str, Any]) -> list[dict[str, str]]:
    raw: list[Any] = []
    top = script.get("claims")
    if isinstance(top, list):
        raw.extend(top)
    beats = script.get("beats")
    if isinstance(beats, list):
        for beat in beats:
            if isinstance(beat, Mapping) and isinstance(beat.get("claims"), list):
                raw.extend(beat["claims"])
    return _normalize_claims(raw)


def _script_digest(script: Mapping[str, Any]) -> str:
    lines: list[str] = []
    title = _text(script.get("title"))
    if title:
        lines.append(f"TITLE: {title}")
    beats = script.get("beats")
    if isinstance(beats, list):
        for index, beat in enumerate(beats, start=1):
            if isinstance(beat, Mapping):
                narration = _text(beat.get("narration")) or _text(beat.get("text"))
                beat_id = _text(beat.get("id")) or str(index)
            elif isinstance(beat, str):
                narration, beat_id = beat.strip(), str(index)
            else:
                continue
            if narration:
                lines.append(f"BEAT {beat_id}: {narration}")
    return "\n".join(lines)


def _extract_claims(ctx: StageContext, script: Mapping[str, Any]) -> list[dict[str, str]]:
    digest = _script_digest(script)
    if not digest:
        return []
    prompt = (
        "Extract every atomic, checkable factual claim from this short-video script.\n"
        "One assertion per claim. Classify each claim kind as number, date, mechanism "
        "or statement. Skip opinions, calls to action and rhetorical questions.\n"
        'Return JSON exactly as {"claims": [{"text": "...", "kind": "number|date|mechanism|statement"}]}.\n\n'
        f"SCRIPT:\n{digest}"
    )
    response = _llm_json(ctx, prompt, EXTRACT_SCHEMA, EXTRACT_SYSTEM, temperature=0.2)
    raw = response.get("claims") if isinstance(response, Mapping) else response
    claims = _normalize_claims(raw)
    ctx.log(f"factcheck: extracted {len(claims)} claims")
    return claims


def _beat_id(beat: Mapping[str, Any], index: int) -> str:
    return _text(beat.get("id")) or f"beat-{index:02d}"


def _anchors(script: Mapping[str, Any]) -> set[str]:
    anchors = set(LINE_ANCHORS)
    beats = script.get("beats")
    if isinstance(beats, list):
        for index, beat in enumerate(beats, start=1):
            if isinstance(beat, Mapping):
                anchors.add(_beat_id(beat, index))
    return anchors


def _line_digest(script: Mapping[str, Any]) -> str:
    lines: list[str] = []
    title = _text(script.get("title"))
    if title:
        lines.append(f"TITLE: {title}")
    hook = _text(script.get("hook"))
    if hook:
        lines.append(f"HOOK: {hook}")
    beats = script.get("beats")
    if isinstance(beats, list):
        for index, beat in enumerate(beats, start=1):
            if not isinstance(beat, Mapping):
                continue
            beat_id = _beat_id(beat, index)
            narration = _text(beat.get("narration")) or _text(beat.get("text"))
            if narration:
                lines.append(f"BEAT {beat_id}: {narration}")
            on_screen = _text(beat.get("on_screen"))
            if on_screen:
                lines.append(f"ON-SCREEN {beat_id}: {on_screen}")
    payoff = _text(script.get("payoff"))
    if payoff:
        lines.append(f"PAYOFF: {payoff}")
    return "\n".join(lines)


def _pilot_claims(
    ctx: StageContext, script: Mapping[str, Any], base: list[dict[str, str]]
) -> list[dict[str, str]]:
    anchors = _anchors(script)
    digest = _line_digest(script)
    if not digest:
        raise StageError("factcheck: script has no lines to check")
    prompt = (
        "Extract every atomic, checkable factual claim from this short-video script. "
        "Cover its title, its hook, every beat's narration and on-screen text, and its payoff. "
        "One assertion per claim. Classify each claim kind as number, date, mechanism or statement. "
        'For every claim, set "line" to "title", "hook", "payoff" or the beat id it appears in. '
        'Return JSON exactly as {"claims": [{"text": "...", "kind": "number|date|mechanism|statement", "line": "beat-01"}]}.\n\n'
        f"SCRIPT:\n{digest}"
    )
    response = _llm_json(ctx, prompt, EXTRACT_SCHEMA, EXTRACT_SYSTEM, temperature=0.2)
    raw = response.get("claims") if isinstance(response, Mapping) else response
    extracted = _normalize_claims(raw, prefix="x")
    if not extracted:
        raise StageError("factcheck: the independent extraction found no claims")
    for claim in extracted:
        line = claim.get("line") or ""
        if line and line not in anchors:
            raise StageError(
                f"factcheck: extracted claim {claim['id']} names a nonexistent script line {line!r}"
            )
    ctx.log(f"factcheck: independently extracted {len(extracted)} claims")
    claims = _merge_claims(list(base), _spoken_claims(script, start=len(base) + 1))
    claims = _merge_claims(claims, extracted)
    by_text = {
        _normalized(claim["text"]): claim["line"] for claim in extracted if claim.get("line")
    }
    for claim in claims:
        if not claim.get("line") and _normalized(claim["text"]) in by_text:
            claim["line"] = by_text[_normalized(claim["text"])]
    ids = [claim["id"] for claim in claims]
    if len(set(ids)) != len(ids):
        raise StageError("factcheck: duplicate claim ids after independent extraction")
    return claims


def _publisher(url: str) -> str:
    host = (urlsplit(url).hostname or "").casefold()
    labels = host.split(".")
    return ".".join(labels[-2:]) if len(labels) >= 2 else host


def _pilot_evidence(ctx: StageContext, research: Mapping[str, Any]) -> list[dict[str, str]]:
    evidence = research.get("evidence")
    if not isinstance(evidence, list):
        raise StageError("factcheck: research.json has no evidence list")
    entries: list[tuple[str, str, str]] = []
    urls: list[str] = []
    for item in evidence:
        if not isinstance(item, Mapping):
            continue
        url = _text(item.get("url"))
        excerpt = _text(item.get("excerpt")) or _text(item.get("text"))
        if not url or not excerpt:
            continue
        entries.append((url, _text(item.get("title")), excerpt))
        if url not in urls:
            urls.append(url)
    if not entries:
        raise StageError("factcheck: research.json has no usable evidence excerpts")
    try:
        module = importlib.import_module("contentfactory.scout")
    except ModuleNotFoundError as exc:
        raise StageError(
            "factcheck: contentfactory.scout is not installed; cannot re-fetch the research sources"
        ) from exc
    fetch = getattr(module, "fetch_source", None)
    if not callable(fetch):
        raise StageError("factcheck: contentfactory.scout.fetch_source is not available")
    pages: dict[str, str] = {}
    for url in urls:
        try:
            page = fetch(url)
        except StageError as exc:
            ctx.log(f"factcheck: source re-fetch failed for {url}: {exc}")
            pages[url] = ""
            continue
        if not isinstance(page, Mapping):
            pages[url] = ""
            continue
        returned = _text(page.get("url")) or url
        if returned != url:
            raise StageError(
                f"factcheck: source {url} was substituted by {returned}; refusing the check"
            )
        pages[url] = _text(page.get("text"))
    validated: list[str] = []
    for url in urls:
        text = pages.get(url) or ""
        if not text:
            continue
        for entry_url, _title, excerpt in entries:
            if entry_url == url and _squashed(excerpt) not in _squashed(text):
                raise StageError(
                    f"factcheck: evidence excerpt for {url} is stale; refresh the research"
                )
        validated.append(url)
    if len(validated) < 2 or len({_publisher(url) for url in validated}) < 2:
        raise StageError(
            "factcheck: could not re-fetch two independent research sources; refusing the check"
        )
    ctx.log(f"factcheck: re-fetched {len(validated)} research source(s)")
    pack: list[dict[str, str]] = []
    for url in urls:
        if url not in validated:
            continue
        joined = " ".join(
            excerpt for entry_url, _title, excerpt in entries if entry_url == url
        )
        title = next(
            (title for entry_url, title, _excerpt in entries if entry_url == url and title), ""
        )
        pack.append({"url": url, "title": title, "text": joined})
    return pack


def _sources_per_claim(ctx: StageContext) -> int:
    factcheck_cfg = (ctx.channel or {}).get("factcheck") or {}
    if not isinstance(factcheck_cfg, Mapping):
        return 2
    try:
        return max(1, min(5, int(factcheck_cfg.get("sources_per_claim", 2))))
    except (TypeError, ValueError):
        return 2


def _search_query(ctx: StageContext, claim: Mapping[str, str]) -> str:
    """Turn a spoken claim into a short search query.

    A full sentence is a terrible search query: it retrieves dictionary pages and
    unrelated articles. Ask for a 3-8 word query, and fall back to the content
    words if the model cannot produce one. A caller-supplied query is preserved.
    """
    supplied = _text(claim.get("query"))
    text = _text(claim.get("text"))
    if supplied and supplied != text:
        return supplied[:120]
    prompt = (
        "Write one web search query of 3 to 8 words that would find authoritative "
        "evidence for this claim. Use the domain's terms, not the sentence. "
        'Return JSON exactly as {"query": "..."}.\n\n'
        f"CLAIM: {text}"
    )
    try:
        response = _llm_json(ctx, prompt, QUERY_SCHEMA, QUERY_SYSTEM, temperature=0.2)
        query = _text(response.get("query")) if isinstance(response, Mapping) else ""
    except Exception:  # noqa: BLE001 - a bad query must degrade, not fail the stage
        query = ""
    if not query:
        words = [word for word in re.findall(r"[A-Za-z0-9.+-]+", text) if len(word) > 2][:8]
        query = " ".join(words)
    return query[:120]


def _source_pack(ctx: StageContext) -> list[dict[str, str]]:
    """Fetch an episode's declared authoritative pages once, for every claim.

    A channel can pin a source pack in ``sources.json`` (an episode artifact).
    It is the difference between a judge that says "no evidence" and one that
    catches a pricing number that belongs to a different provider.
    """
    document = ctx.read_json("sources.json")
    if isinstance(document, Mapping):
        urls = document.get("urls") or []
    elif isinstance(document, list):
        urls = document
    else:
        urls = []
    pages: list[dict[str, str]] = []
    for url in urls:
        if not isinstance(url, str) or not url.startswith("http"):
            continue
        try:
            pages.append(search.fetch_text(url))
        except search.SearchError as exc:
            ctx.log(f"factcheck: source pack fetch failed for {url}: {exc}")
    if pages:
        ctx.log(f"factcheck: source pack {len(pages)} page(s)")
    return pages


def _evidence_block(evidence: Iterable[Mapping[str, str]]) -> str:
    blocks: list[str] = []
    for index, item in enumerate(evidence, start=1):
        blocks.append(
            f"[{index}] URL: {item.get('url', '')}\n"
            f"TITLE: {item.get('title', '')}\n"
            f"TEXT: {(item.get('text') or '')[:3000]}"
        )
    return "\n\n".join(blocks)


def _judge_prompt(claim: Mapping[str, str], evidence: list[dict[str, str]], search_error: str) -> str:
    block = _evidence_block(evidence) or "(no evidence was retrieved)"
    note = ""
    if search_error:
        note = (
            f"\nNOTE: the evidence search failed ({search_error}). "
            "Do not invent evidence or URLs; prefer not_checkable.\n"
        )
    return (
        "Check one claim against the supplied evidence.\n"
        f"CLAIM: {claim['text']}\n"
        f"CLAIM KIND: {claim['kind']}\n"
        "Allowed verdicts: supported|contradicted|unsupported|not_checkable.\n"
        "- supported: the evidence directly establishes the claim.\n"
        "- contradicted: the evidence directly contradicts the claim.\n"
        "- unsupported: relevant evidence exists but does not establish the claim.\n"
        "- not_checkable: no usable evidence, or the claim is an opinion/definition.\n"
        "evidence_quote must be copied verbatim from an evidence TEXT above; use \"\" if none fits.\n"
        "sources must contain only exact URLs listed in the evidence above.\n"
        f"{note}\nEVIDENCE:\n{block}\n\n"
        'Return JSON exactly as {"verdict": "...", "reason": "...", '
        '"evidence_quote": "...", "sources": ["..."]}.'
    )


def _filter_sources(
    raw: Any, evidence: list[dict[str, str]], verdict: str, fallback: bool = True
) -> list[str]:
    allowed: list[str] = []
    for item in evidence:
        url = _text(item.get("url"))
        if url and url not in allowed:
            allowed.append(url)
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, list):
        raw = []
    valid: list[str] = []
    for item in raw:
        if isinstance(item, str) and item in allowed and item not in valid:
            valid.append(item)
    # A supported/contradicted verdict must cite at least one fetched page. The
    # legacy stages substitute the whole pack; the pilot refuses to guess.
    if verdict in {"supported", "contradicted"} and not valid and fallback:
        valid = list(allowed)
    return valid


def _judge(
    ctx: StageContext,
    claim: Mapping[str, str],
    evidence: list[dict[str, str]],
    search_error: str,
    strict: bool = False,
) -> dict[str, Any]:
    prompt = _judge_prompt(claim, evidence, search_error)
    response = _llm_json(ctx, prompt, JUDGE_SCHEMA, JUDGE_SYSTEM, temperature=0.2)
    if not isinstance(response, Mapping):
        return {
            "verdict": "not_checkable",
            "reason": "judge returned a non-object response",
            "evidence_quote": "",
            "sources": [],
        }

    raw_verdict = _text(response.get("verdict")).casefold()
    verdict = raw_verdict if raw_verdict in VERDICTS else "not_checkable"
    reason = _text(response.get("reason"))
    if raw_verdict and raw_verdict not in VERDICTS:
        reason = f"invalid verdict {raw_verdict!r}: {reason}".strip(": ")

    quote = _text(response.get("evidence_quote"))
    sources: list[str] = []
    downgraded = False
    if not evidence:
        # Nothing was fetched, so a "supported"/"contradicted" verdict has no basis.
        if verdict in {"supported", "contradicted"}:
            verdict = "not_checkable"
            reason = f"no evidence was retrieved: {reason}".strip(": ")
            downgraded = True
        quote = ""
    elif verdict in {"supported", "contradicted"}:
        cited = _filter_sources(response.get("sources"), evidence, verdict, fallback=not strict)
        if strict:
            normalized = _normalized(quote)
            if len(normalized) < MIN_QUOTE_CHARS:
                verdict = "not_checkable"
                reason = "the judge gave no nontrivial verbatim evidence quote"
                downgraded = True
                quote = ""
            elif not cited:
                verdict = "not_checkable"
                reason = "the judge cited no fetched source"
                downgraded = True
                quote = ""
            elif not any(
                _squashed(quote) in _squashed(item.get("text") or "")
                for item in evidence
                if _text(item.get("url")) in cited
            ):
                verdict = "not_checkable"
                reason = "the quoted evidence does not appear in the cited source"
                downgraded = True
                quote = ""
        else:
            if not quote:
                verdict = "not_checkable"
                reason = "the judge gave no verbatim evidence quote"
                downgraded = True
            elif not _quote_found(quote, evidence):
                verdict = "not_checkable"
                reason = "the quoted evidence does not appear in the fetched pages"
                quote = ""
                downgraded = True
        sources = [] if downgraded else cited
    elif not strict:
        sources = _filter_sources(response.get("sources"), evidence, verdict)

    return {
        "verdict": verdict,
        "reason": reason,
        "evidence_quote": quote,
        "sources": sources,
    }


def _fails_gate(claim: Mapping[str, Any], strict: bool = False) -> bool:
    if claim["verdict"] == "contradicted":
        return True
    if strict:
        return claim["verdict"] != "supported" and claim.get("kind") in PILOT_BLOCKING_KINDS
    return claim["verdict"] == "unsupported" and claim["kind"] in CRITICAL_KINDS


def run(ctx: StageContext) -> StageResult:
    script = ctx.require("script.json")
    if not isinstance(script, Mapping):
        raise StageError("factcheck: script.json must contain a JSON object")

    research = ctx.read_json("research.json")
    pilot = isinstance(research, Mapping)
    claims = _collect_claims(script)
    if pilot:
        claims = _pilot_claims(ctx, script, claims)
        evidence_pack = _pilot_evidence(ctx, research)
        source_pack: list[dict[str, str]] = []
    else:
        if not claims:
            claims = _extract_claims(ctx, script)
        source_pack = _source_pack(ctx)
        evidence_pack = []

    checked: list[dict[str, Any]] = []
    flags: list[str] = []
    limit = _sources_per_claim(ctx)

    for claim in claims:
        evidence: list[dict[str, str]] = list(evidence_pack if pilot else source_pack)
        search_error = ""
        if not pilot:
            query = _search_query(ctx, claim)
            try:
                for page in search.evidence_for(query, limit=limit) or []:
                    if page.get("url") not in {item.get("url") for item in evidence}:
                        evidence.append(page)
            except search.SearchError as exc:
                search_error = str(exc)
                ctx.log(f"factcheck: search failed for {claim['id']}: {exc}")

        judged = _judge(ctx, claim, evidence, search_error, strict=pilot)
        record = {
            "id": claim["id"],
            "text": claim["text"],
            "verdict": judged["verdict"],
            "severity": _severity(claim["kind"]),
            "reason": judged["reason"],
            "evidence_quote": judged["evidence_quote"],
            "sources": judged["sources"],
        }
        if pilot:
            record["kind"] = claim["kind"]
            if claim.get("line"):
                record["line"] = claim["line"]
        checked.append(record)
        if _fails_gate({**record, "kind": claim["kind"]}, strict=pilot):
            verdict = str(judged["verdict"])
            flags.append(f"{claim['id']}:{verdict}")
            line = claim.get("line")
            if pilot and line and f"{line}:{verdict}" not in flags:
                flags.append(f"{line}:{verdict}")
        ctx.log(f"factcheck: {claim['id']} -> {judged['verdict']}")

    all_sources: list[str] = []
    for record in checked:
        for url in record["sources"]:
            if url not in all_sources:
                all_sources.append(url)

    passed = not flags
    document = {
        "schema": 2,
        "quote_checked": True,
        "pass": passed,
        "claims": checked,
        "sources": sorted(all_sources),
        "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    ctx.write_json("factcheck.json", document)

    return StageResult(artifact="factcheck.json", metrics={"pass": passed, "flags": flags})
