"""Picks topics, writes competing scripts, chooses one, and checks every line against the facts."""
import json
import random
from concurrent.futures import ThreadPoolExecutor

from .llm import ROOT, BudgetSpent, ModelError, ask_json, many

TOPICS = (ROOT / "prompts/topics.md").read_text()
WRITER = (ROOT / "prompts/writer.md").read_text()
FIELDS = ["screens and displays", "sound and headphones", "memory and storage", "radio, Wi-Fi and Bluetooth", "batteries and charging",
          "cameras and lenses", "the internet's cables and servers", "cards, locks and keys", "cars and bikes", "kitchen machines",
          "satellites and navigation", "printers, scanners and barcodes", "lights and lasers", "clocks, sensors and motors",
          "computer chips", "heating, cooling and fridges", "lifts, doors and everyday mechanics", "hospital and lab machines"]
ANGLES = ["Open on the viewer's own hand or device doing the impossible-looking thing, in the middle of the action.",
          "Open by naming what everybody believes about this object and breaking it in the same breath.",
          "Open inside the object, at the strangest moment of the mechanism, then pull back to the everyday situation."]


def topics(done, shelf, log):
    """A ranked list of ideas, never close to anything made or tried before."""
    avoid = "\n".join(f"- {d}" for d in done) or "- nothing yet"
    fields = ", ".join(random.sample(FIELDS, 6))

    def check(v):
        for t in v:
            t["title"], t["belief"], t["mechanism"], t["last_line"], t["object"], [q + "" for q in t["searches"]]
        if len(v) < 6:
            raise ValueError("give 14 topics")
    ideas = ask_json("topics", f"""Propose 14 topics. Spread them over these fields: {fields}.

The studio already has these drawn beautifully: {", ".join(shelf)}. About half of your ideas should star one of them ("-open" means we can show its inside). Only where the story is truly good.

Already made or tried. Do not repeat these or anything that uses the same mechanism:
{avoid}

JSON: [{{"title": "the idea in under 12 words", "belief": "what the viewer wrongly assumes or cannot explain", "mechanism": "the one physical process, in one sentence", "last_line": "the new fact the film ends on", "object": "the hero object on screen", "searches": ["three web searches that would find pages explaining exactly this mechanism", "...", "..."]}}]""",
                     check, system=TOPICS, temperature=1.0, effort="low", max_tokens=24000)
    listing = "\n".join(f"{i}. {t['title']} | belief: {t['belief']} | mechanism: {t['mechanism']} | ends on: {t['last_line']} | on screen: {t['object']}"
                        for i, t in enumerate(ideas))
    ranks = ask_json("topics-rank", f"""You scroll Shorts at night, bored, thumb moving. You also happen to know how these things really work.
Here are ideas for 45-second animated films:
{listing}

Score each 0 to 10 on: stop (would the first second stop your thumb), payoff (would you tell a friend the last fact), draw (can the whole mechanism be SHOWN with moving objects, no words), known (would a ten-year-old name the hero object from its outline alone; a gas valve or a thermocouple is 1, a toaster is 10; take 4 points off for an object that is much wider than tall, such as a bicycle or a car), true (is it correct and settled textbook knowledge; 0 if the mechanism or the last fact is wrong or disputed, or if it is said of the thing in everybody's home but holds only for an old or special kind: most wall clocks run on a battery, most cookers have no pilot flame).
Be harsh, use the whole range. Ignore ideas that repeat these: {"; ".join(done[-60:]) or "none"} (give them stop 0).
JSON: [{{"i": 0, "stop": 0, "payoff": 0, "draw": 0, "known": 0, "true": 0}}]""",
                     lambda v: [r.update({k: float(r[k]) for k in ("stop", "payoff", "draw", "known", "true")}, i=int(r["i"])) for r in v], rows=True,
                     temperature=0.2, effort="low", max_tokens=16000)
    score = {r["i"]: 0 if min(r["true"], r["stop"]) < 5 or min(r["draw"], r["known"]) < 6 else r["stop"] * 1.5 + r["payoff"] * 1.2 + r["draw"] * 1.3 + r["known"] + r["true"]
             for r in ranks if r["i"] < len(ideas)}
    best = sorted((i for i in score if score[i]), key=lambda i: -score[i])
    log("ideas, best first: " + " / ".join(f"{ideas[i]['title']} ({score[i]:.0f})" for i in best[:6]))
    return [ideas[i] for i in best]


def _check_script(v):
    shots = v["shots"]
    if not 8 <= len(shots) <= 10:
        raise ValueError(f"{len(shots)} shots; write 8 to 10")
    for s in shots:
        s["say"], s["show"], list(s["facts"])
        s.setdefault("tone", "normal")


def _words(film):
    return sum(len(s["say"].split()) for s in film["shots"])


def trim(film, low=90, high=122):
    """Models cannot count their own words, so count for them and ask for a cut. Never fails: the clock has the last say."""
    for _ in range(3):
        n = _words(film)
        if low <= n <= high:
            break
        counts = ", ".join(f"{i}: {len(s['say'].split())}" for i, s in enumerate(film["shots"]))
        try:
            film = ask_json("trim", f"This script has {n} spoken words; it needs {low + 5} to {high - 5}. Words per shot now: {counts}. "
                            + (f"Remove about {n - high + 8} words: cut filler, double statements and the weakest half-sentences, and keep the hook, the mechanism and the last line." if n > high else "Let the mechanism breathe a little more, without new facts.")
                            + f" Change nothing else.\n\n{json.dumps(film, ensure_ascii=False)}\n\n{SHAPE}",
                            _check_script, system=WRITER, temperature=0.3, effort="none", max_tokens=6000)
        except BudgetSpent:
            raise
        except ModelError:
            break
    return film


def _form(facts):
    return f"""FACTS (the only things you may state as fact):
{chr(10).join(f"{f['id']}. {f['fact']}" for f in facts)}"""


SHAPE = """JSON: {"title": "a title of at most 55 characters that opens a question without lying", "shots": [{"say": "the spoken words", "tone": "hook|normal|reveal", "show": "who acts, what it does, what visibly changes", "facts": ["F1"]}]}
tone is "hook" for the first shot, "reveal" for the one or two shots where it clicks, otherwise "normal". facts lists the ids this shot relies on, or [] for questions and scene setting."""


def script(topic, facts, log):
    """Three writers, three angles, one independent editor who picks and gives notes, one rewrite."""
    brief = f"TOPIC: {topic['title']}\nThe viewer assumes: {topic['belief']}\nThe object: {topic['object']}\nA possible ending: {topic['last_line']}\nThese were guesses made before the research. Where the facts disagree, follow the facts and build the film on the most surprising thing they actually say.\n\n{_form(facts)}"

    def write(angle):
        return ask_json("write", f"{brief}\n\nANGLE: {angle}\n\nWrite the film. {SHAPE}", _check_script, system=WRITER, temperature=0.9, effort="low", max_tokens=20000)
    with ThreadPoolExecutor(3) as pool:
        drafts = list(pool.map(write, ANGLES))
    text = "\n\n".join(f"=== SCRIPT {i} ===\n" + "\n".join(f"[{s['show']}]\n{s['say']}" for s in d["shots"]) for i, d in enumerate(drafts))

    def check(v):
        drafts[int(v["pick"])], v["notes"], v["why"]
    verdict = ask_json("edit", f"""You edit a Shorts channel whose viewers leave within a second if they can. Read these {len(drafts)} scripts for the same film; the words in brackets are what the viewer sees.

{text}

Pick the one a stranger is most likely to finish and repeat to a friend. Then give the writer at most six precise notes that would make it clearly better: a weak or slow hook, a step the viewer cannot follow, a line that repeats another, a shot nobody could draw as an action, a sentence you would never say out loud to a friend, textbook words, a last line that only sums up. Quote the line, then write the better line yourself. Borrow a better line from the other scripts where one exists.
JSON: {{"pick": 0, "why": "...", "notes": ["..."]}}""", check, temperature=0.3, effort="low", max_tokens=16000)
    best = drafts[int(verdict["pick"])]
    log(f"picked script {verdict['pick']}: {verdict['why'][:160]}")
    return trim(ask_json("rewrite", f"{brief}\n\nYour current script:\n{json.dumps(best, ensure_ascii=False)}\n\nThe editor's notes:\n" + "\n".join(f"- {n}" for n in verdict["notes"])
                    + f"\n\nWrite the final version. Keep what already works. {SHAPE}", _check_script, system=WRITER, temperature=0.6, effort="low", max_tokens=20000))


def inspect(film, facts, only=None):
    """Judges words and picture of the lines in `only` (default all), three per call, with the whole film as context.
    Returns the lines that do not hold."""
    proof = "\n".join(f"{f['id']}. {f['fact']}\n" + "\n".join(f"    \"{s['quote']}\"" for s in f["support"]) for f in facts)
    lines = "\n".join(f"{i}. SAYS: {s['say']}\n   SHOWS: {s['show']}" for i, s in enumerate(film["shots"]))

    def judge(few):
        def check(v):
            v["lines"] = many(v["lines"])
            if sorted(int(r["line"]) for r in v["lines"]) != few:
                raise ValueError(f"give exactly one row for each of the lines {few}")
            for r in v["lines"]:
                r["claim"], r["why"], r["instead"]
                if r["words"] not in ("ok", "wrong", "unsupported") or r["picture"] not in ("ok", "false"):
                    raise ValueError("words is ok, wrong or unsupported; picture is ok or false")
        return ask_json("verify", f"""You are the fact checker of a science channel. A wrong film is worse than no film. Confirmed facts, each with the passages that prove it:
{proof}

The film, line by line. SAYS is spoken, SHOWS is drawn:
{lines}

Judge ONLY these lines: {", ".join(map(str, few))}. The others are context: they tell you what "it" means and what has already happened.
For each: first write down in one sentence what it literally claims about how the world works, with the subject it names (if it says the kettle, it claims it of the whole kettle). Then look for that claim in the facts and passages above, not in your own knowledge.

"words" judges SAYS:
"ok": the facts support it, or it follows directly from them, or it claims nothing (a question, talking to the viewer, setting the scene, something everybody can see for themselves). Plain rewording and strong verbs are fine. A condition or limit stated in a neighbouring line counts as said.
"wrong": the facts say otherwise: a different cause, direction, order, actor or amount. Read the hook literally too: "your kettle never touches the water" is wrong when only its sensor doesn't.
"unsupported": it may be true, but nothing above says it. Any number that is not above. Also when it promises more than the source ("always" for "can", "only" for "mainly").

"picture" judges SHOWS:
"false": someone who believes the picture would be wrong about how the thing works: a mechanism the facts contradict or that was invented, a part doing its job in the wrong place, steps in the wrong order, the wrong thing acting (a magnet that only holds a flap is seen lifting it), the effect going the wrong way.
"ok": everything else. It is a drawing. Looks, materials, colours, layers, sizes, glow, hands, rooms, extra everyday objects, invisible things made visible, and details on which the facts are silent are the artist's business and never a reason to reject.

If words or picture fail, "why" says which claim and which fact, and "instead" gives a replacement for what failed, about the same length, that the facts support and that keeps the story moving. Otherwise leave both empty.
JSON: {{"lines": [{{"line": {few[0]}, "claim": "...", "words": "ok|wrong|unsupported", "picture": "ok|false", "why": "", "instead": ""}}]}}""",
                        check, temperature=0, effort="low", max_tokens=24000)["lines"]
    only = sorted(range(len(film["shots"])) if only is None else only)
    if not only:
        return []
    with ThreadPoolExecutor(4) as pool:
        rows = [r for few in pool.map(judge, [only[i:i + 3] for i in range(0, len(only), 3)]) for r in few]
    return [dict(line=int(r["line"]), verdict=r["words"] if r["words"] != "ok" else "false picture", why=r["why"], instead=r["instead"])
            for r in rows if r["words"] != "ok" or r["picture"] != "ok"]


def aloud(film, only):
    """Someone who does not know the subject hears the film once. Returns the lines in `only` that stumble."""
    if not only:
        return []
    lines = "\n".join(f"{i}. {s['say']}" for i, s in enumerate(film["shots"]))

    def check(v):
        v["stumbles"] = many(v["stumbles"])
        for p in v["stumbles"]:
            film["shots"][int(p["line"])], p["why"], p["instead"]
    try:
        v = _hear(lines, check)
    except BudgetSpent:
        raise
    except ModelError:  # taste may not hold up a film that is true
        return []
    return [dict(line=int(p["line"]), verdict="clumsy", why=p["why"], instead=p["instead"]) for p in v["stumbles"] if int(p["line"]) in only]


def _hear(lines, check):
    return ask_json("aloud", f"""Read this narration out loud, once, as a storyteller would. The listener is bright, knows nothing about the subject and hears every line only once.
{lines}

List the lines that stumble, at most four, the worst first. Trust your ear and your first reading: a word the listener would not know, a sentence nobody would say across a table, a list or an aside ("one more thing"), a semicolon, two ideas in one line, a line that does not follow from the one before it, a line that takes the story backwards, a last line that only repeats what was already said. For each, write the line you would say instead: same meaning, same length, natural. Keep every "can", "may" and "most". Do not touch lines that work.
JSON: {{"stumbles": [{{"line": 0, "why": "...", "instead": "..."}}]}}""", check, temperature=0.3, effort="low", max_tokens=16000, tries=1, limit=150)


def _repair(film, topic, facts, bad, final):
    """New words and picture for the rejected lines. Every other line is kept by code, not by asking nicely."""
    want = sorted({p["line"] for p in bad})

    def check(v):
        v["shots"] = many(v["shots"])
        if not set(want) <= {int(s["line"]) for s in v["shots"]}:  # it often sends the whole film back; the extra lines are ignored
            raise ValueError(f"give the lines {want}")
        for s in v["shots"]:
            s["say"] + s["show"], list(s["facts"])
    v = ask_json("repair", f"TOPIC: {topic['title']}\n\n{_form(facts)}\n\nThe script:\n" + "\n".join(f"{i}. [{s['show']}] {s['say']}" for i, s in enumerate(film["shots"]))
                 + "\n\nThese lines were rejected:\n" + "\n".join(f"- line {p['line']} ({p['verdict']}): {p['why']} Suggested: {p['instead']}" for p in bad)
                 + "\n\nRewrite exactly those lines, spoken words and picture; keep whichever of the two was not criticised. Do not patch a correction into the old sentence: say the true thing the way the rest of the film talks, so that it follows from the line before and leads to the line after. If the true thing is a detail nobody needs, tell another step from the facts in its place."
                 + (" This is the last try. Pick one fact for each line, say just that in plain words with its limits, and let the picture show only that. An opening line may be a question." if final else "")
                 + f"\n\nReturn {len(want)} shots and no others: line {', '.join(map(str, want))}.\nJSON: " + "{\"shots\": [{\"line\": 0, \"say\": \"the spoken words\", \"show\": \"who acts, what it does, what visibly changes\", \"facts\": [\"F1\"]}]}",
                 check, system=WRITER, temperature=0.5, effort="low", max_tokens=20000)
    new = {int(s["line"]): s for s in v["shots"]}
    return dict(film, shots=[dict(s, **{k: new[i][k] for k in ("say", "show", "facts")}) if i in want else s for i, s in enumerate(film["shots"])])


_proven = set()  # (words, picture, facts) that passed; a line is judged again only when one of them changes, also after fit()


def verify(film, topic, facts, log, rounds=3):
    """Fact check and read-aloud at the same time, then repair and judge only what changed. After the last round a line that
    still fails goes back to its last proven version, or is cut. Returns the film, or None when too little of it is true."""
    proof = json.dumps(facts)

    def key(film, i):  # the limit that makes a line true may stand in the line beside it, so the neighbours belong to the verdict
        says = ["", *(s["say"] for s in film["shots"]), ""]
        return says[i], says[i + 1], says[i + 2], film["shots"][i]["show"], proof

    def unproven(film):
        return [i for i in range(len(film["shots"])) if key(film, i) not in _proven]
    good = {}  # line number -> its last proven version
    todo = unproven(film)
    with ThreadPoolExecutor(1) as pool:
        style = pool.submit(aloud, film, todo)  # taste is asked once; only the truth is asked again
        for n in range(rounds + 1):
            bad = inspect(film, facts, todo)
            false = {p["line"] for p in bad}
            for i in set(todo) - false:
                good[i] = film["shots"][i]
                _proven.add(key(film, i))
            bad += style.result() if n == 0 else []
            for p in bad:
                log(f"line {p['line']} {p['verdict']}: {film['shots'][p['line']]['say'][:70]} ({str(p['why'])[:110]})")
            if not bad:
                log(f"every line checked against the facts after {n} repairs")
                return film
            if n < rounds:
                film = _repair(film, topic, facts, bad, n + 1 == rounds)
                todo = unproven(film)
    cut = false - set(good)
    film = dict(film, shots=[good[i] if i in false else s for i, s in enumerate(film["shots"]) if i not in cut])
    gone, lost = len(cut), True
    while lost:  # what was cut may have carried the limit that made its neighbour true, and so on; every round is one line shorter
        last = unproven(film)
        lost = {p["line"] for p in inspect(film, facts, last)}
        _proven.update(key(film, i) for i in set(last) - lost)
        film, gone = dict(film, shots=[s for i, s in enumerate(film["shots"]) if i not in lost]), gone + len(lost)
    shots = film["shots"]
    log(f"{len(false) - len(cut)} lines went back to their proven version, {gone} never became true and were cut")
    if len(shots) < 6:
        return None
    shots[0] = dict(shots[0], tone="hook")  # the opening itself may have been cut
    return dict(film, shots=shots)


def fit(film, seconds, low, high):
    """The spoken film came out too short or too long."""
    words = sum(len(s["say"].split()) for s in film["shots"])
    want = round(words * (sum((low, high)) / 2) / seconds)
    return ask_json("fit", f"Spoken aloud this script runs {seconds:.0f} seconds; it must run {low + 4} to {high - 4}. Rewrite it to about {want} words. {'Cut the weakest lines' if seconds > high else 'Let the key steps breathe'}; add no new facts.\n\n{json.dumps(film, ensure_ascii=False)}\n\n{SHAPE}",
                    _check_script, system=WRITER, temperature=0.4, effort="none", max_tokens=6000)


if __name__ == "__main__":  # python3 -m factory.story: the settling rules, offline, with a judge that hates one line and changes its mind about another
    asked = []

    def inspect(film, facts, only=None):
        asked.append(list(only))
        says = [s["say"] for s in film["shots"]] + [""]
        return [dict(line=i, verdict="wrong", why="", instead="") for i in only
                if "lie" in says[i] or "worse" in says[i] or says[i].endswith("always") and "only" not in says[i + 1]]

    def aloud(film, only):
        return [dict(line=i, verdict="clumsy", why="", instead="") for i in only if i == 2]

    def _repair(film, topic, facts, bad, final):
        new = {0: "lie again", 2: "worse"}
        return dict(film, shots=[dict(s, say=new.get(i, "lie") + str(len(asked))) if i in {p["line"] for p in bad} else s for i, s in enumerate(film["shots"])])
    out = verify(dict(shots=[dict(say=w, show="", tone="normal") for w in ["lie", "b", "c", "d", "e", "f", "g", "h"]]), {}, [], lambda m: None)
    near = [0, 1, 2, 3]  # the two rejected lines and their neighbours
    assert asked == [list(range(8)), near, near, near, [0]], asked  # other approved lines are never asked about again, and it ends
    assert [s["say"] for s in out["shots"]] == list("bcdefgh") and out["shots"][0]["tone"] == "hook"  # lie cut, clumsy fix undone
    asked.clear()
    verify(out, {}, [], lambda m: None)
    assert asked == [[]], asked  # nothing changed, nothing is judged
    out = verify(dict(shots=[dict(say=w, show="", tone="normal") for w in ["a", "always", "only always", "only lie", "e", "f", "g", "h", "i"]]), {}, [], lambda m: None)
    assert [s["say"] for s in out["shots"]] == list("aefghi"), out  # a limit that leaned on a limit that was cut
    out = verify(dict(shots=[dict(say=w, show="", tone="normal") for w in ["a", "always", "only lie", "d", "e", "f", "g", "h"]]), {}, [], lambda m: None)
    assert [s["say"] for s in out["shots"]] == list("adefgh"), out  # the limit was cut, so the line it made true went too
    print("settles")
