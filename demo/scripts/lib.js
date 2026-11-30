// Shared helpers for the Vastum demo recorder.
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
const os = require('os');

const APP = process.env.VASTUM_URL || 'http://localhost:5173';
const ROOT = path.join(__dirname, '..');
const BUILD = path.join(ROOT, 'build');
const SIZE = { width: 1280, height: 720 };

// Playwright's bundled Chromium may not match the installed package version;
// fall back to any Chromium already in the local ms-playwright cache.
function findChromium() {
  if (process.env.CHROMIUM_PATH) return process.env.CHROMIUM_PATH;
  const cache = path.join(os.homedir(), 'AppData', 'Local', 'ms-playwright');
  if (!fs.existsSync(cache)) return undefined;
  const dirs = fs.readdirSync(cache).filter(d => /^chromium-\d+$/.test(d)).sort().reverse();
  for (const d of dirs) {
    const exe = path.join(cache, d, 'chrome-win64', 'chrome.exe');
    if (fs.existsSync(exe)) return exe;
  }
  return undefined;
}

async function launch(opts = {}) {
  return chromium.launch({ headless: true, executablePath: findChromium(), ...opts });
}

// Cursor + click ripple overlay, injected into every page so viewers see where clicks land.
const CURSOR_JS = `
(() => {
  if (window.__vastumCursor) return; window.__vastumCursor = true;
  const install = () => {
    const c = document.createElement('div');
    c.id = '__cursor';
    c.style.cssText = 'position:fixed;left:0;top:0;width:22px;height:22px;z-index:2147483647;pointer-events:none;transform:translate(640px,360px);transition:transform 0.45s cubic-bezier(.4,0,.2,1)';
    c.innerHTML = '<svg width="22" height="22" viewBox="0 0 24 24"><path d="M4 2 L4 20 L9 15.5 L12.5 22 L15.5 20.5 L12 14 L19 14 Z" fill="#0B1215" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/></svg>';
    document.documentElement.appendChild(c);
    const move = (x, y) => { c.style.transform = 'translate(' + (x - 4) + 'px,' + (y - 2) + 'px)'; };
    window.__moveCursor = move;
    document.addEventListener('mousemove', e => move(e.clientX, e.clientY), true);
    document.addEventListener('mousedown', e => {
      const r = document.createElement('div');
      r.style.cssText = 'position:fixed;z-index:2147483646;pointer-events:none;border-radius:50%;border:3px solid #0F766E;background:rgba(45,212,191,0.25);width:14px;height:14px;left:' + (e.clientX - 7) + 'px;top:' + (e.clientY - 7) + 'px;transition:all 0.5s ease-out;opacity:1';
      document.documentElement.appendChild(r);
      requestAnimationFrame(() => { r.style.width = r.style.height = '46px'; r.style.left = (e.clientX - 23) + 'px'; r.style.top = (e.clientY - 23) + 'px'; r.style.opacity = '0'; });
      setTimeout(() => r.remove(), 600);
    }, true);
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', install); else install();
})();
`;

// "Demo data" pill, top-right, for screens where the app itself doesn't show the footer.
const DEMO_BADGE_JS = `
(() => {
  const add = () => {
    if (document.getElementById('__demobadge')) return;
    const b = document.createElement('div');
    b.id = '__demobadge';
    b.textContent = 'Demo data · synthetic, not real-world evidence.';
    // Sits in the empty part of the sidebar so it never covers app content.
    b.style.cssText = 'position:fixed;left:16px;top:520px;width:208px;box-sizing:border-box;z-index:2147483645;pointer-events:none;font:500 10.5px/1.45 "JetBrains Mono",ui-monospace,monospace;letter-spacing:.03em;color:#0F766E;background:rgba(15,118,110,0.07);border:1px solid rgba(15,118,110,0.35);padding:8px 10px;border-radius:12px';
    document.documentElement.appendChild(b);
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', add); else add();
})();
`;

// New recording context: 1280x720, records video into build/raw/<name>.
async function recordingContext(browser, name) {
  const dir = path.join(BUILD, 'raw', name);
  fs.rmSync(dir, { recursive: true, force: true });
  const context = await browser.newContext({
    viewport: SIZE,
    recordVideo: { dir, size: SIZE },
  });
  await context.addInitScript(CURSOR_JS);
  await context.addInitScript(DEMO_BADGE_JS);
  return { context, dir };
}

// Move the mouse smoothly to an element's centre, then click it.
async function clickEl(page, locator, { pause = 350 } = {}) {
  await locator.scrollIntoViewIfNeeded();
  const box = await locator.boundingBox();
  const x = box.x + box.width / 2, y = box.y + box.height / 2;
  await page.mouse.move(x, y, { steps: 8 });
  await page.waitForTimeout(pause);
  await locator.click();
}

async function hoverEl(page, locator) {
  const box = await locator.boundingBox();
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2, { steps: 8 });
}

// Close a recording context and move its video to build/clips/<name>.webm.
async function finish(context, page, dir, name) {
  const video = page.video();
  await context.close();
  const src = await video.path();
  const out = path.join(BUILD, 'clips', `${name}.webm`);
  fs.mkdirSync(path.dirname(out), { recursive: true });
  fs.copyFileSync(src, out);
  fs.rmSync(dir, { recursive: true, force: true });
  console.log('saved', out);
  return out;
}

module.exports = { APP, ROOT, BUILD, SIZE, launch, recordingContext, clickEl, hoverEl, finish };
