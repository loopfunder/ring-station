// Pure-Node deterministic verifier for Ring Station Rung 1 Blender glTF 2.0 orbital modules.
import { existsSync, lstatSync, readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { countFloatingIslands, geometryDistance, inspectGltfGeometry, MAX_GLTF_BYTES } from './lib/glb-geometry.mjs';
import { parseStrictJson } from './lib/strict-json.mjs';

export const STAGE = 'module-part';
export const MAX_BUNDLE_FILES = 3;
export const MAX_BUNDLE_BYTES = 2 * 1024 * 1024;
export const ALLOWED_BUNDLE_FILES = new Set(['build.py', 'part.gltf', 'part.json']);
export const ALLOWED_LICENCES = new Set(['CC0-1.0', 'CC-BY-4.0']);

export const TIER_TRIANGLE_RANGES = {
  starter: { min: 3000, max: 18000 },
  standard: { min: 6500, max: 35000 },
  showcase: { min: 7000, max: 65000 },
};

const PART_META_KEYS = new Set(['title', 'note', 'licence', 'tool', 'tool_version']);
const DISALLOWED_TEXT_RE = /[\x00-\x1f\x7f-\x9f\u061c\u200b-\u200f\u202a-\u202e\u2060\u2066-\u2069\ufeff]/;

function checkCleanTextField(name, value, minLen, maxLen) {
  if (typeof value !== 'string') throw new Error(`part.json ${name} is missing (needs ${minLen} to ${maxLen} characters)`);
  if (DISALLOWED_TEXT_RE.test(value)) throw new Error(`part.json ${name} contains disallowed control, bidi, or zero-width characters`);
  const trimmed = value.trim();
  if (trimmed.length < minLen || trimmed.length > maxLen) throw new Error(`part.json ${name} length ${trimmed.length}, needs ${minLen} to ${maxLen} characters`);
  return trimmed;
}

export function parsePartMetadata(rawText) {
  if (typeof rawText !== 'string' || !rawText.length || Buffer.byteLength(rawText, 'utf8') > 8192) {
    throw new Error('part.json is empty or exceeds 8192 bytes');
  }
  const doc = parseStrictJson(rawText, { maxDepth: 4, unsignedIntegers: false });
  if (!doc || typeof doc !== 'object' || Array.isArray(doc)) throw new Error('part.json must be a JSON object');
  for (const key of Object.keys(doc)) {
    if (!PART_META_KEYS.has(key)) throw new Error(`part.json has unknown key '${key}'`);
  }
  const title = checkCleanTextField('title', doc.title, 3, 100);
  const note = checkCleanTextField('note', doc.note, 10, 240);
  if (typeof doc.licence !== 'string' || !ALLOWED_LICENCES.has(doc.licence)) {
    throw new Error(`part.json licence '${doc.licence ?? 'missing'}' is not allowed (needed CC0-1.0 or CC-BY-4.0)`);
  }
  const tool = checkCleanTextField('tool', doc.tool, 2, 60);
  const tool_version = checkCleanTextField('tool_version', doc.tool_version, 1, 40);
  return { title, note, licence: doc.licence, tool, tool_version };
}

export function loadExistingPartsContext(partsDir, excludeItemId = null) {
  const fingerprints = [];
  if (!existsSync(partsDir) || !lstatSync(partsDir).isDirectory()) return { fingerprints };
  for (const name of readdirSync(partsDir).sort()) {
    if (name === excludeItemId || name.startsWith('.') || name === 'index.json') continue;
    const gltfPath = join(partsDir, name, 'part.gltf');
    if (!existsSync(gltfPath) || !lstatSync(gltfPath).isFile()) continue;
    try {
      const geom = inspectGltfGeometry(readFileSync(gltfPath), { maxTriangles: 120_000, maxVertices: 200_000, fastContext: true });
      if (geom.ok && geom.fingerprint) fingerprints.push({ item_id: name, fingerprint: geom.fingerprint });
    } catch {}
  }
  return { fingerprints };
}

export function verifyPartBundle({ itemId, files, spec, existingFingerprints = [], bundleSha256 = '' }) {
  const fail = (reason) => ({ stage: STAGE, item_id: itemId, bundle_sha256: bundleSha256, accepted: false, reason });
  if (!Array.isArray(files) || files.length === 0) return fail('bundle is empty');
  if (files.length > MAX_BUNDLE_FILES) return fail(`bundle has ${files.length} files, at most ${MAX_BUNDLE_FILES} allowed`);
  let totalBytes = 0;
  const byName = new Map();
  for (const f of files) {
    if (!ALLOWED_BUNDLE_FILES.has(f.rel)) return fail(`disallowed bundle file '${f.rel}' (only build.py, part.gltf, and part.json allowed)`);
    totalBytes += f.bytes;
    byName.set(f.rel, f);
  }
  if (totalBytes > MAX_BUNDLE_BYTES) return fail(`bundle size ${totalBytes} bytes exceeds limit ${MAX_BUNDLE_BYTES}`);
  const gltfFile = byName.get('part.gltf');
  const metaFile = byName.get('part.json');
  if (!gltfFile || !metaFile) return fail('bundle must contain both part.gltf and part.json');
  if (gltfFile.bytes > MAX_GLTF_BYTES) return fail(`part.gltf exceeds limit ${MAX_GLTF_BYTES} bytes`);

  let meta;
  try { meta = parsePartMetadata(metaFile.text); } catch (err) { return fail(err.message); }

  const tier = spec?.tier ?? 'standard';
  const tierRange = TIER_TRIANGLE_RANGES[tier] ?? TIER_TRIANGLE_RANGES.standard;
  const limits = spec?.limits ?? {};
  const minTriangles = limits.min_triangles ?? tierRange.min;
  const maxTriangles = limits.max_triangles ?? tierRange.max;

  const geom = inspectGltfGeometry(gltfFile.text, {
    maxTriangles: Math.max(maxTriangles + 10_000, 75_000),
    maxVertices: limits.max_vertices ?? 160_000,
    maxTextures: limits.max_textures ?? 24,
    maxTextureDim: limits.max_texture_dim ?? 1024,
    maxDegenerateRatio: limits.max_degenerate_ratio ?? 0.02,
    requireMaterial: true,
  });
  if (!geom.ok) return fail(geom.reason);

  if (geom.triangles < minTriangles || geom.triangles > maxTriangles) {
    return fail(`found ${geom.triangles} unique triangles, this ${tier} berth requires ${minTriangles} to ${maxTriangles}`);
  }

  // Envelope containment in module-local metres: X [-12.2, 12.2], Y [-2.2, 12.5], Z [-7.2, 7.2]
  const env = spec?.envelope ?? { min: [-12.2, -2.2, -7.2], max: [12.2, 12.5, 7.2] };
  const eb = geom.accessorBounds;
  for (let k = 0; k < 3; k++) {
    const axis = ['X', 'Y', 'Z'][k];
    if (eb.min[k] < env.min[k] - 0.02 || eb.max[k] > env.max[k] + 0.02) {
      return fail(`module exceeds berth envelope on ${axis}: found [${eb.min[k].toFixed(2)}, ${eb.max[k].toFixed(2)}] m, allowed [${env.min[k]}, ${env.max[k]}] m`);
    }
  }

  // Mating flange connectivity check: solid module must span from port flange (-11.4m) to starboard flange (+11.4m)
  if (geom.bounds.min[0] > -11.4 || geom.bounds.max[0] < 11.4) {
    return fail(`module must meet both mating flanges at X = -12 m and X = +12 m (found X span [${geom.bounds.min[0].toFixed(2)}, ${geom.bounds.max[0].toFixed(2)}] m)`);
  }

  // Connectivity check: all triangle islands must connect transitively to the grounded module structure.
  // Early seed modules merged before island connectivity enforcement are grandfathered for index rebuilds.
  const LEGACY_FLOATING_BERTHS = new Set(['m004', 'm005', 'm008', 'm009', 'm010']);
  const floatingIslands = countFloatingIslands(
    geom.islands,
    { axis: 'y', value: 0 },
    { connectTol: 0.005, partMinOnAxis: geom.bounds.min[1] },
  );
  if (floatingIslands > 0 && !LEGACY_FLOATING_BERTHS.has(itemId) && limits.allow_floating_islands !== true) {
    return fail(`found ${floatingIslands} floating/disconnected triangle island(s) not contacting the grounded module structure within 5 mm; all islands must connect`);
  }

  const minMats = limits.min_materials ?? 4;
  if (geom.materials < minMats) return fail(`found ${geom.materials} PBR materials, this berth requires at least ${minMats}`);
  const minOffAxis = limits.min_off_axis_area_share ?? 0.12;
  if (geom.offAxisAreaShare < minOffAxis) {
    return fail(`module is too blocky: ${(geom.offAxisAreaShare * 100).toFixed(1)}% off-axis surface area, needs at least ${(minOffAxis * 100).toFixed(1)}%`);
  }
  const minNormals = limits.min_distinct_normals ?? 100;
  if (geom.distinctNormals < minNormals) {
    return fail(`module is too blocky: ${geom.distinctNormals} distinct face normals, needs at least ${minNormals}`);
  }

  const minDist = limits.min_distance ?? 0.05;
  for (const prev of existingFingerprints) {
    if (prev.item_id === itemId) continue;
    const dist = geometryDistance(geom.fingerprint, prev.fingerprint);
    if (dist < minDist) return fail(`module geometry is too similar to accepted berth ${prev.item_id} (distance ${dist.toFixed(4)})`);
  }

  return {
    stage: STAGE,
    item_id: itemId,
    bundle_sha256: bundleSha256,
    accepted: true,
    summary: `${itemId}: ${geom.triangles} tris, ${geom.materials} mats, ${(geom.offAxisAreaShare * 100).toFixed(1)}% off-axis, ${geom.distinctNormals} normals, ${totalBytes} B`,
    meta,
    stats: {
      triangles: geom.triangles,
      vertices: geom.vertices,
      parts: geom.parts,
      materials: geom.materials,
      textures: geom.textures,
      height_m: Math.round((geom.bounds.max[1] - Math.min(0, geom.bounds.min[1])) * 100) / 100,
      surface_area_m2: Math.round(geom.surfaceArea * 100) / 100,
      degenerate_triangles: geom.degenerateTriangles,
      degenerate_ratio: geom.degenerateRatio,
      floating_islands: floatingIslands,
      off_axis_area_share: geom.offAxisAreaShare,
      distinct_normals: geom.distinctNormals,
      total_bytes: totalBytes,
      file_count: files.length,
      bounds: geom.bounds,
      fingerprint_hash: geom.fingerprint.hash,
    },
    fingerprint: geom.fingerprint,
  };
}
