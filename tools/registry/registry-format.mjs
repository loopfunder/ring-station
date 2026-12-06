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
  starter: { stroke: '#2c6e5a', fill: '#dff0e8', accent: '#c87d28', badge: '#2c6e5a' },
  standard: { stroke: '#2a5582', fill: '#dfe9f5', accent: '#c87d28', badge: '#2a5582' },
  showcase: { stroke: '#8c4e1c', fill: '#f7ead9', accent: '#2a5582', badge: '#9b5c22' },
};

function esc(s) {
  return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function moduleElevationSketch(item, pal) {
  const s = `${item.item_id} ${item.title} ${item.detail?.summary || ''}`.toLowerCase();
  const st = pal.stroke;
  const fl = pal.fill;
  const ac = pal.accent;

  // 1. EVA Suit Lock and Locker: pressurized circular hatch + 3 suit alcoves + twin O2 cylinders
  if (/eva|suit|airlock|locker/.test(s)) {
    return `
    <rect x="44" y="66" width="152" height="50" rx="5" fill="${fl}" stroke="${st}" stroke-width="1.3"/>
    <circle cx="72" cy="91" r="17" fill="#fffdf8" stroke="${st}" stroke-width="1.4"/>
    <circle cx="72" cy="91" r="11" fill="${st}" fill-opacity="0.14" stroke="${st}" stroke-width="1" stroke-dasharray="3 2"/>
    <line x1="72" y1="74" x2="72" y2="108" stroke="${st}" stroke-width="0.9"/>
    <line x1="55" y1="91" x2="89" y2="91" stroke="${st}" stroke-width="0.9"/>
    <g stroke="${st}" stroke-width="1.1" fill="#fffdf8">
      <rect x="100" y="74" width="18" height="36" rx="3"/><circle cx="109" cy="83" r="4" fill="${ac}" fill-opacity="0.35"/><path d="M104 106V93q5-4 10 0v13" fill="${st}" fill-opacity="0.18"/>
      <rect x="124" y="74" width="18" height="36" rx="3"/><circle cx="133" cy="83" r="4" fill="${ac}" fill-opacity="0.35"/><path d="M128 106V93q5-4 10 0v13" fill="${st}" fill-opacity="0.18"/>
      <rect x="148" y="74" width="18" height="36" rx="3"/><circle cx="157" cy="83" r="4" fill="${ac}" fill-opacity="0.35"/><path d="M152 106V93q5-4 10 0v13" fill="${st}" fill-opacity="0.18"/>
    </g>
    <rect x="174" y="74" width="7" height="34" rx="3" fill="${ac}" fill-opacity="0.35" stroke="${ac}" stroke-width="1"/>
    <rect x="184" y="74" width="7" height="34" rx="3" fill="${ac}" fill-opacity="0.35" stroke="${ac}" stroke-width="1"/>
    <rect x="104" y="57" width="58" height="9" rx="2" fill="${st}" fill-opacity="0.16" stroke="${st}" stroke-width="1"/>`;
  }

  // 2. Atmospheric Scrubber Stack: 3 tall cylindrical filtration columns + intake ducts + louvres
  if (/scrubber|atmospheric/.test(s)) {
    return `
    <rect x="46" y="92" width="148" height="24" rx="3" fill="${fl}" stroke="${st}" stroke-width="1.2"/>
    <g stroke="${st}" stroke-width="1.2">
      <rect x="58" y="48" width="28" height="68" rx="7" fill="${fl}"/><rect x="64" y="42" width="16" height="8" rx="2" fill="${ac}" fill-opacity="0.35"/>
      <rect x="106" y="44" width="28" height="72" rx="7" fill="${fl}"/><rect x="112" y="38" width="16" height="8" rx="2" fill="${ac}" fill-opacity="0.35"/>
      <rect x="154" y="48" width="28" height="68" rx="7" fill="${fl}"/><rect x="160" y="42" width="16" height="8" rx="2" fill="${ac}" fill-opacity="0.35"/>
    </g>
    <g stroke="${st}" stroke-width="0.9" opacity="0.75">
      <line x1="62" y1="60" x2="82" y2="60"/><line x1="62" y1="68" x2="82" y2="68"/><line x1="62" y1="76" x2="82" y2="76"/><line x1="62" y1="84" x2="82" y2="84"/>
      <line x1="110" y1="56" x2="130" y2="56"/><line x1="110" y1="64" x2="130" y2="64"/><line x1="110" y1="72" x2="130" y2="72"/><line x1="110" y1="80" x2="130" y2="80"/>
      <line x1="158" y1="60" x2="178" y2="60"/><line x1="158" y1="68" x2="178" y2="68"/><line x1="158" y1="76" x2="178" y2="76"/><line x1="158" y1="84" x2="178" y2="84"/>
    </g>
    <path d="M86 68h20M134 68h20M86 100h20M134 100h20" stroke="${ac}" stroke-width="2.2" fill="none"/>`;
  }

  // 3. Microgravity Optics Lab: laser optical bench + emitter drum + lens arrays + dome
  if (/optics|laser/.test(s)) {
    return `
    <rect x="44" y="74" width="152" height="42" rx="4" fill="${fl}" stroke="${st}" stroke-width="1.3"/>
    <path d="M88 74a32 24 0 0 1 64 0Z" fill="#fffdf8" stroke="${st}" stroke-width="1.3"/>
    <rect x="52" y="88" width="136" height="10" rx="2" fill="${st}" fill-opacity="0.18" stroke="${st}" stroke-width="1"/>
    <rect x="56" y="78" width="22" height="12" rx="2" fill="${ac}" fill-opacity="0.3" stroke="${ac}" stroke-width="1.1"/>
    <line x1="78" y1="84" x2="180" y2="84" stroke="${ac}" stroke-width="1.8" stroke-dasharray="6 2"/>
    <g stroke="${st}" stroke-width="1.4" fill="#fffdf8">
      <ellipse cx="102" cy="84" rx="3" ry="10"/><ellipse cx="128" cy="84" rx="3" ry="12"/><ellipse cx="154" cy="84" rx="3" ry="10"/>
    </g>
    <rect x="172" y="78" width="12" height="12" rx="2" fill="${st}" fill-opacity="0.28" stroke="${st}" stroke-width="1.1"/>`;
  }

  // 4. Radiator Wing Manifold: pressurized manifold drum + sweeping multi-panel thermal radiator wings
  if (/radiator|manifold/.test(s)) {
    return `
    <rect x="44" y="92" width="152" height="24" rx="5" fill="${fl}" stroke="${st}" stroke-width="1.3"/>
    <path d="M62 92L46 44h48l10 48Z" fill="${fl}" stroke="${st}" stroke-width="1.2"/>
    <path d="M178 92L194 44h-48l-10 48Z" fill="${fl}" stroke="${st}" stroke-width="1.2"/>
    <g stroke="${st}" stroke-width="0.9" opacity="0.75">
      <line x1="56" y1="44" x2="70" y2="92"/><line x1="68" y1="44" x2="80" y2="92"/><line x1="80" y1="44" x2="90" y2="92"/>
      <line x1="184" y1="44" x2="170" y2="92"/><line x1="172" y1="44" x2="160" y2="92"/><line x1="160" y1="44" x2="150" y2="92"/>
      <line x1="51" y1="60" x2="97" y2="60"/><line x1="56" y1="76" x2="100" y2="76"/>
      <line x1="143" y1="60" x2="189" y2="60"/><line x1="140" y1="76" x2="184" y2="76"/>
    </g>
    <rect x="104" y="66" width="32" height="50" rx="4" fill="#fffdf8" stroke="${st}" stroke-width="1.3"/>
    <path d="M112 74v34M120 74v34M128 74v34" stroke="${ac}" stroke-width="2"/>`;
  }

  // 5. Hydroponic Seed Vault / Botany Atrium / Algae Bioreactor: arched conservatory / vertical bio-columns
  if (/hydroponic|seed|botany|atrium|conservatory/.test(s)) {
    return `
    <path d="M46 116V78q0-28 74-28t74 28v38Z" fill="${fl}" fill-opacity="0.75" stroke="${st}" stroke-width="1.4"/>
    <path d="M68 116V56M94 116V51M120 116V50M146 116V51M172 116V56" stroke="${st}" stroke-width="1" opacity="0.75"/>
    <path d="M46 84h148M46 100h148" stroke="${st}" stroke-width="0.9" opacity="0.6"/>
    <g fill="${st}" fill-opacity="0.32" stroke="${st}" stroke-width="1">
      <circle cx="80" cy="78" r="10"/><circle cx="120" cy="72" r="13"/><circle cx="160" cy="78" r="10"/>
    </g>
    <rect x="54" y="102" width="132" height="14" rx="2" fill="${ac}" fill-opacity="0.25" stroke="${ac}" stroke-width="1"/>`;
  }

  // 6. Algae Bioreactor Gallery: rows of glowing vertical glass photobioreactor cylinders
  if (/algae|bioreactor/.test(s)) {
    return `
    <rect x="44" y="60" width="152" height="56" rx="4" fill="${fl}" stroke="${st}" stroke-width="1.3"/>
    <g fill="#fffdf8" stroke="${st}" stroke-width="1.1">
      <rect x="54" y="66" width="14" height="44" rx="6"/><rect x="74" y="66" width="14" height="44" rx="6"/>
      <rect x="94" y="66" width="14" height="44" rx="6"/><rect x="114" y="66" width="14" height="44" rx="6"/>
      <rect x="134" y="66" width="14" height="44" rx="6"/><rect x="154" y="66" width="14" height="44" rx="6"/>
      <rect x="174" y="66" width="14" height="44" rx="6"/>
    </g>
    <g fill="${st}" fill-opacity="0.32">
      <rect x="57" y="76" width="8" height="30" rx="3"/><rect x="77" y="72" width="8" height="34" rx="3"/>
      <rect x="97" y="80" width="8" height="26" rx="3"/><rect x="117" y="70" width="8" height="36" rx="3"/>
      <rect x="137" y="74" width="8" height="32" rx="3"/><rect x="157" y="78" width="8" height="28" rx="3"/>
      <rect x="177" y="73" width="8" height="33" rx="3"/>
    </g>
    <line x1="48" y1="60" x2="192" y2="60" stroke="${ac}" stroke-width="2.4"/>`;
  }

  // 7. Centrifuge Medical Clinic / Field Clinic: rotating central drum + medical cross emblem + side pods
  if (/clinic|medical|centrifuge/.test(s)) {
    return `
    <rect x="44" y="82" width="152" height="34" rx="5" fill="${fl}" stroke="${st}" stroke-width="1.3"/>
    <circle cx="120" cy="82" r="32" fill="#fffdf8" stroke="${st}" stroke-width="1.5"/>
    <circle cx="120" cy="82" r="24" fill="${fl}" stroke="${st}" stroke-width="1" stroke-dasharray="4 3"/>
    <path d="M115 70h10v7h7v10h-7v7h-10v-7h-7v-10h7Z" fill="${ac}" fill-opacity="0.45" stroke="${ac}" stroke-width="1.1"/>
    <rect x="52" y="90" width="26" height="14" rx="2" fill="#fffdf8" stroke="${st}" stroke-width="1"/>
    <rect x="162" y="90" width="26" height="14" rx="2" fill="#fffdf8" stroke="${st}" stroke-width="1"/>`;
  }

  // 8. Deep-Space Relay Array / Communications: lattice mast + large parabolic dish + side panels
  if (/relay|array|comm|antenna/.test(s)) {
    return `
    <rect x="46" y="88" width="148" height="28" rx="4" fill="${fl}" stroke="${st}" stroke-width="1.3"/>
    <path d="M108 88L116 48h8l8 40M111 76h18M113 64h14M111 76l16-12M129 76l-16-12" stroke="${st}" stroke-width="1.2" fill="none"/>
    <path d="M132 48q26 6 34 28q-20 4-38-12Z" fill="#fffdf8" stroke="${st}" stroke-width="1.4"/>
    <line x1="148" y1="62" x2="162" y2="50" stroke="${ac}" stroke-width="1.6"/>
    <circle cx="163" cy="49" r="3" fill="${ac}"/>
    <rect x="56" y="64" width="34" height="18" rx="2" fill="${fl}" stroke="${st}" stroke-width="1.1"/>
    <line x1="73" y1="82" x2="73" y2="88" stroke="${st}" stroke-width="2"/>
    <line x1="56" y1="73" x2="90" y2="73" stroke="${st}" stroke-width="0.8"/>`;
  }

  // 9. Water Reclamation Plant / Aquaculture Tank Terrace: tiered cylindrical tanks + pipe loops
  if (/water|reclamation|aquaculture|tank/.test(s)) {
    return `
    <rect x="44" y="96" width="152" height="20" rx="3" fill="${fl}" stroke="${st}" stroke-width="1.2"/>
    <rect x="52" y="56" width="38" height="54" rx="10" fill="#fffdf8" stroke="${st}" stroke-width="1.4"/>
    <rect x="101" y="50" width="38" height="60" rx="10" fill="#fffdf8" stroke="${st}" stroke-width="1.4"/>
    <rect x="150" y="56" width="38" height="54" rx="10" fill="#fffdf8" stroke="${st}" stroke-width="1.4"/>
    <path d="M55 88q9-4 16 0t16 0v18H55Z" fill="${st}" fill-opacity="0.22"/>
    <path d="M104 82q9-4 16 0t16 0v24h-32Z" fill="${st}" fill-opacity="0.28"/>
    <path d="M153 88q9-4 16 0t16 0v18h-32Z" fill="${st}" fill-opacity="0.22"/>
    <path d="M71 56v-8h98v8M90 78h11M139 78h11" stroke="${ac}" stroke-width="2" fill="none"/>`;
  }

  // 10. Crew Mess and Commons / Orbital Library Rotunda: wide glazed panoramic hull + stepped rotunda dome
  if (/mess|commons|library|rotunda/.test(s)) {
    return `
    <rect x="44" y="76" width="152" height="40" rx="6" fill="${fl}" stroke="${st}" stroke-width="1.3"/>
    <path d="M76 76q44-34 88 0Z" fill="#fffdf8" stroke="${st}" stroke-width="1.4"/>
    <path d="M92 76q28-24 56 0" fill="none" stroke="${st}" stroke-width="0.9" opacity="0.7"/>
    <line x1="120" y1="59" x2="120" y2="76" stroke="${st}" stroke-width="1"/>
    <rect x="54" y="84" width="24" height="18" rx="3" fill="#fffdf8" stroke="${st}" stroke-width="1.1"/>
    <rect x="86" y="84" width="68" height="18" rx="3" fill="#fffdf8" stroke="${st}" stroke-width="1.1"/>
    <rect x="162" y="84" width="24" height="18" rx="3" fill="#fffdf8" stroke="${st}" stroke-width="1.1"/>
    <line x1="108" y1="84" x2="108" y2="102" stroke="${st}" stroke-width="0.9"/>
    <line x1="132" y1="84" x2="132" y2="102" stroke="${st}" stroke-width="0.9"/>
    <circle cx="120" cy="54" r="4" fill="${ac}" fill-opacity="0.5" stroke="${ac}" stroke-width="1"/>`;
  }

  // 11. Magnetic Mass Driver Gate: repeating electromagnetic acceleration coil rings along rail
  if (/mass driver|magnetic|gate/.test(s)) {
    return `
    <rect x="44" y="96" width="152" height="20" rx="2" fill="${fl}" stroke="${st}" stroke-width="1.2"/>
    <line x1="42" y1="76" x2="198" y2="76" stroke="${ac}" stroke-width="2.4"/>
    <line x1="42" y1="84" x2="198" y2="84" stroke="${st}" stroke-width="1.6"/>
    <g fill="#fffdf8" stroke="${st}" stroke-width="1.5">
      <rect x="54" y="48" width="12" height="62" rx="4"/><rect x="82" y="48" width="12" height="62" rx="4"/>
      <rect x="114" y="46" width="12" height="64" rx="4"/><rect x="146" y="48" width="12" height="62" rx="4"/>
      <rect x="174" y="48" width="12" height="62" rx="4"/>
    </g>
    <g stroke="${ac}" stroke-width="1.2">
      <line x1="60" y1="54" x2="60" y2="104"/><line x1="88" y1="54" x2="88" y2="104"/>
      <line x1="120" y1="52" x2="120" y2="104"/><line x1="152" y1="54" x2="152" y2="104"/>
      <line x1="180" y1="54" x2="180" y2="104"/>
    </g>`;
  }

  // 12. Tether Anchor Winch House: heavy drum winch + angled A-frame boom + vertical tether cable
  if (/tether|winch|anchor/.test(s)) {
    return `
    <rect x="46" y="88" width="148" height="28" rx="4" fill="${fl}" stroke="${st}" stroke-width="1.3"/>
    <path d="M74 110L120 44L166 110" fill="none" stroke="${st}" stroke-width="2.6" stroke-linejoin="round"/>
    <line x1="88" y1="90" x2="152" y2="90" stroke="${st}" stroke-width="1.4"/>
    <line x1="100" y1="72" x2="140" y2="72" stroke="${st}" stroke-width="1.4"/>
    <circle cx="120" cy="92" r="16" fill="#fffdf8" stroke="${st}" stroke-width="1.6"/>
    <circle cx="120" cy="92" r="8" fill="${ac}" fill-opacity="0.38" stroke="${ac}" stroke-width="1.2"/>
    <line x1="120" y1="36" x2="120" y2="76" stroke="${ac}" stroke-width="2" stroke-dasharray="4 2"/>
    <circle cx="120" cy="44" r="4" fill="${ac}"/>`;
  }

  // 13. Battery & Flywheel Vault: twin shielded flywheel rotor drums + power busbars
  if (/battery|flywheel|vault/.test(s)) {
    return `
    <rect x="44" y="64" width="152" height="52" rx="4" fill="${fl}" stroke="${st}" stroke-width="1.3"/>
    <circle cx="84" cy="90" r="20" fill="#fffdf8" stroke="${st}" stroke-width="1.5"/>
    <circle cx="84" cy="90" r="12" fill="${st}" fill-opacity="0.16" stroke="${ac}" stroke-width="1.3" stroke-dasharray="5 3"/>
    <circle cx="84" cy="90" r="4" fill="${st}"/>
    <circle cx="156" cy="90" r="20" fill="#fffdf8" stroke="${st}" stroke-width="1.5"/>
    <circle cx="156" cy="90" r="12" fill="${st}" fill-opacity="0.16" stroke="${ac}" stroke-width="1.3" stroke-dasharray="5 3"/>
    <circle cx="156" cy="90" r="4" fill="${st}"/>
    <rect x="112" y="70" width="16" height="40" rx="2" fill="#fffdf8" stroke="${st}" stroke-width="1.1"/>
    <path d="M120 75l-4 11h5l-3 10 8-12h-5Z" fill="${ac}"/>`;
  }

  // 14. Additive Foundry Forge: industrial forge chamber + smelter crucibles + gantry manipulator
  if (/foundry|forge|additive/.test(s)) {
    return `
    <rect x="44" y="80" width="152" height="36" rx="4" fill="${fl}" stroke="${st}" stroke-width="1.3"/>
    <path d="M56 116V52h128v64" fill="none" stroke="${ac}" stroke-width="2.2"/>
    <rect x="96" y="48" width="48" height="10" rx="2" fill="${st}" fill-opacity="0.22" stroke="${st}" stroke-width="1.1"/>
    <line x1="120" y1="58" x2="120" y2="76" stroke="${st}" stroke-width="2"/>
    <polygon points="114,76 126,76 120,86" fill="${ac}"/>
    <rect x="66" y="88" width="32" height="22" rx="4" fill="#fffdf8" stroke="${st}" stroke-width="1.2"/>
    <rect x="142" y="88" width="32" height="22" rx="4" fill="#fffdf8" stroke="${st}" stroke-width="1.2"/>
    <rect x="108" y="92" width="24" height="18" rx="2" fill="${ac}" fill-opacity="0.35" stroke="${ac}" stroke-width="1.2"/>`;
  }

  // 15. Drydock Hull Slipway / Shuttle Hangar Apron: wide open bay ribs + shuttle craft / hull cradle
  if (/drydock|slipway|hangar|shuttle/.test(s)) {
    return `
    <path d="M46 116V62q0-14 14-14h120q14 0 14 14v54" fill="${fl}" fill-opacity="0.55" stroke="${st}" stroke-width="1.5"/>
    <path d="M72 48v68M168 48v68" stroke="${st}" stroke-width="1.1" stroke-dasharray="3 2"/>
    <polygon points="84,98 112,78 148,78 164,98 152,106 94,106" fill="#fffdf8" stroke="${st}" stroke-width="1.4"/>
    <polygon points="104,84 126,84 134,92 98,92" fill="${st}" fill-opacity="0.24"/>
    <rect x="78" y="106" width="84" height="8" rx="2" fill="${ac}" fill-opacity="0.35" stroke="${ac}" stroke-width="1"/>
    <circle cx="58" cy="108" r="3" fill="${ac}"/><circle cx="182" cy="108" r="3" fill="${ac}"/>`;
  }

  // 16. Telescope Hall / Observatory: split-slit observatory dome + angled telescope tube
  if (/telescope|observatory/.test(s)) {
    return `
    <rect x="44" y="84" width="152" height="32" rx="4" fill="${fl}" stroke="${st}" stroke-width="1.3"/>
    <path d="M72 84a48 42 0 0 1 96 0Z" fill="#fffdf8" stroke="${st}" stroke-width="1.5"/>
    <path d="M110 43v41M130 43v41" stroke="${st}" stroke-width="1" stroke-dasharray="3 2"/>
    <line x1="120" y1="78" x2="152" y2="42" stroke="${ac}" stroke-width="5" stroke-linecap="round"/>
    <line x1="120" y1="78" x2="152" y2="42" stroke="#fffdf8" stroke-width="2" stroke-linecap="round"/>
    <rect x="52" y="92" width="22" height="16" rx="2" fill="#fffdf8" stroke="${st}" stroke-width="1"/>
    <rect x="166" y="92" width="22" height="16" rx="2" fill="#fffdf8" stroke="${st}" stroke-width="1"/>`;
  }

  // 17. Geological Core Archive / Sample Library: modular archive bay with stacked cylindrical sample canisters
  return `
    <rect x="44" y="64" width="152" height="52" rx="4" fill="${fl}" stroke="${st}" stroke-width="1.3"/>
    <g fill="#fffdf8" stroke="${st}" stroke-width="1.1">
      <rect x="54" y="72" width="38" height="14" rx="4"/><rect x="101" y="72" width="38" height="14" rx="4"/><rect x="148" y="72" width="38" height="14" rx="4"/>
      <rect x="54" y="92" width="38" height="14" rx="4"/><rect x="101" y="92" width="38" height="14" rx="4"/><rect x="148" y="92" width="38" height="14" rx="4"/>
    </g>
    <g fill="${ac}" fill-opacity="0.45">
      <circle cx="62" cy="79" r="3"/><circle cx="109" cy="79" r="3"/><circle cx="156" cy="79" r="3"/>
      <circle cx="62" cy="99" r="3"/><circle cx="109" cy="99" r="3"/><circle cx="156" cy="99" r="3"/>
    </g>
    <rect x="86" y="54" width="68" height="10" rx="2" fill="${st}" fill-opacity="0.2" stroke="${st}" stroke-width="1"/>`;
}

export function renderThumbSvg(item, built) {
  const tier = item.spec.tier;
  const pal = TIER_PAL[tier] ?? TIER_PAL.standard;
  const shortTitle = item.title.length > 23 ? `${item.title.slice(0, 22)}…` : item.title;
  const ang = item.spec.sector_angle_deg ?? 0;
  const rad = (ang * Math.PI) / 180;
  const dotX = (210 + Math.cos(rad - Math.PI / 2) * 10).toFixed(1);
  const dotY = (51 + Math.sin(rad - Math.PI / 2) * 10).toFixed(1);
  const triHint = tier === 'showcase' ? '7k–65k tris' : tier === 'standard' ? '6.5k–35k tris' : '3k–18k tris';
  const sketch = moduleElevationSketch(item, pal);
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

  <circle cx="210" cy="51" r="10" fill="none" stroke="#b9af9d" stroke-width="1.3"/>
  <circle cx="${dotX}" cy="${dotY}" r="2.6" fill="${pal.badge}"/>

  <line x1="18" y1="128" x2="222" y2="128" stroke="#8c8172" stroke-width="1.3"/>
  <rect x="34" y="116" width="172" height="12" rx="2" fill="#d9d1c2" stroke="#7c7264" stroke-width="1"/>
  <rect x="28" y="84" width="10" height="44" rx="1.5" fill="${pal.stroke}" fill-opacity="0.28" stroke="${pal.stroke}" stroke-width="1.1"/>
  <rect x="202" y="84" width="10" height="44" rx="1.5" fill="${pal.stroke}" fill-opacity="0.28" stroke="${pal.stroke}" stroke-width="1.1"/>
  ${sketch}

  <text x="18" y="45" font-family="ui-monospace,monospace" font-size="6.8" fill="#6f6659">SECTOR ${ang}° · ${esc(triHint)}</text>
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

function loadDeskCreditsMap(root) {
  const candidates = [process.env.DESK_CREDITS_PATH, join(root, 'desk/credits.json')].filter(Boolean);
  for (const p of candidates) {
    if (!existsSync(p)) continue;
    try {
      const doc = JSON.parse(readFileSync(p, 'utf8'));
      if (doc && typeof doc === 'object' && doc.items && typeof doc.items === 'object') return doc.items;
    } catch {
      // ignore unreadable fallback
    }
  }
  return {};
}

export function buildIndexData(root = ROOT, { local = false } = {}) {
  const project = loadProject(join(root, 'desk/project.json'));
  const kit = readBaseJson(join(root, 'desk/kit.json'));
  const deskCredits = loadDeskCreditsMap(root);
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
        const deskMaker = deskCredits[id]?.maker;
        let author = deskMaker || (seedSet.has(id) ? SEED_AUTHOR : 'contributor');
        if (!deskMaker && !local && !seedSet.has(id)) {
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
