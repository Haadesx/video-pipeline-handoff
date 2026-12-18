// Photographs a page at given times. stdin: {page, times, out, width, lint}. stdout: JSON report.
// Speaks Chrome's own pipe protocol, so there is no npm dependency to break.
import { spawn } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const job = JSON.parse(readFileSync(0, 'utf8'));
const profile = mkdtempSync(join(tmpdir(), 'cam-'));
const chrome = spawn(job.chrome, ['--headless=new', '--hide-scrollbars', '--mute-audio', '--remote-debugging-pipe', '--no-first-run',
  '--disable-background-networking', '--force-webrtc-ip-handling-policy=disable_non_proxied_udp', '--host-resolver-rules=MAP * ~NOTFOUND', '--force-color-profile=srgb', '--window-size=1080,1920',
  `--user-data-dir=${profile}`, 'about:blank'], { stdio: ['ignore', 'ignore', 'ignore', 'pipe', 'pipe'] });
chrome.on('error', e => { console.log(JSON.stringify({ problems: [`no browser: ${e.message}`], lint: {}, sfx: [] })); process.exit(1); });
const waiting = new Map();
let n = 0, buffer = '', session;
const crashed = [];
chrome.stdio[4].setEncoding('utf8').on('data', chunk => {
  buffer += chunk;
  for (let end; (end = buffer.indexOf('\0')) >= 0; buffer = buffer.slice(end + 1)) {
    const msg = JSON.parse(buffer.slice(0, end));
    if (msg.method === 'Runtime.exceptionThrown') crashed.push(msg.params.exceptionDetails.exception?.description || msg.params.exceptionDetails.text);
    const p = waiting.get(msg.id);
    if (p) { waiting.delete(msg.id); msg.error ? p.reject(Error(msg.error.message)) : p.resolve(msg.result); }
  }
});
chrome.on('exit', () => { for (const p of waiting.values()) p.reject(Error('browser closed early')); });
const send = (method, params = {}) => new Promise((resolve, reject) => {
  const id = ++n;
  waiting.set(id, { resolve, reject });
  chrome.stdio[3].write(JSON.stringify({ id, method, params, sessionId: session }) + '\0');
});
const run = async expression => {
  const r = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
  if (r.exceptionDetails) throw Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
  return r.result.value;
};
const bail = setTimeout(() => chrome.kill('SIGKILL'), (job.deadline || 900) * 1000);
let code = 0;
try {
  const { targetId } = await send('Target.createTarget', { url: 'about:blank' });
  const attached = await send('Target.attachToTarget', { targetId, flatten: true });
  session = attached.sessionId;
  await send('Page.enable');
  await send('Runtime.enable');
  const scale = (job.width || 1080) / 1080;
  await send('Emulation.setDeviceMetricsOverride', { width: 1080, height: 1920, deviceScaleFactor: scale, mobile: false });
  const { frameTree } = await send('Page.getFrameTree');
  await send('Page.setDocumentContent', { frameId: frameTree.frame.id, html: readFileSync(job.page, 'utf8') });
  const ready = await run(`(async () => { await Promise.all([...document.fonts].map(f => f.load())); await document.fonts.ready; return typeof window.seek; })()`);
  if (ready !== 'function') throw Error('the page did not start: ' + (crashed[0] || 'unknown'));
  const lint = {}, parts = [];
  // walk to the first picture the way a full playback would, so every browser shows the same film
  await run(`(() => { for (let t = 0; t < ${job.times[0] || 0}; t += 1 / 30) seek(t); })()`);
  for (const [i, t] of job.times.entries()) {
    await run(`seek(${t})`);
    if (job.lint) for (const problem of await run('lint()')) (lint[problem] ||= []).push(+t.toFixed(2));
    if (job.parts) parts.push(await run('parts()'));
    const shot = await send('Page.captureScreenshot', job.png ? { format: 'png', optimizeForSpeed: true } : { format: 'jpeg', quality: 96 });
    writeFileSync(join(job.out, `${String((job.first || 0) + i).padStart(5, '0')}.${job.png ? 'png' : 'jpg'}`), Buffer.from(shot.data, 'base64'));
  }
  console.log(JSON.stringify({ total: await run('total'), problems: [...new Set([...await run('PROBLEMS'), ...crashed])], lint, sfx: await run('SFX'), boxes: await run('boxes()'), parts }));
  await send('Browser.close').catch(() => {});
} catch (e) {
  console.log(JSON.stringify({ problems: [...crashed, e.message], lint: {}, sfx: [] }));
  code = 1;
} finally {
  clearTimeout(bail);
  chrome.kill();
  rmSync(profile, { recursive: true, force: true, maxRetries: 5 });
}
process.exit(code);
