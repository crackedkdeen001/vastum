// Records each app flow as its own clip from the REAL running app (default http://localhost:5173).
// Needs the frontend dev server running with VITE_DEMO_MODE=true (frontend/.env.local).
// Usage: node scripts/record-app.js [clipName ...]   (no args = all clips)
//
// Each clip writes build/clips/<name>.webm plus build/clips/<name>.json with the
// number of seconds to trim from the start (Playwright records the blank page before load).
const fs = require('fs');
const path = require('path');
const { APP, BUILD, launch, recordingContext, clickEl, hoverEl, finish } = require('./lib');

const SLOW_MO = 200;

async function startClip(browser, name, route) {
  const { context, dir } = await recordingContext(browser, name);
  const t0 = Date.now();
  const page = await context.newPage();
  await page.goto(`${APP}${route}`, { waitUntil: 'networkidle' });
  await page.evaluate(() => document.fonts.ready);
  await page.waitForTimeout(300);
  await page.mouse.move(760, 400);
  const trim = (Date.now() - t0) / 1000 + 0.15;
  return { context, dir, page, trim };
}

async function endClip({ context, dir, page, trim }, name) {
  await finish(context, page, dir, name);
  fs.writeFileSync(path.join(BUILD, 'clips', `${name}.json`), JSON.stringify({ trim }));
}

// Smooth wheel scroll inside the page.
async function scrollBy(page, dy, steps = 12) {
  for (let i = 0; i < steps; i++) {
    await page.mouse.wheel(0, dy / steps);
    await page.waitForTimeout(60);
  }
}

// Select an option in a native <select>: move the cursor there, click, then pick by label.
// (Headless Chromium doesn't paint native dropdown popups, so the value just changes.)
async function pick(page, select, label) {
  await hoverEl(page, select);
  await page.waitForTimeout(250);
  await page.mouse.down(); await page.mouse.up();
  await page.keyboard.press('Escape');
  await select.selectOption({ label });
  await page.waitForTimeout(400);
}

const CLIPS = {
  // Scene 4 — log a waste event (the offline queue isn't implemented, so this is shown online).
  async log(browser) {
    const c = await startClip(browser, 'log', '/log');
    const { page } = c;
    await page.waitForTimeout(600);
    await clickEl(page, page.getByRole('button', { name: 'Waste', exact: true }));
    await page.waitForTimeout(700);
    const selects = page.locator('form select');
    await pick(page, selects.nth(0), 'Ceftriaxone 1g Injection (vials)');
    const qty = page.locator('input[name="quantity"]');
    await clickEl(page, qty);
    await qty.pressSequentially('12', { delay: 160 });
    await page.waitForTimeout(300);
    await pick(page, page.locator('select[name="department_id"]'), 'ICU');
    await pick(page, page.locator('select[name="waste_reason"]'), 'Expired');
    const note = page.locator('textarea[name="note"]');
    await clickEl(page, note);
    await note.pressSequentially('Found expired on ICU shelf', { delay: 45 });
    await page.waitForTimeout(400);
    await clickEl(page, page.getByRole('button', { name: 'Log Waste' }));
    await page.getByText('Event logged successfully.').waitFor();
    await page.waitForTimeout(2200);
    await endClip(c, 'log');
  },

  // Scene 5 — dashboard: KPI vitals, waste breakdown (by department), spend vs waste trend.
  async dashboard(browser) {
    const c = await startClip(browser, 'dashboard', '/dashboard');
    const { page } = c;
    await page.waitForTimeout(1200);
    await hoverEl(page, page.getByText('Waste value · M1', { exact: false }).first());
    await page.waitForTimeout(1500);
    await hoverEl(page, page.getByText('Expiry loss · M3', { exact: false }).first());
    await page.waitForTimeout(1200);
    await scrollBy(page, 380, 20);
    await page.waitForTimeout(900);
    await clickEl(page, page.getByRole('button', { name: 'By department' }));
    await page.waitForTimeout(2000);
    // hover the trend line to surface a tooltip
    const chart = page.locator('.recharts-wrapper').nth(1);
    const box = await chart.boundingBox();
    await page.mouse.move(box.x + box.width * 0.55, box.y + box.height * 0.45, { steps: 10 });
    await page.waitForTimeout(1600);
    await scrollBy(page, 300, 15);
    await page.waitForTimeout(1500);
    await endClip(c, 'dashboard');
  },

  // Scene 6 (reduced) — rule-based recommendations: below reorder + expiring within 30 days.
  async recommendations(browser) {
    const c = await startClip(browser, 'recommendations', '/recommendations');
    const { page } = c;
    await page.waitForTimeout(1200);
    await scrollBy(page, 420, 22);
    await page.waitForTimeout(700);
    const cef = page.locator('li', { hasText: 'Ceftriaxone 1g Injection' });
    await hoverEl(page, cef);
    await cef.evaluate(el => { el.style.transition = 'box-shadow .3s'; el.style.boxShadow = '0 0 0 2px #0F766E'; });
    await page.waitForTimeout(2600);
    await endClip(c, 'recommendations');
  },

  // Analytics — pandemic phase comparison.
  async analytics(browser) {
    const c = await startClip(browser, 'analytics', '/analytics');
    const { page } = c;
    await page.waitForTimeout(1500);
    await scrollBy(page, 330, 20);
    await page.waitForTimeout(800);
    const bars = page.locator('.recharts-wrapper').first();
    const box = await bars.boundingBox();
    await page.mouse.move(box.x + box.width * 0.37, box.y + box.height * 0.5, { steps: 10 });
    await page.waitForTimeout(1800);
    await scrollBy(page, 350, 20);
    await page.waitForTimeout(1500);
    await endClip(c, 'analytics');
  },

  // Scene 7 — import: upload → map → preview → commit.
  async import(browser) {
    const c = await startClip(browser, 'import', '/import');
    const { page } = c;
    await page.waitForTimeout(700);
    const drop = page.getByText('Drop file here or click to browse');
    await hoverEl(page, drop);
    await page.waitForTimeout(400);
    await page.locator('input[type="file"]').setInputFiles(path.join(__dirname, '..', 'assets', 'inventory_import.csv'));
    await page.getByText('Map columns', { exact: true }).waitFor();
    await page.waitForTimeout(1500);
    await scrollBy(page, 260, 14);
    await page.waitForTimeout(600);
    await clickEl(page, page.getByRole('button', { name: /Preview import/ }));
    await page.getByText('Preview results').waitFor();
    await page.waitForTimeout(500);
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'smooth' }));
    await page.waitForTimeout(1600);
    await clickEl(page, page.getByRole('button', { name: /^Import \d+ row/ }));
    await page.getByText('Import complete').waitFor();
    await page.waitForTimeout(2000);
    await endClip(c, 'import');
  },
};

(async () => {
  const names = process.argv.slice(2).length ? process.argv.slice(2) : Object.keys(CLIPS);
  const browser = await launch({ slowMo: SLOW_MO });
  for (const n of names) {
    console.log('recording', n);
    await CLIPS[n](browser);
  }
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
