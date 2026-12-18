"""Everything needed to publish by hand: the film, a cover, title, description, captions and sources. Uploads nothing."""
import json
import re
import subprocess
import textwrap
from pathlib import Path

from . import film as stage, llm, machine, voice, world


def flat_stretches(path, fps=30, min_s=0.15, std_max=12.0):
    """Stretches (start s, length s) where the picture is one flat colour, e.g. the camera inside a prop.
    Grey 90x160, the caption band (rows 95-125) left out so burned-in words do not hide a blank picture."""
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", "scale=90:160,format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    if not raw:
        return []
    d = np.frombuffer(raw, np.uint8)[: len(raw) // 14400 * 14400].reshape(-1, 160, 90).astype(np.float32)
    flat = np.concatenate([d[:, :95], d[:, 125:]], 1).std(axis=(1, 2)) < std_max
    out, start = [], None
    for i, f in enumerate(list(flat) + [False]):
        if f and start is None:
            start = i
        elif not f and start is not None:
            if (i - start) / fps >= min_s:
                out.append((round(start / fps, 2), round((i - start) / fps, 2)))
            start = None
    return out


def measure(path):
    """What the finished file really is, read back from disk."""
    probe = json.loads(voice.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,avg_frame_rate,duration", "-of", "json", path]).stdout)
    video = next(s for s in probe["streams"] if s["codec_type"] == "video")
    audio = next(s for s in probe["streams"] if s["codec_type"] == "audio")
    black = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-vf", "blackdetect=d=0.3:pix_th=0.04", "-an", "-f", "null", "-"],
                           capture_output=True, text=True).stderr.count("black_start")
    loud = voice.loudness(path)
    m = dict(width=video["width"], height=video["height"], fps=video["avg_frame_rate"], seconds=round(float(video["duration"]), 2),
             sound_minus_picture=round(float(audio["duration"]) - float(video["duration"]), 3), lufs=float(loud["input_i"]),
             peak=float(loud["input_tp"]), black_stretches=black, flat_stretches=flat_stretches(path))
    m["faults"] = [text for bad, text in [
        ((m["width"], m["height"]) != (1080, 1920), "not 1080x1920"), (m["fps"] != "30/1", "not 30 fps"),
        (not 32 <= m["seconds"] <= 59, "not 32 to 58 seconds"), (abs(m["sound_minus_picture"]) > 0.1, "sound and picture end apart"),
        (abs(m["lufs"] + 14) > 1.5, "loudness off"), (m["peak"] > -0.5, "sound may clip"), (black > 0, "black frames"),
        (bool(m["flat_stretches"]), f"one-colour frames at {', '.join(f'{a}s' for a, _ in m['flat_stretches'])}")] if bad]
    return m


def words(folder, topic, script, facts, log):
    """Titles, description, tags and cover words, each checked against the facts. Returns them and a note for the owner when one had to be improvised."""
    path, proof, good = folder / "words.json", "\n".join(f"- {f['fact']}" for f in facts), dict(titles=[])
    whole = lambda v: ("".join([v["description"], v["cover"], *v["tags"], *v["titles"]]), int(v["cover_shot"]))  # all text, or it breaks after the film is paid for
    fine = lambda verdict: re.fullmatch(r"\W*(none|ok|fine|correct|true|no|empty|n/?a|nothing( wrong)?|no (issues?|problems?))?\W*", str(verdict or ""), re.I)
    if path.exists():
        try:
            w = json.loads(path.read_text())  # checked when they were written
            whole(w)
            return w, w.get("note", "")
        except (ValueError, KeyError, TypeError, AttributeError):
            pass

    def check(v):
        whole(v)
        titles = [t for t in v["titles"] if 0 < len(t) <= 70]
        # people see these words before the film, so they get the same fact check
        wrong = llm.ask_json("package-check", f"""What is confirmed:
{proof}

Words written about the film:
{json.dumps(dict(titles=dict(enumerate(titles)), description=v["description"], cover=v["cover"]), ensure_ascii=False)}

Read each title, each sentence of the description and the cover words literally. One is wrong when it says something false, contradicted by the above, or promised but not supported. Questions and teasing are fine.
JSON: {{"titles": {{"0": "what is wrong with it, or empty"}}, "description": "what is wrong, or empty", "cover": "what is wrong, or empty"}}""",
                             lambda r: (r["titles"].values(), r["description"], r["cover"]), temperature=0, effort="low", max_tokens=8000)
        # what passed is kept, so one shaky title does not cost the whole page
        good["titles"] += [t for i, t in enumerate(titles) if fine(wrong["titles"].get(str(i))) and t not in good["titles"]]
        good.update({k: v[k] for k in ("description", "cover") if v[k] and fine(wrong[k]) and k not in good})
        good.update(tags=v["tags"], cover_shot=v["cover_shot"])
        if not all(good.get(k) for k in ("titles", "description", "cover")):
            raise ValueError(f"not true: {json.dumps(wrong, ensure_ascii=False)}")
        v.update(good)
    hook = script["shots"][0]["say"]  # checked already
    try:
        w = llm.ask_json("package", "Write the YouTube page for this Short. The script:\n" + "\n".join(f"{i + 1}. {s['say']}" for i, s in enumerate(script["shots"]))
                         + f"\n\nWhat is confirmed, say nothing beyond it:\n{proof}"
                         + """

titles: three options, at most 55 characters, specific, curious, literally true, no clickbait words, no emoji, no hashtags. Each title is the promise the film keeps in its first seconds: the reason a stranger clicks must be exactly what they get, so promise no more than the film shows. description: two short sentences that add curiosity without giving away the answer. tags: 8 to 12 search phrases people type. cover: the two to four words to print big on the cover, literally true, the promise the film visibly keeps. cover_shot: the number of the shot with the most striking picture.
JSON: {"titles": ["..."], "description": "...", "tags": ["..."], "cover": "...", "cover_shot": 1}""", check, temperature=0.6, effort="none", max_tokens=2000)
    except llm.ModelError as e:  # a finished film is never lost over its description
        if llm.down(e):
            raise  # everything is saved; the same words come when the provider is back
        short = [k for k in ("titles", "description", "cover") if not good.get(k)]
        w = {**dict(titles=[textwrap.shorten(hook, 70, placeholder="")], description=hook, tags=[topic["object"]], cover="", cover_shot=1), **{k: v for k, v in good.items() if v}}
        w["note"] = f"the YouTube page needs your hand: no confirmed {' or '.join(short) or 'words'}"
        log(w["note"])
    path.write_text(json.dumps(w, ensure_ascii=False, indent=1))
    return w, w.get("note", "")


def build(folder, out, topic, script, facts, pages, clock, film, done, minutes, log):
    out.mkdir(exist_ok=True)
    name = re.sub(r"^\d+-\d+-", "", folder.name)
    final = out / f"{name}.mp4"
    voice.mix(folder, json.loads((folder / "sfx.json").read_text()), folder / "silent.mp4", final)
    m = measure(final)
    used = {f for s in script["shots"] for f in s["facts"]}
    cited = [p for p in pages if any(s["source"] == p["id"] for f in facts if f["id"] in used for s in f["support"])]

    w, page = words(folder, topic, script, facts, log)
    shot = clock[min(max(1, int(w["cover_shot"])), len(clock)) - 1]
    painted = film.get("renderer") == "WorldFilm"  # a cutaway world rendered by the kit, not a page of drawings
    if painted:
        files = world.cover(folder, film, w["cover"], round(shot["start"] + shot["dur"] * 0.8, 2), log)
    elif film.get("renderer") == "MachineFilm":  # a 3D machine rendered by the kit
        files = machine.cover(folder, film, w["cover"], round(shot["start"] + shot["dur"] * 0.8, 2), log)
    else:
        files, _ = stage.shoot({**film, "captions": [], "title": w["cover"]}, [round(shot["start"] + shot["dur"] * 0.8, 2)], folder / "cover", png=True)
    if files:
        files[0].replace(out / "cover.png")
    (out / "captions.srt").write_text(voice.srt(film["captions"]))
    times = [round(m["seconds"] * (k + 0.5) / 20, 2) for k in range(20)]
    frames = folder / "cover"
    stills = []
    for k, t in enumerate(times):
        voice.run(["ffmpeg", "-v", "error", "-y", "-ss", t, "-i", final, "-frames:v", "1", "-vf", "scale=270:-1", frames / f"{k:02d}.jpg"])
        stills.append(frames / f"{k:02d}.jpg")
    kept = [(f, t) for f, t in zip(stills, times) if f.exists()]  # a very short film (a preview slice) may end before the last one
    stage.sheet([f for f, _ in kept], out / "contact-sheet.jpg", cols=10, width=200, labels=[f"{t:.0f}s" for _, t in kept])
    description = (w["description"].strip() + "\n\nSources:\n" + "\n".join(f"- {p['title']} ({p['publisher']}): {p['url']}" for p in cited)
                   + ("\n\nIllustrated with an image model and animated with code. Narrated by a synthetic voice." if painted else "\n\nAnimated with code. Narrated by a synthetic voice."))
    view = done["view"]
    why = "; ".join(m["faults"] + [f"not true in shot {s['shot']}: {s['problem']}" for s in view.get("false", [])] + ([f"the viewer gave it {view['score']:.0f}/10: {view['would_leave']}" if view["score"] else view["would_leave"]] if view["score"] < llm.CFG["ready_at"] else []))
    verdict = "weak" if why else "ready"
    (out / "youtube.json").write_text(json.dumps(dict(status="waiting for your review, nothing has been uploaded", verdict=verdict, title=w["titles"][0], other_titles=w["titles"][1:],
                                                      description=description, tags=w["tags"], synthetic_voice=True, **({"synthetic_images": True} if painted else {}), category="Science & Technology"), ensure_ascii=False, indent=1))
    by_id = {p["id"]: p for p in pages}
    (out / "sources.md").write_text(f"# {script['title']}\n\n" + "\n".join(
        f"**{i + 1}.** {s['say']}\n" + "".join(f"- {f['fact']}\n" + "".join(f"  - {by_id[q['source']]['publisher']}: \"{q['quote']}\" ({by_id[q['source']]['url']})\n" for q in f["support"])
                                               for f in facts if f["id"] in s["facts"]) for i, s in enumerate(script["shots"])))
    report = dict(film=final.name, verdict=verdict, why=why, measured=m, viewer=view, shots=[dict(shot=i + 1, score=s["score"], seen=s["seen"]) for i, s in enumerate(done["shots"])],
                  minutes=round(minutes, 1), model=llm.model_name(), preview=film.get("preview"), model_calls=llm.ledger.calls, usd_at_list_price=round(llm.ledger.usd, 3))
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))
    if why:
        log(f"weak: {why}")
    return dict(film=str(final), title=w["titles"][0], verdict=verdict, why=why, score=view["score"], would_leave=view["would_leave"],
                seconds=m["seconds"], minutes=minutes, usd=llm.ledger.usd, page=page)
