import { spawn } from "node:child_process";
import net from "node:net";
import { mkdtempSync, readFileSync, existsSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname, resolve } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";

const target = process.argv[2];
const at = Number(process.argv[3] || "0");
const compositionDir = dirname(resolve(target));
const chrome = [
  process.env.VF_CHROME,
  join(process.env.HOME, ".cache/hyperframes/chrome/chrome-headless-shell/mac_arm-152.0.7928.2/chrome-headless-shell-mac-arm64/chrome-headless-shell"),
].filter(Boolean).find((p) => existsSync(p));
const port = await new Promise((res, rej) => {
  const probe = net.createServer();
  probe.on("error", rej);
  probe.listen(0, "127.0.0.1", () => {
    const { port } = probe.address();
    probe.close(() => res(port));
  });
});
const server = spawn("python3", ["-m", "http.server", String(port), "--bind", "127.0.0.1", "--directory", compositionDir], { stdio: "ignore" });
for (let i = 0; i < 100; i++) {
  try {
    const r = await fetch(`http://127.0.0.1:${port}/index.html`, { method: "HEAD" });
    if (r.ok) break;
  } catch {}
  await sleep(50);
}
const profile = mkdtempSync(join(tmpdir(), "vf-geom-"));
const portFile = join(profile, "DevToolsActivePort");
const proc = spawn(chrome, ["--headless=new", "--disable-gpu", "--hide-scrollbars", "--mute-audio",
  "--remote-debugging-port=0", "--remote-allow-origins=*", `--user-data-dir=${profile}`,
  "--window-size=1920,1080", "about:blank"], { stdio: "ignore" });
let ws;
for (let i = 0; i < 200; i++) {
  if (existsSync(portFile)) {
    const [p] = readFileSync(portFile, "utf8").split("\n");
    const res = await fetch(`http://127.0.0.1:${p.trim()}/json/new?about:blank`, { method: "PUT" });
    ws = (await res.json()).webSocketDebuggerUrl;
    break;
  }
  await sleep(50);
}
const sock = new WebSocket(ws);
let id = 0;
const pending = new Map();
await new Promise((res) => sock.addEventListener("open", res));
sock.addEventListener("message", (e) => {
  const m = JSON.parse(e.data);
  if (m.id && pending.has(m.id)) {
    const { res, rej } = pending.get(m.id);
    pending.delete(m.id);
    m.error ? rej(new Error(JSON.stringify(m.error))) : res(m.result);
  }
});
const send = (method, params = {}) => new Promise((res, rej) => {
  const mid = ++id;
  pending.set(mid, { res, rej });
  sock.send(JSON.stringify({ id: mid, method, params }));
});
const evaluate = async (expression) => {
  const r = await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true });
  if (r.exceptionDetails) throw new Error(JSON.stringify(r.exceptionDetails));
  return r.result.value;
};
await send("Page.enable");
await send("Runtime.enable");
await send("Page.navigate", { url: `http://127.0.0.1:${port}/index.html` });
for (let i = 0; i < 100; i++) {
  if (await evaluate("document.readyState === 'complete' && !!window.gsap")) break;
  await sleep(100);
}
await evaluate("document.fonts && document.fonts.ready");
await sleep(300);
await evaluate(`(() => {
  window.__kids = window.gsap.globalTimeline.getChildren(false, true, true);
  window.__seek = (t) => {
    const sections = Array.from(document.querySelectorAll("section"));
    const bounds = Array.from(document.querySelectorAll("section")).map((s) => parseFloat(s.dataset.start || "0"));
    for (const k of window.__kids) { try { k.pause(); k.time(t, false); } catch (e) {} }
    let idx = bounds.length - 1;
    for (let i = 0; i < bounds.length; i++) if (t >= bounds[i] && t < (bounds[i + 1] ?? 1e9)) { idx = i; break; }
    sections.forEach((s, i) => { s.style.visibility = i === idx ? "visible" : "hidden"; });
    return true;
  };
  return true;
})()`);
await evaluate(`window.__seek(${at})`);
const out = await evaluate(`(() => {
  const rows = [];
  const sels = [".vf-ktext-lines", ".vf-ktext-line", ".vf-ktext-word", ".vf-term-window", ".vf-term-body",
                ".vf-term-line", ".vf-term-text", ".vf-term-counter", ".vf-term-counter-label", ".vf-c--term", ".vf-c--ktext"];
  for (const sel of sels) {
    document.querySelectorAll(sel).forEach((el, i) => {
      const r = el.getBoundingClientRect();
      const s = getComputedStyle(el);
      rows.push({ sel, i, text: (el.textContent || "").trim().slice(0, 44),
        x: +r.x.toFixed(2), y: +r.y.toFixed(2), w: +r.width.toFixed(2), h: +r.height.toFixed(2),
        font: s.fontSize, lh: s.lineHeight, height: s.height, scroll_h: el.scrollHeight, client_h: el.clientHeight,
        overflow: s.overflow, display: s.display, flex: s.flex, gap: s.gap, pad: s.padding });
    });
  }
  return rows;
})()`);
for (const r of out) {
  console.log(`${r.sel}[${r.i}] y=${r.y} h=${r.h} font=${r.font} lh=${r.lh} css_h=${r.height} scroll/client=${r.scroll_h}/${r.client_h} flex=${r.flex} gap=${r.gap} ${JSON.stringify(r.text)}`);
}
proc.kill();
server.kill();
try { rmSync(profile, { recursive: true, force: true, maxRetries: 3 }); } catch {}
process.exit(0);
