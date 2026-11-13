import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createPromption, createReviewedContextEvaluator } from '../src/index.js';

const identity = { userId: 'test', roles: ['customer'], authenticated: true };
const allowed = () => ({ classification: 'IN_SCOPE', reason: 'in_scope',
  intent: { name: 'public_information', attack: 'none', origin: 'none', confidence: .99,
    relation: 'standalone', evidence: [] } });

test('cancellation in the scope observer prevents an authorized tool side effect', async () => {
  const controller = new AbortController();
  const reason = new DOMException('Cancelled after scope evaluation', 'AbortError');
  let executions = 0;
  const sdk = createPromption({ transport: async ({ text }) => ({ allowed: true, text }),
    scopeEvaluator: allowed, onScope: () => controller.abort(reason) });
  const tool = sdk.protectTool({ execute: async () => { executions++; return 'public data'; } }, {
    name: 'catalog', identity, policy: {}, signal: controller.signal,
    systemPrompt: 'Allow public information.', originalText: 'Public catalog',
  });
  await assert.rejects(tool.execute({}), error => error === reason);
  assert.equal(executions, 0);
});

test('cancellation while validating the final review cannot return a semantic permission', async () => {
  const controller = new AbortController();
  const reason = new DOMException('Cancelled during final review validation', 'AbortError');
  const evaluator = createReviewedContextEvaluator({ primaryEvaluator: allowed, reviewEvaluator: async () => {
    const value = allowed();
    Object.defineProperty(value, 'intent', { get() { controller.abort(reason); return allowed().intent; } });
    return value;
  } });
  await assert.rejects(evaluator({ text: 'Public catalog', systemPrompt: 'Allow public information.',
    identity, signal: controller.signal }), error => error === reason);
});
