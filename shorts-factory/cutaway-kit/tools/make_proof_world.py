#!/usr/bin/env python3
"""Write src/data/world-touch-v2.json: the 7-shot proof episode over the
procedural phone-stack set. Geometry constants repeat src/sets/phoneStack.tsx
so anchors land on the drawn parts. Narration text is placeholder (no TTS in
the cloud); word timings are spread evenly inside each shot so captions,
pacing checks and SFX can be exercised. Usage: python3 tools/make_proof_world.py"""
import json, math, os

CX, A, B = 1080, 880, 440
C30, S30 = math.cos(math.pi / 6), 0.5
SLABS = {"glass": 700, "sensor": 1250, "display": 1800, "battery": 2360, "board": 2920}

def corners(cy):
    u = (A * C30, A * S30); v = (-B * C30, B * S30)
    p0 = (CX - u[0] / 2 - v[0] / 2, cy - u[1] / 2 - v[1] / 2)
    return p0, (p0[0] + u[0], p0[1] + u[1]), (p0[0] + u[0] + v[0], p0[1] + u[1] + v[1]), (p0[0] + v[0], p0[1] + v[1])

def at(slab, s, t):
    p0, p1, _, p3 = corners(SLABS[slab])
    return (p0[0] + (p1[0] - p0[0]) * s + (p3[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * s + (p3[1] - p0[1]) * t)

anchors = {}
def anc(name, xy, layer="stack"):
    anchors[name] = {"x": round(xy[0], 1), "y": round(xy[1], 1), "layer": layer}

S_TOUCH, T_TOUCH = 0.06 + 7 * 0.0733, 0.5          # column 8, row 5 crossing
anc("glass_mid", at("glass", 0.3, 0.3), "glass")
anc("glass_touch", at("glass", S_TOUCH, T_TOUCH), "glass")
anc("sensor_mid", at("sensor", 0.25, 0.3))
anc("sensor_edge", at("sensor", 0.85, 0.15))
anc("touch", at("sensor", S_TOUCH, T_TOUCH))
anc("row_a", at("sensor", 0.03, T_TOUCH)); anc("row_b", at("sensor", 1.0, T_TOUCH))
anc("col_a", at("sensor", S_TOUCH, 0.03)); anc("col_b", at("sensor", S_TOUCH, 1.0))
anc("row_label", at("sensor", 0.2, T_TOUCH)); anc("col_label", at("sensor", S_TOUCH, 0.85))
_, br1, _, _ = corners(SLABS["board"])
flex = [at("sensor", 1, 0.78), (br1[0] + 60, SLABS["sensor"] + 220), (br1[0] + 70, SLABS["board"] - 120), at("board", 0.86, 0.5), at("board", 0.62, 0.42)]
for i, p in enumerate(flex): anc(f"flex{i}", p)
cx_, cy_ = at("board", 0.62, 0.42); anc("chip", (cx_, cy_ - 40))
# one RGB pixel group on the display (cell 14, 6)
s0, t0 = 0.04 + 0.92 * 14 / 26, 0.06 + 0.88 * 6 / 13
ds, dt = 0.92 / 26, 0.88 / 13
for k, (s, t) in enumerate([(s0, t0), (s0 + ds, t0), (s0 + ds, t0 + dt), (s0, t0 + dt)]): anc(f"pix{k}", at("display", s, t))
anc("pixel", at("display", s0 + ds / 2, t0 + dt / 2))
anc("display_mid", at("display", 0.3, 0.7))
anc("board_mid", at("board", 0.25, 0.7))

tx, ty = anchors["touch"]["x"], anchors["touch"]["y"]
gx, gy = anchors["glass_touch"]["x"], anchors["glass_touch"]["y"]
chx, chy = anchors["chip"]["x"], anchors["chip"]["y"]
px_, py_ = anchors["pixel"]["x"], anchors["pixel"]["y"]

def pose(cx, cy, z, **k): return {"cx": round(cx, 1), "cy": round(cy, 1), "z": z, **k}

shots = [
    {"id": "s1_hook", "duration": 3.2, "transition": {"type": "cut"},
     "beat": "Glass can't feel your finger. So how does it know?",
     "camera": {"keys": [{**pose(1080, 1350, 1.15), "t": 0}, {**pose(gx, gy + 40, 1.75), "t": 3.2, "ease": "sine"}]},
     "callouts": [{"anchor": "glass_touch", "text": "COVER GLASS", "at": 1.0, "side": "left"}],
     "fx": [{"type": "pulse", "anchor": "glass_touch", "at": 0.25, "rings": 3}, {"type": "glow", "anchor": "glass_touch", "at": 0.25, "radius": 90}]},
    {"id": "s2_grid", "duration": 3.4, "transition": {"type": "move", "dur": 0.7},
     "beat": "Under the glass sits a clear grid of tiny electrodes.",
     "camera": {"keys": [{**pose(1120, 1270, 1.72), "t": 0}, {**pose(1040, 1230, 2.15), "t": 3.4, "ease": "sine"}]},
     "callouts": [{"anchor": "sensor_mid", "text": "SENSOR GRID", "at": 0.9, "side": "left"}, {"anchor": "sensor_edge", "text": "ELECTRODES", "at": 1.5, "side": "right"}],
     "fx": [{"type": "highlight", "layer": "stack", "poly": ["row_a", "col_a", "row_b", "col_b"], "at": 0.8, "out": 2.4, "color": "#6FE3FF"}]},
    {"id": "s3_rows_cols", "duration": 2.4, "transition": {"type": "move", "dur": 0.5},
     "beat": "Rows send a signal. Columns listen for it.",
     "camera": {"keys": [{**pose(tx - 60, ty + 20, 2.15), "t": 0}, {**pose(tx + 40, ty - 20, 2.7), "t": 2.4, "ease": "sine"}]},
     "callouts": [{"anchor": "row_label", "text": "ROW: SENDS", "at": 0.35, "side": "left"}, {"anchor": "col_label", "text": "COLUMN: LISTENS", "at": 1.25, "side": "right"}],
     "fx": [{"type": "trace", "layer": "stack", "path": ["row_a", "row_b"], "at": 0.3, "dur": 0.7, "color": "#FF8A3D"},
            {"type": "trace", "layer": "stack", "path": ["col_a", "col_b"], "at": 1.2, "dur": 0.7, "color": "#2FD6C9"}]},
    {"id": "s4_dip", "duration": 3.4, "transition": {"type": "move", "dur": 0.6},
     "beat": "Your finger steals some of that field, so one crossing reads lower.",
     "camera": {"keys": [{**pose(tx, ty - 140, 2.45), "t": 0}, {**pose(tx, ty - 50, 3.1), "t": 3.4, "ease": "sine"}], "shake": 0.8},
     "callouts": [{"anchor": "touch", "text": "CAPACITANCE DROPS", "at": 1.4, "side": "left"}],
     "fx": [{"type": "particles", "anchor": "touch", "preset": "charge", "at": 0.2, "out": 2.6, "rate": 30},
            {"type": "glow", "anchor": "touch", "at": 1.2, "radius": 120, "color": "#6FE3FF"},
            {"type": "pulse", "anchor": "touch", "at": 1.3, "rings": 2, "color": "#6FE3FF"}]},
    {"id": "s5_controller", "duration": 4.0, "transition": {"type": "whip", "dur": 0.4},
     "beat": "A controller chip scans every crossing, finds the dip, and sends a coordinate.",
     "camera": {"keys": [{**pose(chx - 90, chy - 140, 1.8), "t": 0}, {**pose(chx - 20, chy - 70, 2.35), "t": 4.0, "ease": "sine"}]},
     "callouts": [{"anchor": "chip", "text": "TOUCH CONTROLLER", "at": 0.9, "side": "left"},
                  {"anchor": "chip", "text": "ROW 5 / COL 8", "at": 2.4, "kind": "pill", "dx": 150, "dy": -300}],
     "fx": [{"type": "flow", "layer": "stack", "path": [f"flex{i}" for i in range(5)], "at": 0.3, "count": 16, "speed": 900},
            {"type": "glow", "anchor": "chip", "at": 1.4, "radius": 150},
            {"type": "particles", "anchor": "chip", "preset": "sparks", "at": 2.3, "out": 2.9, "rate": 40}]},
    {"id": "s6_pixels", "duration": 3.4, "transition": {"type": "move", "dur": 0.7},
     "beat": "The screen redraws right under your finger, before you notice.",
     "camera": {"keys": [{**pose(px_ - 40, py_ + 30, 2.25), "t": 0}, {**pose(px_ + 20, py_ - 20, 2.9), "t": 3.4, "ease": "sine"}]},
     "callouts": [{"anchor": "pixel", "text": "OLED PIXELS", "at": 0.9, "side": "left"}],
     "fx": [{"type": "highlight", "layer": "stack", "poly": ["pix0", "pix1", "pix2", "pix3"], "at": 0.8}, {"type": "glow", "anchor": "pixel", "at": 1.0, "radius": 70}]},
    {"id": "s7_loop", "duration": 2.8, "transition": {"type": "move", "dur": 1.2},
     "beat": "All because glass can't feel you.",
     "camera": {"keys": [{**pose(1080, 1500, 1.32), "t": 0}, {**pose(1080, 1350, 1.12), "t": 2.8, "ease": "sine"}]},
     "fx": [{"type": "pulse", "anchor": "glass_touch", "at": 1.9, "rings": 2}]},
]

EMPH = ["FEEL", "GRID", "LOWER", "COORDINATE", "KNOW"]
words, t0 = [], 0.0
for s in shots:
    ws = s["beat"].split()
    a, b = t0 + 0.15, t0 + s["duration"] - 0.2
    step = (b - a) / len(ws)
    for i, w in enumerate(ws):
        words.append({"text": w, "start": round(a + i * step, 3), "end": round(a + (i + 0.92) * step, 3)})
    t0 += s["duration"]

world = {
    "version": 1, "title": "How a touchscreen knows where you touched (proof, placeholder narration)",
    "fps": 30, "width": 1080, "height": 1920,
    "set": {"width": 2160, "height": 3840, "background": "#E9DCC2", "layers": [
        {"id": "bg", "depth": 0.0, "proc": "phone/bg"},
        {"id": "rings", "depth": 0.2, "proc": "phone/rings"},
        {"id": "stack", "depth": 0.62, "proc": "phone/stack"},
        {"id": "glass", "depth": 0.74, "proc": "phone/glass"},
        {"id": "fg", "depth": 1.0, "proc": "phone/fg", "opacity": 0.9}]},
    "anchors": anchors, "shots": shots, "words": words,
    "captions": {"maxWords": 3, "maxChars": 16, "y": 1330, "size": 88, "emphasis": EMPH},
    "style": {"accent": "#FFD21F"},
    "audio": {"sfxGainDb": -8, "autoSfx": True},
}
out = os.path.join(os.path.dirname(__file__), "..", "src", "data", "world-touch-v2.json")
os.makedirs(os.path.dirname(out), exist_ok=True)
json.dump(world, open(out, "w"), indent=1)
print("wrote", os.path.normpath(out), f"{sum(s['duration'] for s in shots):.1f}s", len(shots), "shots", len(words), "words")
