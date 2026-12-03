import { createHash } from 'node:crypto';
import { existsSync, lstatSync, mkdirSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { computeBundleDigest, decodeUtf8, loadProject, readBaseJson } from '../desk-check/lib/common.mjs';
import { addedCredit, credit } from './history.mjs';
import { verifyPartBundle } from '../desk-check/module-part.mjs';

const ROOT = fileURLToPath(new URL('../..', import.meta.url));
const INDEX_PATH = join(ROOT, 'parts/index.json');
const THUMBS_DIR = join(ROOT, 'thumbs');
const SEED_AUTHOR = '~ring-seed';
const SEED_ARRIVALS = {
  m060: '2026-12-03T18:45:00Z',
  m001: '2026-12-03T18:46:00Z',
  m002: '2026-12-03T18:47:00Z',
  m003: '2026-12-03T18:48:00Z',
  m004: '2026-12-03T22:08:00Z',
  m005: '2026-12-03T22:09:00Z',
  m006: '2026-12-03T22:10:00Z',
  m007: '2026-12-03T22:11:00Z',
};

const TIER_PAL = {
  starter: { stroke: '#2c6e5a', fill: '#e8f3ee', badge: '#2c6e5a' },
  standard: { stroke: '#2a5582', fill: '#e8f0f8', badge: '#2a5582' },
  showcase: { stroke: '#9b5c22', fill: '#faf0e3', badge: '#9b5c22' },
};

function esc(s) {
  return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

export function renderThumbSvg(item, built) {
  const tier = item.spec.tier;
  const pal = TIER_PAL[tier] ?? TIER_PAL.standard;
  const shortTitle = item.title.length > 23 ? `${item.title.slice(0, 22)}…` : item.title;
  const ang = item.spec.sector_angle_deg ?? 0;
  const rad = (ang * Math.PI) / 180;
  const dotX = (204 + Math.cos(rad - Math.PI / 2) * 11).toFixed(1);
  const dotY = (54 + Math.sin(rad - Math.PI / 2) * 11).toFixed(1);
  const triHint = tier === 'showcase' ? '7k–65k tris' : tier === 'standard' ? '6.5k–35k tris' : '3k–18k tris';
  return `<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 175" width="240" height="175">
  <defs>
    <clipPath id="hdr"><rect x="10" y="6" width="162" height="22"/></clipPath>
    <pattern id="grid" width="12" height="12" patternUnits="userSpaceOnUse">
      <path d="M 12 0 L 0 0 0 12" fill="none" stroke="#e4dccd" stroke-width="0.6"/>
    </pattern>
  </defs>
  <rect width="240" height="175" rx="8" fill="#f5f1e8" stroke="#d8cfc0" stroke-width="1"/>
  <rect x="12" y="34" width="216" height="112" rx="4" fill="url(#grid)"/>
  <g clip-path="url(#hdr)">
    <text x="12" y="21" font-family="ui-sans-serif,system-ui,sans-serif" font-size="8.6" font-weight="600" fill="#23201b">${esc(item.item_id.toUpperCase())} ${esc(shortTitle)}</text>
  </g>
  <rect x="176" y="9" width="54" height="16" rx="8" fill="${pal.badge}"/>
  <text x="203" y="20" text-anchor="middle" font-family="ui-sans-serif,system-ui,sans-serif" font-size="7.5" font-weight="600" fill="#ffffff">${esc(tier.toUpperCase())}</text>
  <line x1="12" y1="30" x2="228" y2="30" stroke="#dfd7c9" stroke-width="1"/>

  <circle cx="204" cy="54" r="11" fill="none" stroke="#b9af9d" stroke-width="1.4"/>
  <circle cx="${dotX}" cy="${dotY}" r="2.8" fill="${pal.badge}"/>

  <line x1="18" y1="126" x2="222" y2="126" stroke="#8c8172" stroke-width="1.3"/>
  <rect x="34" y="114" width="172" height="12" rx="2" fill="#d9d1c2" stroke="#7c7264" stroke-width="1"/>
  <rect x="26" y="88" width="10" height="38" rx="1.5" fill="${pal.stroke}" fill-opacity="0.28" stroke="${pal.stroke}" stroke-width="1.1"/>
  <rect x="204" y="88" width="10" height="38" rx="1.5" fill="${pal.stroke}" fill-opacity="0.28" stroke="${pal.stroke}" stroke-width="1.1"/>
  <rect x="44" y="64" width="152" height="50" rx="3" fill="${pal.fill}" fill-opacity="0.78" stroke="${pal.stroke}" stroke-width="1.2" stroke-dasharray="${built ? 'none' : '4 3'}"/>
  <polygon points="74,64 120,48 166,64" fill="${pal.stroke}" fill-opacity="0.16" stroke="${pal.stroke}" stroke-width="1"/>
  <text x="120" y="93" text-anchor="middle" font-family="ui-monospace,monospace" font-size="8" font-weight="600" fill="${pal.stroke}">FLANGE ← 24m → FLANGE</text>

  <text x="18" y="46" font-family="ui-monospace,monospace" font-size="6.8" fill="#6f6659">SECTOR ${ang}° · ${esc(triHint)}</text>
  <text x="12" y="162" font-family="ui-monospace,monospace" font-size="7.6" fill="#5e564a">24×14m · H ≤ 12m · PBR glTF</text>
  <text x="228" y="162" text-anchor="end" font-family="ui-monospace,monospace" font-size="7.6" font-weight="600" fill="${pal.badge}">${built ? 'DOCKED' : 'OPEN'}</text>
</svg>
`;
}

function collectBundleFiles(slotDir, prefix = '') {
  const out = [];
  for (const name of readdirSync(slotDir).sort()) {
    const abs = join(slotDir, name);
    const st = lstatSync(abs);
    if (st.isSymbolicLink() || name.startsWith('.')) continue;
    const rel = prefix ? `${prefix}/${name}` : name;
    if (st.isDirectory()) out.push(...collectBundleFiles(abs, rel));
    else if (st.isFile()) {
      const buf = readFileSync(abs);
      const decoded = decodeUtf8(buf);
      if (decoded.reason) throw new Error(`${rel}: ${decoded.reason}`);
      out.push({ rel, bytes: buf.length, sha256: createHash('sha256').update(buf).digest('hex'), text: decoded.text });
    }
  }
  out.sort((a, b) => Buffer.compare(Buffer.from(a.rel, 'utf8'), Buffer.from(b.rel, 'utf8')));
  return out;
}

export function buildIndexData(root = ROOT, { local = false } = {}) {
  const project = loadProject(join(root, 'desk/project.json'));
  const kit = readBaseJson(join(root, 'desk/kit.json'));
  const seedSet = new Set(kit.seedIds ?? []);
  const itemsDir = join(root, 'desk/items');
  const partsDir = join(root, 'parts');
  const itemFiles = readdirSync(itemsDir).filter((f) => /^m\d{3}\.json$/.test(f)).sort();

  const items = [];
  const fingerprints = [];
  for (const file of itemFiles) {
    const doc = readBaseJson(join(itemsDir, file), { unsignedIntegers: false });
    const id = doc.item_id;
    const slotDir = join(partsDir, id);
    let built = false, builder = null, arrivedAt = null, part = null, geometry = null, shotUrl = null;
    if (existsSync(slotDir) && lstatSync(slotDir).isDirectory()) {
      const bundleFiles = collectBundleFiles(slotDir);
      const bundleSha256 = computeBundleDigest(bundleFiles);
      const verdict = verifyPartBundle({ itemId: id, files: bundleFiles, spec: doc.spec, existingFingerprints: fingerprints, bundleSha256 });
      if (verdict.accepted) {
        built = true;
        fingerprints.push({ item_id: id, fingerprint: verdict.fingerprint });
        let author = seedSet.has(id) ? SEED_AUTHOR : 'contributor';
        if (!local && !seedSet.has(id)) {
          const rec = addedCredit(`parts/${id}/part.json`, root);
          const resolved = credit(rec, project.desk_bot_id);
          if (resolved) author = resolved;
        }
        builder = author;
        arrivedAt = SEED_ARRIVALS[id] ?? null;
        const photographs = [`shots/parts/${id}-${bundleSha256}.jpg`, `shots/parts/${id}.jpg`];
        shotUrl = photographs.find((p) => existsSync(join(root, p))) ?? null;
        part = {
          gltfUrl: `parts/${id}/part.gltf`,
          metaUrl: `parts/${id}/part.json`,
          title: verdict.meta.title,
          note: verdict.meta.note,
          licence: verdict.meta.licence,
          tool: verdict.meta.tool,
          tool_version: verdict.meta.tool_version,
          bundle_sha256: bundleSha256,
          total_bytes: verdict.stats.total_bytes,
        };
        geometry = verdict.stats;
      }
    }
    items.push({
      id,
      item_id: id,
      title: doc.title,
      tier: doc.spec.tier,
      points: doc.points,
      sector_angle_deg: doc.spec.sector_angle_deg,
      built,
      builder,
      arrivedAt,
      preview: shotUrl ?? `thumbs/slot-${id}.svg`,
      detail: doc.detail,
      part,
      geometry,
    });
  }

  const builtItems = items.filter((i) => i.built);
  const creditsMap = new Map();
  for (const it of builtItems) {
    const h = it.builder || SEED_AUTHOR;
    if (!creditsMap.has(h)) creditsMap.set(h, []);
    creditsMap.get(h).push({ id: it.id, title: it.part?.title ?? it.title });
  }

  return {
    version: 2,
    project: project.slug,
    generated_by: 'tools/registry/build-parts-index.mjs',
    counts: { total: items.length, built: builtItems.length, open: items.length - builtItems.length },
    credits: [...creditsMap.entries()].map(([handle, modules]) => ({ handle, modules })),
    items,
  };
}

export function main() {
  const local = process.argv.includes('--local');
  const index = buildIndexData(ROOT, { local });
  mkdirSync(THUMBS_DIR, { recursive: true });
  for (const it of index.items) {
    const doc = readBaseJson(join(ROOT, 'desk/items', `${it.id}.json`), { unsignedIntegers: false });
    const outName = `slot-${it.id}.svg`;
    writeFileSync(join(THUMBS_DIR, outName), renderThumbSvg(doc, it.built), 'utf8');
  }
  writeFileSync(INDEX_PATH, `${JSON.stringify(index, null, 2)}\n`, 'utf8');
  console.log(`INDEX OK: ${index.counts.built} docked, ${index.counts.open} open (${index.counts.total} orbital berths)`);
  return index;
}
