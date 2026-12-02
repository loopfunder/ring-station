// Optional site tool: lit 3D thumbnails of every installed module, drawn with
// the inspector's own renderer in a headless browser. Writes
// thumbs/render/<id>.webp; the manifest falls back to the SVG plan when a
// module has no render yet. Requires an existing Playwright.
//   node tools/make-renders.mjs [--playwright module] [--browser executable]
import { createServer } from 'node:http';
import { mkdirSync, readdirSync, readFileSync, unlinkSync, writeFileSync } from 'node:fs';
import { extname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';
import { isModuleId } from '../src/station.js';

const ROOT = fileURLToPath(new URL('../', import.meta.url));
const OUT = join(ROOT, 'thumbs/render');
const { values } = parseArgs({ options: { playwright: { type: 'string', default: 'playwright' }, browser: { type: 'string' } } });
const { chromium } = await import(values.playwright);

const files = readdirSync(join(ROOT, 'modules')).filter(name => name.endsWith('.json') && isModuleId(name.slice(0, -5))).sort();
const types = { '.js': 'text/javascript', '.json': 'application/json', '.webp': 'image/webp', '.html': 'text/html' };
const server = createServer((req, res) => {
  const path = decodeURIComponent(new URL(req.url, 'http://localhost').pathname);
  if (path === '/') return res.writeHead(200, { 'Content-Type': 'text/html' }).end('<!doctype html><meta charset="utf-8"><body>');
  if (!/^\/(?:src|vendor|tools|modules)\/[\w./-]+$/.test(path) || path.includes('..')) return res.writeHead(404).end();
  try { res.writeHead(200, { 'Content-Type': types[extname(path)] ?? 'text/plain' }).end(readFileSync(join(ROOT, path))); }
  catch { res.writeHead(404).end(); }
});
await new Promise(done => server.listen(0, '127.0.0.1', done));
const base = 'http://127.0.0.1:' + server.address().port;
const browser = await chromium.launch({ headless: true, executablePath: values.browser,
  args: ['--use-gl=angle', '--use-angle=swiftshader-webgl', '--enable-unsafe-swiftshader'] });
try {
  const page = await browser.newPage();
  page.on('pageerror', error => { throw error; });
  await page.goto(base + '/');
  mkdirSync(OUT, { recursive: true });
  for (const file of files) {
    const data = JSON.parse(readFileSync(join(ROOT, 'modules', file), 'utf8'));
    const url = await page.evaluate(async data => (await import('/tools/render-stage.js')).renderModule(data), data);
    const bytes = Buffer.from(url.split(',')[1], 'base64');
    writeFileSync(join(OUT, data.id + '.webp'), bytes);
    console.log(data.id + '.webp', bytes.length + ' bytes');
  }
  const ids = new Set(files.map(name => name.slice(0, -5)));
  for (const name of readdirSync(OUT)) {
    if (/^m\d{3}\.webp$/.test(name) && !ids.has(name.slice(0, -5))) unlinkSync(join(OUT, name));
  }
} finally {
  await browser.close();
  server.close();
}
