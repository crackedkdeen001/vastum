// Quick health check: visits every route in the running app and saves a screenshot of each.
// Usage: node scripts/probe.js
const { launch, APP } = require('./lib');
const path = require('path');

(async () => {
  const browser = await launch();
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  for (const r of ['dashboard', 'log', 'recommendations', 'analytics', 'import', 'stock', 'history', 'sync']) {
    await page.goto(`${APP}/${r}`, { waitUntil: 'networkidle' });
    await page.waitForTimeout(800);
    await page.screenshot({ path: path.join(__dirname, '..', 'build', 'probe', `${r}.png`) });
    console.log(r, '→', (await page.innerText('main')).slice(0, 160).replace(/\s+/g, ' '));
  }
  console.log('page errors:', errors);
  await browser.close();
})();
