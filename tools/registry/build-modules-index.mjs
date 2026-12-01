#!/usr/bin/env node
// Builds modules/index.json from the module files and the git history. The file
// is never committed: .github/workflows/main.yml builds it when the site is
// deployed, and you build it locally to preview.
//   node tools/registry/build-modules-index.mjs           write modules/index.json
//   node tools/registry/build-modules-index.mjs --check   exit 1 if it would change
//
// Author: the GitHub handle of whoever added the file, taken from the commit
// that added it (git log --diff-filter=A). A module can be removed by the desk and
// added again later, so the credit comes from the most recent addition: the
// file as it exists now. With squash merges made through the
// GitHub API that commit's author is the pull request author; the handle is
// read from the noreply e-mail when present, otherwise the author name is used
// if it looks like a handle.
//
// A builder without a GitHub account: the desk's GitHub App opens the pull request and squash-merges
// it with the message "Builder: ~name". Only when the adding commit was authored by that App (its
// noreply e-mail) and its message has that exact line is the author "~name". The same line in
// anyone else's commit is ignored.
import { existsSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { join, dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { checkModule, loadSpec } from '../desk-check/module.mjs';
import { isModuleId } from '../../src/station.js';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..');
const HANDLE_RE = /^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$/;
const NOREPLY_RE = /^(?:[0-9]+\+)?([A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38})@users\.noreply\.github\.com$/i;
const { desk_bot_id } = JSON.parse(readFileSync(join(ROOT, 'desk/project.json'), 'utf8'));
const deskEmail = `${desk_bot_id}+loopfunder-desk[bot]@users.noreply.github.com`;
const BUILDER_LINE_RE = /^Builder: ~([A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38})$/;

export function handleFrom({ email, name }) {
  const m = NOREPLY_RE.exec(email ?? '');
  if (m) return m[1].toLowerCase();
  if (typeof name === 'string' && HANDLE_RE.test(name)) return name.toLowerCase();
  return null;
}

export function authorFrom({ email, name, message }) {
  if (Number.isSafeInteger(desk_bot_id) && email === deskEmail) {
    for (const line of String(message ?? '').split(/\r?\n/)) {
      const m = BUILDER_LINE_RE.exec(line);
      if (m) return `~${m[1].toLowerCase()}`;
    }
  }
  return handleFrom({ email, name });
}

// git log output, one record per adding commit ("e-mail NUL name NUL message RS"), newest first
// (--topo-order: a commit is listed before its ancestors whatever its date says). The commit that
// added the file as it exists now is the first record.
export function parseLog(out) {
  const records = String(out).split('\x1e').map((r) => r.replace(/^\n/, '')).filter((r) => r.trim());
  const newest = records[0];
  if (!newest) return {};
  const [email, name, message] = newest.split('\0');
  return { email, name, message };
}

// entries: [{ file: 'm001.json', text, email, name, message }] -> { index, skipped }
export function buildModulesIndex(entries) {
  const modules = [];
  const skipped = [];
  for (const e of [...entries].sort((a, b) => a.file.localeCompare(b.file))) {
    const id = e.file.replace(/\.json$/, '');
    try {
      const result = checkModule(e.text, { expectedId: id, spec: loadSpec(id) });
      if (!result.ok) throw new Error(result.reason);
      const { title } = JSON.parse(e.text);
      const seedAuthor = /^m00[1-3]$/.test(id) ? 'loopfunder' : null;
      modules.push({ id, title, author: authorFrom(e) ?? seedAuthor, file: `modules/${e.file}`, ...result.stats });
    } catch (error) {
      skipped.push({ file: e.file, reason: error.message });
    }
  }
  return { index: { version: 1, generated_by: 'tools/registry/build-modules-index.mjs', modules }, skipped };
}

export function serialize(index) {
  return `${JSON.stringify(index, null, 2)}\n`;
}

export function addedBy(file, cwd = ROOT) {
  try {
    return parseLog(execFileSync('git', ['log', '--topo-order', '--diff-filter=A', '--format=%ae%x00%an%x00%B%x1e', '--', `modules/${file}`], { cwd, stdio: ['ignore', 'pipe', 'ignore'] }).toString());
  } catch {
    return {};
  }
}

function main() {
  const dir = join(ROOT, 'modules');
  const files = readdirSync(dir).filter((f) => f.endsWith('.json') && isModuleId(f.slice(0, -5)));
  const useHistory = existsSync(join(ROOT, '.git')) && !process.argv.includes('--no-history');
  const entries = files.map((file) => ({ file, text: readFileSync(join(dir, file), 'utf8'), ...(useHistory ? addedBy(file) : {}) }));
  const { index, skipped } = buildModulesIndex(entries);
  for (const s of skipped) console.log(`skipped ${s.file}: ${s.reason}`);
  const next = serialize(index);
  const target = join(dir, 'index.json');
  let prev = '';
  try {
    prev = readFileSync(target, 'utf8');
  } catch {}
  if (process.argv.includes('--check')) {
    if (prev !== next) {
      console.log('modules/index.json is out of date');
      process.exit(1);
    }
    return;
  }
  if (prev !== next) writeFileSync(target, next);
  console.log(`modules/index.json: ${index.modules.length} modules${prev === next ? ' (unchanged)' : ''}`);
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) main();
