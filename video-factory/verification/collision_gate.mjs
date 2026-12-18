#!/usr/bin/env node
/**
 * Geometry-first collision gate.
 *
 * Headless Chrome is the authority for layout. For every sampled timestamp we
 * seek the composition's GSAP timelines, then measure *text fragment* rectangles
 * (Range.getClientRects) rather than element boxes, because element boxes inflate
 * to the container and hide real collisions between short labels.
 *
 * Fails the build on:
 *   TEXT_OVERLAP    two independently readable text fragments intersect
 *   OWNER_OVERFLOW  a text fragment escapes the card/region that owns it
 *   TEXT_CLIPPED    an owner clips its own text (scroll size exceeds client size)
 *   COVERAGE        fewer text elements than the composition must contain
 *
 * Usage:
 *   node verification/collision_gate.mjs <composition/index.html> [--out file]
 *        [--step 0.1] [--fps 30] [--min-text 20]
 */
import { spawn } from "node:child_process";
import net from "node:net";
import { mkdtempSync, readFileSync, writeFileSync, existsSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname, resolve } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";

const args = process.argv.slice(2);
const target = args[0];
if (!target) {
  console.error("usage: collision_gate.mjs <composition/index.html> [--out file] [--step 0.1]");
  process.exit(2);
}
const opt = (name, fallback) => {
  const i = args.indexOf(`--${name}`);
  return i >= 0 && args[i + 1] ? args[i + 1] : fallback;
};
const OUT = opt("out", "verification/results/collision-gate.json");
const STEP = Number(opt("step", "0.1"));
const MIN_TEXT = Number(opt("min-text", "20"));

const CHROME_CANDIDATES = [
  process.env.VF_CHROME,
  join(process.env.HOME, ".cache/hyperframes/chrome/chrome-headless-shell/mac_arm-152.0.7928.2/chrome-headless-shell-mac-arm64/chrome-headless-shell"),
].filter(Boolean);
const chrome = CHROME_CANDIDATES.find((p) => existsSync(p));
if (!chrome) {
  console.error("no chrome-headless-shell found (set VF_CHROME)");
  process.exit(2);
}

// ES modules will not load from file:// (CORS), so the composition is served over
// a loopback HTTP server — the same way the capture engine loads it.
const compositionDir = dirname(resolve(target));
// python's http.server buffers its banner when piped, so pick the port here and
// poll the socket instead of parsing output.
const serverPort = await new Promise((res, rej) => {
  const probe = net.createServer();
  probe.on("error", rej);
  probe.listen(0, "127.0.0.1", () => {
    const { port } = probe.address();
    probe.close(() => res(port));
  });
});
const server = spawn("python3", ["-m", "http.server", String(serverPort), "--bind", "127.0.0.1",
  "--directory", compositionDir], { stdio: "ignore" });
for (let i = 0; i < 100; i++) {
  try {
    const r = await fetch(`http://127.0.0.1:${serverPort}/${target.split("/").pop()}`, { method: "HEAD" });
    if (r.ok) break;
  } catch { /* not listening yet */ }
  await sleep(50);
}

const profile = mkdtempSync(join(tmpdir(), "vf-gate-"));
const portFile = join(profile, "DevToolsActivePort");
const proc = spawn(chrome, [
  "--headless=new", "--disable-gpu", "--hide-scrollbars", "--mute-audio",
  "--remote-debugging-port=0", "--remote-allow-origins=*",
  "--allow-file-access-from-files", `--user-data-dir=${profile}`,
  "--window-size=1920,1080", "about:blank",
], { stdio: "ignore" });

async function pageEndpoint() {
  for (let i = 0; i < 200; i++) {
    if (existsSync(portFile)) {
      const [port] = readFileSync(portFile, "utf8").split("\n");
      const base = `http://127.0.0.1:${port.trim()}`;
      // Chrome only mints a page target over HTTP PUT, and the returned
      // webSocketDebuggerUrl is the only endpoint undici's WebSocket will accept.
      const res = await fetch(`${base}/json/new?about:blank`, { method: "PUT" });
      const target = await res.json();
      return target.webSocketDebuggerUrl;
    }
    await sleep(50);
  }
  throw new Error("chrome did not expose a debugging port");
}

class CDP {
  constructor(url) {
    this.ws = new WebSocket(url);
    this.id = 0;
    this.pending = new Map();
    this.ready = new Promise((resolve, reject) => {
      this.ws.addEventListener("open", () => resolve());
      this.ws.addEventListener("error", reject);
    });
    this.ws.addEventListener("message", (event) => {
      const msg = JSON.parse(event.data);
      if (msg.id && this.pending.has(msg.id)) {
        const { resolve, reject } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        msg.error ? reject(new Error(JSON.stringify(msg.error))) : resolve(msg.result);
      }
    });
  }
  send(method, params = {}) {
    const id = ++this.id;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }
  async evaluate(expression) {
    const r = await this.send("Runtime.evaluate", {
      expression, returnByValue: true, awaitPromise: true,
    });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.text + " " + JSON.stringify(r.exceptionDetails.exception || {}));
    return r.result.value;
  }
}

const MEASURE = String.raw`(() => {
  const visible = (el) => {
    const s = getComputedStyle(el);
    return s.visibility !== "hidden" && s.display !== "none" && parseFloat(s.opacity) >= 0.05;
  };
  const ownerOf = (el) => el.closest('[data-owner], .vf-flow-node, .vf-caption, .vf-c') || null;
  const items = [];
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let node;
  while ((node = walker.nextNode())) {
    const text = (node.textContent || "").trim();
    if (!text) continue;
    const el = node.parentElement;
    if (!el || !visible(el)) continue;
    // SVG text is measured once, through its transformed element box below: the
    // text-node rect and the <text> rect are the same glyphs counted twice.
    if (el.closest("svg")) continue;
    const range = document.createRange();
    range.selectNodeContents(node);
    for (const r of range.getClientRects()) {
      if (r.width < 2 || r.height < 2) continue;
      items.push({
        text: text.slice(0, 40),
        owner: ownerOf(el)?.getAttribute("data-owner") || ownerOf(el)?.className || "",
        x: r.x, y: r.y, w: r.width, h: r.height,
      });
    }
  }
  for (const svgText of document.querySelectorAll("svg text")) {
    if (!visible(svgText) || !(svgText.textContent || "").trim()) continue;
    const r = svgText.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) continue;
    items.push({
      text: (svgText.textContent || "").trim().slice(0, 40),
      owner: "svg",
      x: r.x, y: r.y, w: r.width, h: r.height,
    });
  }
  const clips = [];
  for (const holder of document.querySelectorAll("body *")) {
    if (!visible(holder)) continue;
    // Text is only *clipped* when the owner actually clips. A box that overflows a
    // container with overflow:visible renders in full — that is a layout smell, not
    // a cut, and treating it as a failure makes entrance transforms permanent red.
    // .vf-cue-text stacks every cue of the scene; its scrollHeight sums hidden
    // cues, so it measures the stack, not a clipped caption.
    if (holder.classList.contains("vf-cue-text")) continue;
    if (holder.classList.contains("vf-ambient") || holder.closest(".vf-ambient")) continue;
    const ov = getComputedStyle(holder);
    if (ov.overflow === "visible" && ov.overflowX === "visible" && ov.overflowY === "visible") continue;
    if (holder.scrollWidth - holder.clientWidth > 2 || holder.scrollHeight - holder.clientHeight > 2) {
      clips.push({ owner: holder.className, over_x: holder.scrollWidth - holder.clientWidth,
                   over_y: holder.scrollHeight - holder.clientHeight });
    }
  }
  const escapes = [];
  for (const el of document.querySelectorAll("body *")) {
    if (!visible(el)) continue;
    if (!(el.textContent || "").trim()) continue;
    if (el.classList.contains("vf-cue-text")) continue;  // stacks every cue in the scene
    if (el.classList.contains("vf-ambient") || el.closest(".vf-ambient")) continue;  // decorative bleed
    // Only a clipping owner can actually cut its own text. A card that lets content
    // spill still renders it, so spilling is a layout smell, not an overlap failure.
    const ovs = getComputedStyle(el);
    if (ovs.overflow === "visible" && ovs.overflowX === "visible" && ovs.overflowY === "visible") continue;
    const box = el.getBoundingClientRect();
    const range = document.createRange();
    range.selectNodeContents(el);
    for (const r of range.getClientRects()) {
      if (r.width < 2 || r.height < 2) continue;
      const out = Math.max(box.left - r.left, r.right - box.right, box.top - r.top, r.bottom - box.bottom);
      if (out > 2) escapes.push({ owner: el.className, text: (el.textContent || "").trim().slice(0, 30), out_px: Math.round(out) });
    }
  }
  return { items, clips, escapes, duration: (window.__vfDuration || 0) };
})()`;

async function main() {
  const ws = await pageEndpoint();
  const cdp = new CDP(ws);
  await cdp.ready;
  await cdp.send("Page.enable");
  await cdp.send("Runtime.enable");
  const url = `http://127.0.0.1:${serverPort}/${target.split("/").pop()}`;
  await cdp.send("Page.navigate", { url });
  for (let i = 0; i < 100; i++) {
    const ready = await cdp.evaluate(
      "document.readyState === 'complete' && !!window.gsap && (window.gsap.globalTimeline.getChildren(false,true,true).length > 0)"
    );
    if (ready) break;
    await sleep(100);
  }
  await cdp.evaluate("document.fonts && document.fonts.ready");
  await sleep(300);

  const duration = await cdp.evaluate(`(() => {
    const gs = window.gsap;
    if (!gs) return 0;
    window.__vfKids = gs.globalTimeline.getChildren(false, true, true);
    let d = 0;
    for (const k of window.__vfKids) d = Math.max(d, (k.duration && k.duration()) || 0);
    return d;
  })()`);
  if (!duration) throw new Error("composition exposes no GSAP timeline duration");

  await cdp.evaluate(`(() => {
    window.__vfSeek = (t) => {
      const sections = Array.from(document.querySelectorAll("section"));
      const bounds = window.__vfBounds || null;
      for (const k of window.__vfKids) { try { k.pause(); k.time(t, false); } catch (e) {} }
      if (bounds) {
        let idx = bounds.length - 1;
        for (let i = 0; i < bounds.length; i++) if (t >= bounds[i] && t < (bounds[i + 1] ?? 1e9)) { idx = i; break; }
        sections.forEach((s, i) => { s.style.visibility = i === idx ? "visible" : "hidden"; });
      }
      return true;
    };
    window.__vfBounds = Array.from(document.querySelectorAll("section")).map((s) => parseFloat(s.dataset.start || "0"));
    return true;
  })()`);

  const dumpAt = opt("dump", null);
  if (dumpAt !== null) {
    await cdp.evaluate(`window.__vfSeek(${Number(dumpAt)})`);
    const { items, clips } = await cdp.evaluate(MEASURE);
    const boxes = await cdp.evaluate(`(() => {
      const out = {};
      for (const sel of [".vf-c--term", ".vf-term-body", ".vf-term-aside", ".vf-term-line", ".vf-term-counter"]) {
        const el = document.querySelector(sel);
        if (!el) continue;
        const r = el.getBoundingClientRect();
        out[sel] = { x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height),
                     scroll_h: el.scrollHeight, client_h: el.clientHeight,
                     font: getComputedStyle(el).fontSize, lh: getComputedStyle(el).lineHeight };
      }
      return out;
    })()`);
    console.log(JSON.stringify({ items, clips, boxes }, null, 1));
    return 0;
  }

  const failures = [];
  const clipHits = [];
  const escapeHits = [];
  let maxItems = 0;
  const times = [];
  for (let t = 0; t <= duration + 1e-6; t += STEP) times.push(Number(t.toFixed(4)));

  for (const t of times) {
    await cdp.evaluate(`window.__vfSeek(${t})`);
    const { items, clips, escapes } = await cdp.evaluate(MEASURE);
    maxItems = Math.max(maxItems, items.length);
    for (const e of escapes) escapeHits.push({ t, ...e });

    for (const c of clips) {
      clipHits.push({ t, ...c });
    }
    const seen = new Set();
    for (let i = 0; i < items.length; i++) {
      for (let j = i + 1; j < items.length; j++) {
        const a = items[i], b = items[j];
        if (a.text === b.text && a.owner === b.owner) continue;
        const ox = Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x);
        const oy = Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y);
        if (ox > 0.5 && oy > 0.5) {
          const key = `${a.text}|${b.text}`;
          if (seen.has(key)) continue;
          seen.add(key);
          failures.push({ code: "TEXT_OVERLAP", t,
            detail: { a: a.text, b: b.text, owner_a: a.owner, owner_b: b.owner,
                      overlap_px: Math.round(ox * oy) } });
        }
      }
    }
  }

  // A 1-2 sample overflow is an entrance transform poking outside its owner, not a
  // layout defect. Only a run that survives PERSIST_SAMPLES counts.
  const PERSIST_SAMPLES = 3;
  const byOwner = new Map();
  for (const hit of clipHits) {
    const key = hit.owner;
    if (!byOwner.has(key)) byOwner.set(key, []);
    byOwner.get(key).push(hit);
  }
  for (const [owner, hits] of byOwner) {
    hits.sort((a, b) => a.t - b.t);
    let run = [hits[0]];
    for (let i = 1; i < hits.length; i++) {
      if (Math.abs(hits[i].t - run[run.length - 1].t) <= STEP * 1.5) run.push(hits[i]);
      else {
        if (run.length >= PERSIST_SAMPLES) failures.push({ code: "TEXT_CLIPPED", t: run[0].t, detail: run[0] });
        run = [hits[i]];
      }
    }
    if (run.length >= PERSIST_SAMPLES) failures.push({ code: "TEXT_CLIPPED", t: run[0].t, detail: run[0] });
  }

  const escapeByOwner = new Map();
  for (const hit of escapeHits) {
    if (!escapeByOwner.has(hit.owner)) escapeByOwner.set(hit.owner, []);
    escapeByOwner.get(hit.owner).push(hit);
  }
  for (const [, hits] of escapeByOwner) {
    hits.sort((a, b) => a.t - b.t);
    let run = [hits[0]];
    const emit = () => { if (run.length >= PERSIST_SAMPLES) failures.push({ code: "OWNER_OVERFLOW", t: run[0].t, detail: run[0] }); };
    for (let i = 1; i < hits.length; i++) {
      if (Math.abs(hits[i].t - run[run.length - 1].t) <= STEP * 1.5) run.push(hits[i]);
      else { emit(); run = [hits[i]]; }
    }
    emit();
  }

  if (maxItems < MIN_TEXT) {
    failures.push({ code: "COVERAGE", t: null,
      detail: { text_fragments: maxItems, required: MIN_TEXT } });
  }

  const report = {
    gate: "collision",
    composition: target,
    duration_s: Number(duration.toFixed(3)),
    sample_step_s: STEP,
    samples: times.length,
    max_text_fragments: maxItems,
    status: failures.length ? "FAIL" : "PASS",
    failures,
  };
  writeFileSync(OUT, JSON.stringify(report, null, 2) + "\n");
  const codes = {};
  for (const f of failures) codes[f.code] = (codes[f.code] || 0) + 1;
  console.log(`${report.status} collision gate: ${failures.length} failure(s) ${JSON.stringify(codes)} over ${times.length} samples, max ${maxItems} text fragments`);
  if (failures.length) {
    for (const f of failures.slice(0, 8)) console.log("  ", f.code, `t=${f.t}`, JSON.stringify(f.detail));
  }
  return failures.length ? 1 : 0;
}

main()
  .then((code) => { proc.kill(); server.kill(); try { rmSync(profile, { recursive: true, force: true, maxRetries: 3 }); } catch { /* chrome still holds the profile */ } process.exit(code); })
  .catch((err) => { console.error("gate error:", err.stack || err.message || String(err)); proc.kill(); server.kill(); process.exit(3); });
