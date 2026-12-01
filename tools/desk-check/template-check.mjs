// The local wrapper uses the same base rules and comparison as the CI step.
import { evaluateModule, moduleVerdict } from './module.mjs';

export async function runTemplateCheck({ text, itemId, root }) {
  return moduleVerdict(itemId, evaluateModule(text, { id: itemId, root, local: true }));
}
