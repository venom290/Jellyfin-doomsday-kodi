// Regenerates the README screenshots and demo GIF from the dev server (dev/up.sh).
// Usage: node scripts/capture.mjs <outdir>   (needs chromium on PATH)
// GIF: ffmpeg -framerate 28 -i <outdir>/frames/%05d.jpg -vf "setpts=0.7*PTS,fps=10,scale=720:-1:flags=lanczos,
//      split[a][b];[a]palettegen=max_colors=96:stats_mode=diff[p];[b][p]paletteuse=dither=none:diff_mode=rectangle" demo.gif
// Drives headless Chromium over CDP: signs in, takes screenshots, records a scroll.
import { spawn } from 'node:child_process';
import { writeFileSync, mkdirSync } from 'node:fs';

const out = process.argv[2];
mkdirSync(out + '/frames', { recursive: true });
const BASE = process.env.DOOMSDAY_URL ?? 'http://localhost:8097';
const auth = await (await fetch(BASE + '/Users/AuthenticateByName', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json', Authorization: 'MediaBrowser Client="capture", Device="capture", DeviceId="capture", Version="1"' },
  body: JSON.stringify({ Username: 'dev', Pw: 'dev' }),
})).json();
const [token, userId] = [auth.AccessToken, auth.User.Id];
const port = 9333;
const chrome = spawn('chromium', ['--headless=new', `--remote-debugging-port=${port}`, '--hide-scrollbars', '--user-data-dir=' + out + '/profile', 'about:blank'], { stdio: 'ignore' });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
await sleep(1500);
const targets = await (await fetch(`http://127.0.0.1:${port}/json`)).json();
const ws = new WebSocket(targets.find((t) => t.type === 'page').webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener('open', r));
let id = 0;
const pending = new Map();
const listeners = [];
ws.addEventListener('message', (e) => {
  const m = JSON.parse(e.data);
  if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
  else listeners.forEach((l) => l(m));
});
const send = (method, params = {}) => new Promise((r) => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); }).then((m) => { if (m.error) throw new Error(method + ': ' + m.error.message); return m.result; });
const evalJs = async (expr) => (await send('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true })).result.value;

async function size(w, h, scale = 2) { await send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: scale, mobile: w < 600 }); }
async function shot(name, opts = {}) { const r = await send('Page.captureScreenshot', { format: 'png', ...opts }); writeFileSync(`${out}/${name}.png`, Buffer.from(r.data, 'base64')); console.log('wrote', name); }
async function load() { await send('Page.navigate', { url: BASE + '/Doomsday/' }); await sleep(6000); }

await send('Page.enable');
await send('Page.navigate', { url: BASE + '/Doomsday/' });
await sleep(1000);
await evalJs(`localStorage.setItem('doomsday_session', JSON.stringify({token:'${token}',userId:'${userId}',userName:'dev',source:'saved'}))`);

// Desktop hero
await size(1440, 900);
await load();
await shot('hero');
// A chapter further down
await evalJs(`(document.querySelectorAll('.chapter, section')[3]||document.body).scrollIntoView(); window.scrollBy(0,-40)`);
await sleep(1500);
await shot('chapter');
// Finale
await evalJs(`window.scrollTo(0, document.body.scrollHeight)`);
await sleep(1500);
await shot('finale');
// Inside Jellyfin: the header button and the in-app page (Plugin Pages + File Transformation)
await size(1440, 900);
await send('Page.navigate', { url: BASE + '/web/#/login' });
await sleep(5000);
await evalJs(`(async () => {
  const manual = [...document.querySelectorAll('button')].find((b) => /manual/i.test(b.textContent));
  if (manual) { manual.click(); await new Promise((r) => setTimeout(r, 800)); }
  const set = (sel, v) => { const el = document.querySelector(sel); el.value = v; el.dispatchEvent(new Event('input', { bubbles: true })); };
  set('#txtManualName', 'dev'); set('#txtManualPassword', 'dev');
  document.querySelector('.manualLoginForm button[type=submit]').click();
})()`);
await sleep(5000);
await send('Page.navigate', { url: BASE + '/web/#/userpluginsettings.html?pageUrl=/Doomsday/embed' });
await sleep(9000);
await shot('inapp');
// Mobile
await size(390, 844, 3);
await load();
await shot('mobile');

// Scroll video at 1x, 1280x720
await size(1280, 720, 1);
await load();
let n = 0;
listeners.push(async (m) => {
  if (m.method === 'Page.screencastFrame') {
    writeFileSync(`${out}/frames/${String(n++).padStart(5, '0')}.jpg`, Buffer.from(m.params.data, 'base64'));
    send('Page.screencastFrameAck', { sessionId: m.params.sessionId });
  }
});
await send('Page.startScreencast', { format: 'jpeg', quality: 85, everyNthFrame: 1 });
await sleep(1500);
const total = await evalJs('document.documentElement.scrollHeight - innerHeight');
const steps = 240;
for (let i = 0; i <= steps; i++) {
  const t = i / steps; const e = t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
  await evalJs(`window.scrollTo(0, ${Math.round(e * total)})`);
  await sleep(1000 / 30);
}
await sleep(1500);
await send('Page.stopScreencast');
console.log('frames', n);
ws.close();
chrome.kill();
process.exit(0);
