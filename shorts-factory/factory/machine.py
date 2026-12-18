"""The machine style: a 3D machine built from the cutaway kit's code parts (MachineFilm), planned by the text model.

No picture model at all. The text model writes a plan (prompts/machine.md, schema in cutaway-kit/docs/MACHINE-FILM.md),
the kit's check_machine.py judges it (its errors go back to the model), episode_to_machine.py times it to the narration,
and Remotion renders it. How Remotion is started (browser, GL, concurrency, a preview slice) is the settings' "render" block.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

from . import llm, voice, world
from .config import CFG, ROOT
from .film import FPS
from .llm import ModelError, ask_json, load, save

KIT = ROOT / "cutaway-kit"
TOOLS = KIT / "tools"
DOC = KIT / "docs/MACHINE-FILM.md"
EXAMPLE = KIT / "src/data/machine-fridge.plan.json"
SOUND = {"whip": "whoosh"}  # kit cue names the factory's mixer calls otherwise


def conf(key, default=None):
    return (CFG.get("render") or {}).get(key, default)


def kit(tool, *args, timeout=600):
    """One of the kit's tools. Returns (ok, its own words)."""
    done = subprocess.run([sys.executable, str(TOOLS / tool), *map(str, args)], capture_output=True, text=True, timeout=timeout)
    return done.returncode == 0, (done.stdout + done.stderr).strip()


def full_clock(folder):
    c = load(folder / "clock.json")
    return c if isinstance(c, dict) else {"scenes": c}


def beats(folder):
    """What the plan films, in order: the clock's visual beats when it has them (the converter then times one shot per beat), else its scenes."""
    c = full_clock(folder)
    scenes = c["scenes"]
    later = [s for s in scenes if s["start"] > 0.5 and s["words"]]
    local = any(s["words"][0]["start"] < s["start"] - 1e-3 for s in later) if later else True  # as episode_to_machine.py reads it
    words = [dict(text=w["text"], t=w["start"] + (s["start"] if local else 0)) for s in scenes for w in s["words"]]
    if c.get("beats"):
        rows = []
        for b in c["beats"]:
            said = " ".join(w["text"] for w in words if b["t0"] - 1e-3 <= w["t"] < b["t1"] - 1e-3)
            rows.append(dict(dur=b["t1"] - b["t0"], say=said, show=b.get("what_to_show", "")))
        return rows
    return [dict(dur=s["dur"], say=" ".join(w["text"] for w in s["words"]), show="") for s in scenes]


def schema():
    """The scene author's part of the kit's own documentation: the names, the parts, the anims, the camera, and the word references."""
    text = DOC.read_text()
    write = text[text.index("## Writing a scene"):text.index("### Captions, sound, render")]
    refs = text[text.index("## From an episode"):text.index("```", text.index("## From an episode"))]
    return write.strip() + "\n\n" + refs.strip()


def ask_plan(topic, script, facts, rows):
    template = (ROOT / "prompts/machine.md").read_text()
    lines = "\n".join(f"{i}. ({r['dur']:.1f} s) \"{r['say']}\"" + (f"\n   picture: {r['show']}" if r["show"] else "") for i, r in enumerate(rows, 1))
    return template.format(title=topic.get("title") or script.get("title", ""), belief=topic.get("belief", ""), mechanism=topic.get("mechanism", ""),
                           facts="\n".join(f"- {f['fact']}" for f in facts), count=len(rows), beats=lines, schema=schema(),
                           example=json.dumps({k: v for k, v in json.loads(EXAMPLE.read_text()).items() if not k.startswith("_")}, ensure_ascii=False))


def validate(folder, plan):
    """The kit's own verdict on a plan, timed to this film's narration: [] when it renders, else the errors."""
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "plan.json").write_text(json.dumps(plan))
        ok, said = kit("episode_to_machine.py", folder, Path(d) / "plan.json", Path(d) / "machine.json", "--public", Path(d) / "public", "--slug", "check")
        if not ok:
            return [said.splitlines()[-1] if said else "episode_to_machine.py failed"]
        ok, said = kit("check_machine.py", Path(d) / "machine.json", "--json")
        try:
            return json.loads(said[said.index("{"):])["errors"]
        except (ValueError, KeyError):
            return [] if ok else [said[-400:]]


def plan(topic, script, facts, style, folder, log):
    """The text model writes the machine; the kit's checker reads it; its errors go back to the model, up to `repairs` times."""
    rows = beats(folder)
    prompt = ask_plan(topic, script, facts, rows)

    def check(v):
        if not isinstance(v, dict) or not isinstance(v.get("shots"), list) or not isinstance(v.get("parts"), list) or not v["parts"]:
            raise ValueError('one JSON object with "parts" and "shots" lists')
        if len(v["shots"]) != len(rows):
            raise ValueError(f"exactly {len(rows)} shots, one per beat; got {len(v['shots'])}")
        if any("duration" in s for s in v["shots"]):
            raise ValueError("no shot has a duration: the converter takes it from the narration")
    note, repairs = "", int((style.get("machine") or {}).get("repairs", 2))
    for attempt in range(repairs + 1):
        v = ask_json("machine-plan", prompt + note, check, temperature=0.4, effort="low", max_tokens=48000)
        errors = validate(folder, v)
        if not errors:
            log(f"machine plan: {len(v['parts'])} parts, {len(v.get('anims', []))} anims, {len(v['shots'])} shots, accepted by the kit's checker")
            return v
        log(f"machine plan refused by the checker ({len(errors)} errors): {'; '.join(errors)[:300]}")
        note = ("\n\nThe renderer's checker refused your last plan:\n" + "\n".join(f"- {e}" for e in errors[:30])
                + "\nReturn the whole corrected plan, complete.")
    raise ModelError(f"machine-plan: the kit's checker still refused it after {repairs + 1} plans: {'; '.join(errors)[:300]}")


def assemble(folder):
    """machine-plan.json timed to the narration: durations, words, word references resolved. Silent: the factory mixes the sound."""
    with tempfile.TemporaryDirectory() as d:
        ok, said = kit("episode_to_machine.py", folder, folder / "machine-plan.json", Path(d) / "machine.json", "--public", Path(d) / "public", "--slug", folder.name)
        if not ok:
            raise RuntimeError(f"episode_to_machine.py failed: {said[-600:]}")
        scene = json.loads((Path(d) / "machine.json").read_text())
    scene.setdefault("audio", {}).pop("narration", None)
    return scene


def cues(scene):
    """The kit's own sound cues (MachineFilm.tsx collectCues), as events for the factory's mixer."""
    starts, t = [], 0.0
    for s in scene["shots"]:
        starts.append(t)
        t += s["duration"]
    raw = [dict(t=c["at"], kind=c["kind"], gain=c.get("gain", 1), why="explicit") for c in scene.get("sfx", [])]
    if (scene.get("audio") or {}).get("autoSfx") is not False:
        for i, s in enumerate(scene["shots"]):
            raw += [dict(t=starts[i], kind="whoosh", gain=0.5, why="cut")] * (i > 0)
            raw += [dict(t=starts[i] + c.get("at", 0.3), kind="pop", gain=0.6, why="callout") for c in s.get("callouts", [])]
            if s.get("pill"):
                raw.append(dict(t=starts[i] + s["pill"].get("at", 0.2), kind="tick", gain=0.8, why="pill"))
        raw += [dict(t=a["at"], kind="riser", gain=0.5, why="section") for a in scene.get("anims", []) if a["type"] == "section"]
    raw.sort(key=lambda c: c["t"])
    kept = []
    for c in raw:
        if kept and c["t"] - kept[-1]["t"] < 0.25:
            if c["why"] == "explicit":
                kept[-1] = c
            continue
        kept.append(c)
    return [dict(name=SOUND.get(c["kind"], c["kind"]), at=round(c["t"], 3), gain=c["gain"]) for c in kept]


def remotion(composition, out, props, frames=None):
    """npx remotion render, with the flags the settings give (render.*): the Mac needs none, a box without a GPU needs a browser and a GL."""
    cmd = ["npx", "remotion", "render", "src/index.ts", composition, str(out), f"--props={props}"]
    if conf("browser_executable"):
        cmd.append(f"--browser-executable={conf('browser_executable')}")
    if conf("gl"):
        cmd.append(f"--gl={conf('gl')}")
    if conf("chromium_flags"):
        cmd.append("--chromium-flags=" + json.dumps(conf("chromium_flags"), separators=(",", ":")))
    if conf("concurrency"):
        cmd.append(f"--concurrency={conf('concurrency')}")
    if conf("timeout_ms"):
        cmd.append(f"--timeout={conf('timeout_ms')}")
    if frames:
        cmd.append(f"--frames={frames}")
    cmd += [str(a) for a in conf("extra_flags", [])]
    voice.run(cmd, cwd=KIT, timeout=int(conf("render_timeout_s", 7200)))
    return cmd


def shoot(folder, scene, clock, style, log):
    """silent.mp4 and sfx.json, as package.build wants them from any film. render.preview_frames ("0-59") renders only that slice."""
    seconds = sum(s["duration"] for s in scene["shots"])
    if abs(seconds - (clock[-1]["start"] + clock[-1]["dur"])) > 0.1:
        raise RuntimeError(f"the machine film lasts {seconds:.2f} s and the narration {clock[-1]['start'] + clock[-1]['dur']:.2f} s")
    if conf("pixel_ratio"):
        scene = {**scene, "render": {**(scene.get("render") or {}), "pixelRatio": conf("pixel_ratio")}}
    props = folder / "machine-props.json"
    props.write_text(json.dumps({"scene": scene, "debug": False}))
    preview = conf("preview_frames")
    part = folder / "silent.part.mp4"
    log(f"rendering the machine film{f', frames {preview} only (preview)' if preview else ''}")
    remotion("MachineFilm", part, props, preview)
    probe = json.loads(voice.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,duration", "-of", "json", part]).stdout)["streams"][0]
    want = seconds
    if preview:
        a, _, b = str(preview).partition("-")
        want = (int(b or a) - int(a) + 1) / FPS
    if (probe["width"], probe["height"]) != (1080, 1920) or abs(float(probe["duration"]) - want) > 0.15:
        raise RuntimeError(f"Remotion rendered {probe['width']}x{probe['height']}, {float(probe['duration']):.2f} s; wanted 1080x1920, {want:.2f} s")
    part.replace(folder / "silent.mp4")
    props.unlink(missing_ok=True)
    save(folder / "sfx.json", cues(scene))
    return dict(renderer="MachineFilm", style=style.get("id"), video="silent.mp4", machine="machine.json", preview=preview or None,
                scenes=[dict(start=c["start"], dur=c["dur"]) for c in clock], captions=voice.captions(clock))


def make(topic, script, facts, clock, style, folder, step, log):
    """Plan, timed scene and silent film, each kept on disk so a killed run picks up where it stopped."""
    step(folder / "machine-plan.json", lambda: plan(topic, script, facts, style, folder, log))
    scene = step(folder / "machine.json", lambda: assemble(folder))
    return step(folder / "machine-film.json", lambda: shoot(folder, scene, clock, style, log))


def cover(folder, film, words, at, log=print):
    """The cover: the rendered film at that moment, the cover words large on it. [] when it cannot be made."""
    out = folder / "cover/machine-cover.png"
    out.parent.mkdir(exist_ok=True)
    try:
        seconds = float(json.loads(voice.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", folder / film["video"]]).stdout)["format"]["duration"])
        voice.run(["ffmpeg", "-v", "error", "-y", "-ss", round(min(at, seconds - 0.1), 2), "-i", folder / film["video"], "-frames:v", "1", out])
        picture = Image.open(out).convert("RGB")
        if words:
            draw = ImageDraw.Draw(picture)
            text, size = str(words).upper(), 150
            while size > 60:
                font = world.face(size)
                lines = world.wrap(draw, text, font, picture.width - 140)
                if len(lines) <= 3:
                    break
                size -= 10
            y = 260
            for line in lines:
                box = draw.textbbox((0, 0), line, font=font, stroke_width=8)
                draw.text(((picture.width - (box[2] - box[0])) / 2, y), line, font=font, fill=(255, 255, 255), stroke_width=8, stroke_fill=(0, 0, 0))
                y += box[3] - box[1] + 24
        picture.save(out)
        return [out]
    except (RuntimeError, OSError, ValueError, KeyError) as e:
        log(f"no cover from the machine film: {type(e).__name__}: {str(e)[:200]}")
        return []


def needs():
    """What must exist before a machine film is started."""
    return [str(p) for p in (KIT / "node_modules", TOOLS / "check_machine.py", TOOLS / "episode_to_machine.py", ROOT / "prompts/machine.md") if not p.exists()]

