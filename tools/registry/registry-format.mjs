#!/usr/bin/env node
import { credit, addedCredit } from './history.mjs';
import { loadProject } from '../desk-check/lib/common.mjs';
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
import { join, dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { checkModule, catalogueSpec } from '../desk-check/module.mjs';
import { loadItems, writePlates } from '../make-thumbs.mjs';
import { isModuleId } from '../../src/station.js';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..');
const seedIds = JSON.parse(readFileSync(join(ROOT, 'desk/kit.json'))).seedIds;
export { handleFrom, parseLog } from './history.mjs';
export function authorFrom(record) {
  return credit(record, loadProject(join(ROOT, 'desk/project.json')).desk_bot_id);
}

// entries: [{ file: 'm001.json', text, email, name, message }] -> { index, skipped }
export function buildModulesIndex(entries) {
  const modules = [];
  const skipped = [];
  for (const e of [...entries].sort((a, b) => a.file.localeCompare(b.file))) {
    const id = e.file.replace(/\.json$/, '');
    try {
      const result = checkModule(e.text, { expectedId: id, spec: catalogueSpec(e.text, id) });
      if (!result.ok) throw new Error(result.reason);
      const { title } = JSON.parse(e.text);
      const seedAuthor = seedIds.includes(id) ? 'loopfunder' : null;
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
  return addedCredit("modules/" + file, cwd);
}

// Published briefs remain available when a removal arrives before Pages rebuilds.
export function publicBriefs(items = loadItems()) {
  return items.map(({ item_id: id, title, detail }) => {
    const { summary, tier, effort, preview, needs } = detail;
    return { id, title, summary, tier, effort, preview, needs };
  });
}

export function main() {
  const dir = join(ROOT, 'modules');
  const files = readdirSync(dir).filter((f) => f.endsWith('.json') && isModuleId(f.slice(0, -5)));
  const useHistory = existsSync(join(ROOT, '.git')) && !process.argv.includes('--no-history');
  const entries = files.map((file) => ({ file, text: readFileSync(join(dir, file), 'utf8'), ...(useHistory ? addedBy(file) : {}) }));
  const { index, skipped } = buildModulesIndex(entries);
  for (const s of skipped) console.log(`skipped ${s.file}: ${s.reason}`);
  if (skipped.length) throw new Error('Module index contains unchecked records');
  const items = loadItems();
  const tiers = new Map(items.map(item => [item.item_id, item.detail.tier]));
  const seedTiers = { m001: 'starter', m002: 'standard', m003: 'archive', m060: 'showcase' };
  for (const entry of index.modules) entry.tier = tiers.get(entry.id) ?? seedTiers[entry.id];
  const built = new Set(index.modules.map(entry => entry.id));
  index.briefs = publicBriefs(items);
  index.open = items.filter(item => !built.has(item.item_id)).map(({ item_id: id, title, detail }) => ({ id, title, ...detail }));
  writePlates(entries.map(entry => JSON.parse(entry.text)), items, { check: process.argv.includes('--check') });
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
