// Tests for the Handwriting Replay tool. Run with: npm test
import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { extname, join, normalize } from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";
import { rgbToHsv, findMarker, toStrokes, fitPoints, bounds, smooth } from "../handwriting/tracker.js";
import { parseGuess } from "../handwriting/guess.js";

const { chromium } = createRequire(import.meta.url)("playwright");
const root = fileURLToPath(new URL("..", import.meta.url));
const types = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css" };

let server;
let browser;
let baseURL;

before(async () => {
  server = createServer(async (req, res) => {
    const file = join(root, normalize(new URL(req.url, "http://x").pathname));
    try {
      const body = await readFile(file);
      res.writeHead(200, { "content-type": types[extname(file)] || "application/octet-stream" });
      res.end(body);
    } catch {
      res.writeHead(404).end();
    }
  });
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  baseURL = `http://127.0.0.1:${server.address().port}/handwriting/index.html`;
  browser = await chromium.launch();
});

after(async () => {
  await browser?.close();
  server?.close();
});

// ---------- unit ----------
test("rgbToHsv maps pure blue to hue 240", () => {
  const { h, s, v } = rgbToHsv(0, 0, 255);
  assert.equal(h, 240);
  assert.equal(s, 1);
  assert.equal(v, 1);
});

test("findMarker returns centroid of matching block", () => {
  const w = 20;
  const h = 10;
  const data = new Uint8ClampedArray(w * h * 4).fill(255); // white frame
  for (let y = 2; y < 6; y += 1) {
    for (let x = 10; x < 14; x += 1) {
      const i = (y * w + x) * 4;
      data.set([20, 60, 230, 255], i);
    }
  }
  const hit = findMarker(data, w, h, rgbToHsv(20, 60, 230), 15, 4);
  assert.ok(hit);
  assert.equal(hit.size, 16);
  assert.ok(Math.abs(hit.x - 11.5 / 20) < 1e-9);
  assert.ok(Math.abs(hit.y - 3.5 / 10) < 1e-9);
});

test("findMarker returns null when target absent", () => {
  const data = new Uint8ClampedArray(10 * 10 * 4).fill(255);
  assert.equal(findMarker(data, 10, 10, rgbToHsv(0, 0, 255), 20, 1), null);
});

test("toStrokes splits on gap flags", () => {
  const pts = [{ gap: true }, {}, {}, { gap: true }, {}].map((p, i) => ({ ...p, x: i, y: i, t: i }));
  assert.deepEqual(toStrokes(pts).map((s) => s.length), [3, 2]);
});

test("fitPoints keeps aspect and mirrors with flipX", () => {
  const pts = [{ x: 0, y: 0 }, { x: 2, y: 1 }];
  const out = fitPoints(pts, bounds(pts), 200, 100, 0, true, false);
  assert.deepEqual(out.map((p) => [p.x, p.y]), [[200, 0], [0, 100]]);
});

test("smooth moves part way without mutating input", () => {
  const prev = { x: 0, y: 0 };
  const out = smooth(prev, { x: 10, y: 10 }, 0.5);
  assert.deepEqual([out.x, out.y], [5, 5]);
  assert.deepEqual(prev, { x: 0, y: 0 });
});

test("parseGuess reads JSON and tolerates plain text", () => {
  assert.equal(parseGuess('Sure: {"guess":"hello","alternatives":["hallo"],"confidence":0.8}').guess, "hello");
  assert.equal(parseGuess("just text").guess, "just text");
});

// ---------- e2e ----------
async function openApp() {
  const page = await browser.newPage({ viewport: { width: 1000, height: 900 } });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  await page.goto(baseURL);
  return { page, errors };
}

async function drawWord(page) {
  const box = await page.locator("#overlay").boundingBox();
  await page.mouse.move(box.x + 40, box.y + 120);
  await page.mouse.down();
  for (let i = 0; i <= 40; i += 1) {
    await page.mouse.move(box.x + 40 + i * 8, box.y + 120 + Math.sin(i / 3) * 30);
  }
  await page.mouse.up();
}

test("demo: record, replay and guess with mocked API", async () => {
  const { page, errors } = await openApp();
  let sent;
  await page.route("https://api.anthropic.com/v1/messages", async (route) => {
    sent = route.request();
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      headers: { "access-control-allow-origin": "*" },
      body: JSON.stringify({
        stop_reason: "end_turn",
        content: [{ type: "text", text: '{"guess":"Is it genuinely over","alternatives":["Is it really over"],"confidence":0.7}' }],
      }),
    });
  });

  await page.click("#demoBtn");
  await page.click("#recBtn");
  await drawWord(page);
  await page.click("#recBtn");
  assert.match(await page.textContent("#status"), /Captured \d+ points/);
  assert.notEqual(await page.textContent("#tEnd"), "00:00.00");

  await page.fill("#apiKey", "sk-ant-test");
  await page.click("#guessBtn");
  await page.waitForFunction(() => document.querySelector("#guessText").textContent === "Is it genuinely over");
  assert.match(await page.textContent("#guessAlt"), /really over/);

  const headers = sent.headers();
  assert.equal(headers["anthropic-dangerous-direct-browser-access"], "true");
  const body = JSON.parse(sent.postData());
  assert.equal(body.messages[0].content[0].type, "image");

  await page.click("#playBtn");
  await page.waitForFunction(() => document.querySelector("#playBtn").textContent === "▶");
  assert.deepEqual(errors, []);
});

test("guess without key shows an error", async () => {
  const { page } = await openApp();
  await page.click("#guessBtn");
  assert.match(await page.textContent("#status"), /API key/);
});

test("no horizontal overflow at 320px", async () => {
  const page = await browser.newPage({ viewport: { width: 320, height: 700 } });
  await page.goto(baseURL);
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  assert.equal(overflow, false);
});
