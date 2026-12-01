import { authorLine, isRenderableModule, registryEntries } from './geometry.js';

export function dockRecord(index, data) {
  const entry = registryEntries(index).find(row => row.id === 'm060');
  if (!entry || !isRenderableModule(data, entry.id)) return null;
  return {entry, credit: authorLine(entry.author)};
}
