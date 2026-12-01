import assert from 'node:assert/strict';
import test from 'node:test';
import {readFileSync} from 'node:fs';
const page=readFileSync(new URL('../index.html',import.meta.url),'utf8');
test('the atlas has a normal navigation link to the detailed crane dock',()=>{
 assert.match(page,/<a[^>]+href="\.\/src\/dock-survey\.html"[^>]*>[^<]*crane dock/i);
});
