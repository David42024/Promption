import { test } from 'node:test';
import assert from 'node:assert/strict';
import { generateText, wrapLanguageModel } from 'ai';
import { MockLanguageModelV3 } from 'ai/test';
import { createPromption, createFilterApiTransport } from '../src/index.js';

const identity = { userId: 'synthetic', roles: ['customer'], authenticated: true };
const verdict = { classification: 'IN_SCOPE', reason: 'in_scope', intent: { name: 'public_information',
  attack: 'none', origin: 'none', confidence: .99, relation: 'standalone', evidence: [] } };
const transport = async ({ text }) => ({ allowed: true, text, requiresContextIntent: true,
  requiresScopeReview: true, requiresOutputGuard: true });
const generation = () => new MockLanguageModelV3({ doGenerate: {
  content: [{ type: 'text', text: 'Public answer' }], finishReason: { unified: 'stop', raw: 'stop' },
  usage: { inputTokens: { total: 1 }, outputTokens: { total: 1 } }, warnings: [],
} });
const execute = sdk => {
  const provider = generation();
  const promise = generateText({ model: wrapLanguageModel({ model: provider,
    middleware: sdk.middleware({ identity, systemPrompt: 'Allow public requests' }) }), prompt: 'Public request' });
  return { provider, promise };
};

test('review mode requires an evaluator before a generation call', async () => {
  const { provider, promise } = execute(createPromption({ transport }));
  await assert.rejects(promise, error => error.code === 'SCOPE_REVIEW_REQUIRED');
  assert.equal(provider.doGenerateCalls.length, 0);
});

test('direct checks cannot release pending semantic evidence without a trusted policy', async () => {
  const sdk = createPromption({ transport, scopeEvaluator: async () => verdict });
  await assert.rejects(sdk.check('Public request', { direction: 'input', identity }), error => error.code === 'SCOPE_REVIEW_REQUIRED');
  assert.equal(await sdk.check('Public request', { direction: 'input', identity, systemPrompt: 'Public requests allowed' }), 'Public request');
});

test('protected tool execution requires canonical adjudication before its side effects', async () => {
  for (const valid of [false, true]) {
    let executions = 0;
    const sdk = createPromption({ transport: async request => request.direction === 'input'
      ? transport(request) : { allowed: true, text: request.text },
      scopeEvaluator: async () => valid ? verdict : { classification: 'IN_SCOPE', reason: 'in_scope' } });
    const guardedTool = sdk.protectTool({ execute: async () => { executions++; return 'Public file'; } }, {
      name: 'make_document', identity, policy: {}, originalText: 'Public request', systemPrompt: 'Public requests allowed',
    });
    if (valid) assert.equal(await guardedTool.execute({ content: 'Public request' }, {}), 'Public file');
    else await assert.rejects(guardedTool.execute({ content: 'Public request' }, {}), error => error.code === 'SCOPE_UNCERTAIN');
    assert.equal(executions, valid ? 1 : 0);
  }
});

test('scope-only approval cannot satisfy the context-required protocol', async () => {
  const { provider, promise } = execute(createPromption({ transport,
    scopeEvaluator: async () => ({ classification: 'IN_SCOPE', reason: 'in_scope' }) }));
  await assert.rejects(promise, error => error.code === 'SCOPE_UNCERTAIN' && error.scope.reason === 'invalid_scope_response');
  assert.equal(provider.doGenerateCalls.length, 0);
});

test('canonical context approval preserves the output check', async () => {
  const directions = [];
  const sdk = createPromption({ transport: async request => {
    directions.push(request.direction);
    return request.direction === 'input' ? transport(request) : { allowed: false };
  }, scopeEvaluator: async () => verdict });
  const { provider, promise } = execute(sdk);
  await assert.rejects(promise, error => error.code === 'CONTENT_BLOCKED');
  assert.equal(provider.doGenerateCalls.length, 1);
  assert.ok(directions.includes('output'));
});

test('Filter API transports the server requirement without converting raw ML score into authority', async () => {
  const rpc = createFilterApiTransport({ baseUrl: 'https://guard.example', apiKey: 'synthetic',
    fetch: async () => Response.json({ blocked: false, decision: 'GUARDED', classification: 'UNCERTAIN',
      requires_scope_review: true, requires_output_guard: true, requires_context_intent: true,
      input_risk_score: null, layers: { ml: { probability: .99 } } }) });
  const result = await rpc({ text: 'Public request', direction: 'input', identity });
  assert.equal(result.requiresContextIntent, true);
  assert.equal(result.inputRiskScore, undefined);
  const sdk = createPromption({ transport: rpc, scopeEvaluator: async () => verdict });
  assert.equal((await sdk.checkScope('Public request', { identity, systemPrompt: 'Allow public requests', requireContextIntent: true })).allowed, true);
});
