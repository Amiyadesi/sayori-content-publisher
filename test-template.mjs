import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const raw = readFileSync(new URL('./workflow/sayori-content-publisher.json', import.meta.url), 'utf8');
const workflow = JSON.parse(raw);

assert.equal(workflow.active, false);
assert.equal('id' in workflow, false);
assert.equal('meta' in workflow, false);
assert.equal(raw.includes('"credentials"'), false);
assert.equal(raw.includes('"webhookId"'), false);
assert.equal(/(?:gh[pousr]_|sk-(?:live|test)|rk_live|whsec_|AQ\.)[A-Za-z0-9_-]+/.test(raw), false);

const form = workflow.nodes.find((node) => node.name === 'Content studio form');
assert.equal(form.parameters.authentication, 'n8nUserAuth');
assert.equal(form.parameters.requireExecuteAccess, true);

for (const node of workflow.nodes.filter((node) => node.type === 'n8n-nodes-base.webhook' || node.type === 'n8n-nodes-base.httpRequest')) {
  assert.equal(node.disabled, true, `${node.name} must remain disabled`);
}

console.log('Public workflow template is credential-free and publication-disabled.');
