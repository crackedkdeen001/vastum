// Records title cards + caption PNGs, then stitches everything into demo/vastum-demo.mp4.
// Run after record-app.js.  Usage: node scripts/build-video.js [--skip-cards]
const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');
const ffmpeg = require('ffmpeg-static');
const { ROOT, BUILD, SIZE, launch } = require('./lib');

const CARDS_URL = 'file:///' + path.join(ROOT, 'cards', 'cards.html').replace(/\\/g, '/');
const OUT = path.join(ROOT, 'vastum-demo.mp4');
const XF = 0.3; // crossfade seconds

// Timeline. type card: recorded from cards.html. type clip: from build/clips (max = cap length).
const SEGMENTS = [
  { type: 'card', id: 'hook', dur: 8 },
  { type: 'card', id: 'problem1', dur: 2.8 },
  { type: 'card', id: 'problem2', dur: 2.8 },
  { type: 'card', id: 'problem3', dur: 2.8 },
  { type: 'card', id: 'problem4', dur: 2.8 },
  { type: 'card', id: 'intro', dur: 5.5 },
  { type: 'clip', id: 'log', max: 16.3, captions: [['Pick item, quantity, ward and reason.', 0.8, 9.5], ['A waste event, logged in seconds.', 9.8, 16]] },
  { type: 'clip', id: 'dashboard', max: 19, captions: [['Every log becomes naira, by reason, ward and month.', 0.8, 18.7]] },
  { type: 'clip', id: 'recommendations', max: 10.2, captions: [['Flags low stock and items expiring within 30 days.', 0.8, 10]] },
  { type: 'clip', id: 'analytics', max: 11, captions: [['Compare waste across four pandemic phases.', 0.8, 10.8]] },
  { type: 'clip', id: 'import', max: 15.2, captions: [['Bring your existing records.', 0.8, 15]] },
  { type: 'card', id: 'impact', dur: 8 },
  { type: 'card', id: 'close', dur: 7.5 },
];

const ff = args => execFileSync(ffmpeg, ['-y', '-loglevel', 'error', ...args], { stdio: 'inherit' });

async function recordCards(browser) {
  for (const s of SEGMENTS.filter(s => s.type === 'card')) {
    const dir = path.join(BUILD, 'raw', s.id);
    fs.rmSync(dir, { recursive: true, force: true });
    const ctx = await browser.newContext({ viewport: SIZE, recordVideo: { dir, size: SIZE } });
    const t0 = Date.now();
    const page = await ctx.newPage();
    await page.goto(`${CARDS_URL}?card=${s.id}`);
    await page.waitForFunction(() => window.__ready);
    const trim = (Date.now() - t0) / 1000 + 0.05;
    await page.waitForTimeout(s.dur * 1000 + 400);
    const v = page.video();
    await ctx.close();
    fs.mkdirSync(path.join(BUILD, 'clips'), { recursive: true });
    fs.copyFileSync(await v.path(), path.join(BUILD, 'clips', `card-${s.id}.webm`));
    fs.writeFileSync(path.join(BUILD, 'clips', `card-${s.id}.json`), JSON.stringify({ trim }));
    console.log('card', s.id);
  }
}

async function renderCaptions(browser) {
  const page = await browser.newPage({ viewport: SIZE });
  fs.mkdirSync(path.join(BUILD, 'captions'), { recursive: true });
  for (const s of SEGMENTS.filter(s => s.captions)) {
    for (const [i, [text]] of s.captions.entries()) {
      await page.goto(`${CARDS_URL}?caption=${encodeURIComponent(text)}`);
      await page.waitForFunction(() => window.__ready);
      await page.screenshot({ path: path.join(BUILD, 'captions', `${s.id}-${i}.png`), omitBackground: true });
    }
  }
  await page.close();
}

// Normalise each segment to a high-quality 1280x720/30fps intermediate, captions burned in.
function buildSegments() {
  const seg = path.join(BUILD, 'seg');
  fs.mkdirSync(seg, { recursive: true });
  return SEGMENTS.map((s, n) => {
    const name = s.type === 'card' ? `card-${s.id}` : s.id;
    const { trim } = JSON.parse(fs.readFileSync(path.join(BUILD, 'clips', `${name}.json`)));
    const dur = s.type === 'card' ? s.dur : s.max;
    const out = path.join(seg, `${String(n).padStart(2, '0')}-${s.id}.mp4`);
    const args = ['-ss', String(trim), '-t', String(dur), '-i', path.join(BUILD, 'clips', `${name}.webm`)];
    let filter = '[0:v]fps=30,scale=1280:720,setsar=1,format=yuv420p[v0]';
    (s.captions || []).forEach(([, a, b], i) => {
      args.push('-loop', '1', '-t', String(dur), '-i', path.join(BUILD, 'captions', `${s.id}-${i}.png`));
      filter += `;[${i + 1}:v]format=rgba,fade=in:st=${a}:d=0.3:alpha=1,fade=out:st=${b - 0.3}:d=0.3:alpha=1[c${i}]`;
      filter += `;[v${i}][c${i}]overlay=0:0:shortest=1,format=yuv420p[v${i + 1}]`;
    });
    const last = `[v${(s.captions || []).length}]`;
    ff([...args, '-filter_complex', filter, '-map', last, '-c:v', 'libx264', '-crf', '16', '-preset', 'fast', '-r', '30', '-an', out]);
    s.realDur = dur;
    return out;
  });
}

function stitch(files) {
  const inputs = files.flatMap(f => ['-i', f]);
  let filter = '', prev = '[0:v]', offset = 0;
  for (let i = 1; i < files.length; i++) {
    offset += SEGMENTS[i - 1].realDur - XF;
    const o = i === files.length - 1 ? '[vout]' : `[x${i}]`;
    filter += `${prev}[${i}:v]xfade=transition=fade:duration=${XF}:offset=${offset.toFixed(3)}${o};`;
    prev = o;
  }
  const total = SEGMENTS.reduce((t, s) => t + s.realDur, 0) - XF * (files.length - 1);
  const master = path.join(BUILD, 'master.mp4');
  ff([...inputs, '-filter_complex', filter.replace(/;$/, ''), '-map', '[vout]', '-c:v', 'libx264', '-crf', '14', '-preset', 'fast', '-r', '30', '-pix_fmt', 'yuv420p', master]);
  return { master, total };
}

function encode(master, total, kbps) {
  const passlog = path.join(BUILD, 'pass');
  const common = ['-i', master, '-c:v', 'libx264', '-preset', 'slow', '-b:v', `${kbps}k`, '-maxrate', `${Math.round(kbps * 1.5)}k`, '-bufsize', `${kbps * 2}k`, '-r', '30', '-pix_fmt', 'yuv420p', '-passlogfile', passlog];
  ff([...common, '-pass', '1', '-an', '-f', 'mp4', process.platform === 'win32' ? 'NUL' : '/dev/null']);
  ff([...common, '-pass', '2', '-an', '-movflags', '+faststart', OUT]);
  const mb = fs.statSync(OUT).size / 1024 / 1024;
  console.log(`vastum-demo.mp4: ${total.toFixed(1)}s, ${mb.toFixed(2)} MB at ${kbps} kbps`);
  return mb;
}

(async () => {
  const browser = await launch();
  if (!process.argv.includes('--skip-cards')) await recordCards(browser);
  await renderCaptions(browser);
  await browser.close();
  const files = buildSegments();
  const { master, total } = stitch(files);
  // Budget: 9.5 MB total → bitrate; re-encode lower if it still lands over 10 MB.
  let kbps = Math.min(800, Math.floor((9.5 * 8 * 1024) / total));
  while (encode(master, total, kbps) >= 10) kbps = Math.floor(kbps * 0.85);
})().catch(e => { console.error(e); process.exit(1); });
