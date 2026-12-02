import { isModuleId } from './station.js';

function node(tag, text) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  return element;
}

export function openBerths(list, slots, deskUrl, status = () => null) {
  list.replaceChildren();
  for (const slot of slots) {
    if (!isModuleId(slot.id)) continue;
    const card = node('article');
    const img = node('img');
    img.src = './thumbs/slot-' + slot.id + '.svg';
    img.alt = 'Berth design study for ' + slot.title;
    img.loading = 'lazy';
    img.width = 160;
    img.height = 86;
    const heading = node('h3', slot.title);
    const meta = node('p', slot.id.toUpperCase() + ' · ' + slot.tier);
    meta.className = 'label';
    const body = node('div');
    const summary = node('p', slot.summary);
    body.append(meta, heading, summary);
    const effort = slot.effort;
    const estimate = [];
    if (Number.isFinite(effort?.minutes)) estimate.push(effort.minutes + ' min estimated');
    if (['light', 'standard', 'heavy'].includes(effort?.model)) estimate.push(effort.model + ' effort');
    if (estimate.length) {
      const budget = node('p', estimate.join(' · '));
      budget.className = 'budget';
      body.append(budget);
    }
    const more = node('details');
    const needs = node('ul');
    for (const need of slot.needs) needs.append(node('li', need));
    more.append(node('summary', 'Berth requirements'), needs);
    if (effort?.why) more.append(node('p', effort.why));
    body.append(more);
    const state = status(slot.id);
    if (state) body.append(node('p', state));
    else {
      const link = node('a', 'Claim this spot');
      link.href = deskUrl + '?claim=' + encodeURIComponent(slot.id);
      body.append(node('p', 'How it works · Reserve this berth, then give your agent its brief to build the module.'), link);
    }
    card.append(img, body);
    list.append(card);
  }
}

export function describeModule(data, entry) {
  const widths = data.floor.map(row => row.split('#').length - 1);
  const widest = Math.max(...widths);
  const slices = widths.flatMap((width, slice) => width === widest ? [slice] : []);
  const volumes = new Map();
  for (const { material, size: [w, d, h] } of data.shapes) {
    volumes.set(material, (volumes.get(material) ?? 0) + w*d*h);
  }
  const palette = [...volumes].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  const extra = entry.routeCells - 12;
  const route = extra ? 'The passage takes ' + extra + ' extra steps as it bends between flanges.' :
    'A straight passage runs the full length between flanges.';
  const deck = 'At slice ' + slices[0] + ' the deck has ' + widest + (widest === 1 ? ' walkable lane.' : ' walkable lanes.');
  return { note: route + ' ' + deck, palette };
}
