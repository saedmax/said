// Browser smoke test: serves this folder, starts a match, plays a few seconds.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { extname, join, normalize } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const ROOT = fileURLToPath(new URL('..', import.meta.url));
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.jpg': 'image/jpeg', '.png': 'image/png' };

function serve() {
  const server = createServer(async (req, res) => {
    const path = normalize(decodeURIComponent(new URL(req.url, 'http://x').pathname)).replace(/^([/\\])+/, '');
    if (path.includes('..')) { res.writeHead(403).end(); return; }
    try {
      const file = path || 'index.html';
      const body = await readFile(join(ROOT, file));
      res.writeHead(200, { 'content-type': TYPES[extname(file)] ?? 'application/octet-stream' }).end(body);
    } catch {
      res.writeHead(404).end();
    }
  });
  return new Promise((ok) => server.listen(0, () => ok(server)));
}

async function loadPlaywright() {
  try {
    return createRequire(import.meta.url)('playwright');
  } catch {
    const { execSync } = await import('node:child_process');
    const root = execSync('npm root -g').toString().trim();
    return createRequire(join(root, 'noop.js'))('playwright');
  }
}

test('game loads, starts a match and the player can move and kick', { timeout: 90000 }, async () => {
  const { chromium } = await loadPlaywright();
  const server = await serve();
  const url = `http://localhost:${server.address().port}/?q=low`;
  const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  try {
    const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
    await page.goto(url);
    await page.waitForFunction(() => window.__match && window.__match.humanTeam === -1, null, { timeout: 30000 });
    await page.click('#startBtn');
    await page.waitForFunction(() => window.__match.humanTeam === 0 && window.__match.phase === 'play', null, { timeout: 40000 });
    const before = await page.evaluate(() => window.__match.players[window.__match.controlledId].pos.slice());
    await page.keyboard.down('KeyD');
    await page.waitForTimeout(1200);
    await page.keyboard.down('Space');
    await page.waitForTimeout(300);
    await page.keyboard.up('Space');
    await page.keyboard.up('KeyD');
    await page.waitForTimeout(500);
    const st = await page.evaluate(() => ({
      pos: window.__match.players[window.__match.controlledId].pos,
      clock: window.__match.clock,
      kicks: window.__match.stats.kicks,
      score: document.getElementById('scoreA').textContent,
    }));
    assert.ok(st.pos[0] > before[0] + 1 || st.kicks > 0, `player did not move: ${before} -> ${st.pos}`);
    assert.ok(st.clock > 0.5);
    assert.equal(st.score, '0');
    await page.keyboard.press('Escape');
    assert.ok(await page.isVisible('#pause'));
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
    server.close();
  }
});
