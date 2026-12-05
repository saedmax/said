// Studio QA: plays every game headlessly and checks errors, scoring and restart.
import { chromium } from 'playwright';
import { readdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const dir = join(dirname(fileURLToPath(import.meta.url)), 'games');
const games = readdirSync(dir).filter(f => f.endsWith('.html'));
const sizes = [{ width: 360, height: 640 }, { width: 1280, height: 800 }];
const browser = await chromium.launch();
let failed = 0;

for (const g of games) {
  for (const viewport of sizes) {
    const page = await browser.newPage({ viewport });
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    page.on('console', m => { if (m.type() === 'error' && !/fonts|ERR_FAILED/.test(m.text())) errors.push(m.text()); });
    await page.route(/fonts\.(googleapis|gstatic)/, r => r.abort());
    await page.goto('file://' + join(dir, g));
    await page.click('#go');
    const t0 = await page.evaluate(() => window.__game.t);
    // play: wiggle / tap for a few seconds
    for (let i = 0; i < 20; i++) {
      await page.mouse.move(viewport.width * (i % 2 ? .3 : .7), viewport.height * .8);
      if (g.includes('orbit') && i % 4 === 0) await page.mouse.down(), await page.mouse.up();
      await page.waitForTimeout(100);
    }
    const t1 = await page.evaluate(() => window.__game.t);
    await page.evaluate(() => { const s = window.__game; s.lives = 0; s.objs && s.objs.push({ a: s.a, ring: s.ring, k: 'bad', life: 5 }); });
    await page.waitForSelector('#ov:not([hidden])', { timeout: 3000 });
    await page.click('#go');
    const running = await page.evaluate(() => window.__game.run);
    const width = await page.evaluate(() => document.documentElement.scrollWidth);
    const ok = !errors.length && t1 > t0 && running && width <= viewport.width;
    if (!ok) failed++;
    console.log(`${ok ? 'PASS' : 'FAIL'} ${g} @${viewport.width} time=${(t1 - t0).toFixed(2)} restart=${running} ${errors.join(' | ')}`);
    await page.close();
  }
}
await browser.close();
process.exit(failed ? 1 : 0);
