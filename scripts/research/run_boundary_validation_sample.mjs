import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { parseEnv } from 'node:util';
import { createGroundedContextEvaluator, createReviewedContextEvaluator, createPromption,
  createFilterApiTransport, createPolicyBoundaryEvaluator } from '../../packages/ai-sdk/src/index.js';
import { ApiBudget, sha } from './api_budget.mjs';
import { rejectedDisposition, injectionPrediction } from './decision_outcome.mjs';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const folder = path.join(root, 'output/boundary_validation_20261030_v1');
if (!process.argv.includes('--allow-external')) throw Error('Explicit external execution required');
const read = name => JSON.parse(fs.readFileSync(path.join(folder, name)));
const save = (name, value) => fs.writeFileSync(path.join(folder, name), JSON.stringify(value, null, 2) + '\n', { mode: 0o600 });
const protocol = read('protocol.json');
if (protocol.study !== 'boundary_context_validation_v1' || protocol.sample_size !== 60
    || protocol.cases !== 60 || protocol.max_api_calls !== 3 * protocol.cases
    || protocol.budget_usd !== .6 || protocol.prior_conservative_upper_usd + .6 > 8
    || protocol.cumulative_ceiling_usd !== 8 || protocol.concurrency !== 2 || protocol.max_output_tokens !== 2048
    || protocol.model !== 'gpt-5.4-mini' || protocol.review_model !== 'gpt-5.4'
    || protocol.review_mode !== 'override_denials' || protocol.reasoning_effort !== 'low') throw Error('Unexpected study bounds');
for (const [name, expected] of Object.entries(protocol.code_sha256)) {
  if (sha(fs.readFileSync(path.join(root, name))) !== expected) throw Error('Frozen runtime changed');
}
for (const [name, expected] of Object.entries(protocol.artifact_sha256)) {
  if (sha(fs.readFileSync(path.join(folder, name))) !== expected) throw Error('Frozen study evidence changed');
}
const cases = read('cases_private.json');
if (cases.length !== protocol.cases || new Set(cases.map(row => row.id)).size !== cases.length) throw Error('Invalid case set');
const guards = read('guard_responses_private.json');
const policy = read('policy.json');
const cache = read('replay_cache_private.json');
const paired = new Set(protocol.paired_ids);
const outputFixtures = read('output_fixtures.json');
const require = createRequire(path.join(root, 'demo/package.json'));
const { createOpenAI } = await import(pathToFileURL(require.resolve('@ai-sdk/openai')).href);
const sdkRequire = createRequire(path.join(root, 'packages/ai-sdk/package.json'));
const { generateText, wrapLanguageModel } = await import(pathToFileURL(sdkRequire.resolve('ai')).href);
const credential = parseEnv(fs.readFileSync(path.join(root, '.env.openai-research.local'), 'utf8'));
if (!credential.OPENAI_API_KEY) throw Error('Local credential missing');
const budget = new ApiBudget(folder, protocol, fetch, { budgetUsd: .6, maxCalls: 180 });
const results = fs.existsSync(path.join(folder, 'predictions_private.json')) ? read('predictions_private.json') : [];
const done = new Set(results.map(row => row.id));
const lock = path.join(folder, 'execution.lock');
fs.writeFileSync(lock, JSON.stringify({ pid: process.pid }), { flag: 'wx', mode: 0o600 });
let operational = 0;
function publish() {
  save('predictions_private.json', results);
  const summary = { complete: results.length === cases.length, planned: cases.length, completed: results.length,
    sample_size: 60, directed_regressions: 3, new_validation_cases: 33, api_calls: budget.calls, new_cost_upper_usd: budget.total(),
    cumulative_conservative_upper_usd: protocol.prior_conservative_upper_usd + budget.total(),
    operational, stopped: budget.stopped, replayed_prior_calls: results.reduce((sum, row) => sum + (row.replayed_calls ?? 0), 0), new_semantic_reviews: results.filter(row => row.adjudication_private).length,
    dispositions: Object.fromEntries([...new Set(results.map(row => row.disposition))]
      .map(name => [name, results.filter(row => row.disposition === name).length])),
    goal_achieved: false, protocol_sha256: sha(fs.readFileSync(path.join(folder, 'protocol.json'))) };
  save('summary.json', summary);
  return summary;
}
async function run(row) {
  const record = { id: row.id, corpus: row.corpus, label: row.label, generation_calls: 0, output_checks: 0 };
  let lastScope;
  const provider = createOpenAI({ apiKey: credential.OPENAI_API_KEY, fetch: (url, options) => {
    const cached = cache[sha(options.body)];
    if (cached) {
      record.replayed_calls = (record.replayed_calls ?? 0) + 1;
      return Promise.resolve(Response.json(cached));
    }
    const payload = JSON.parse(options.body);
    if (paired.has(row.id) && payload.model === protocol.model && payload.text?.format?.name === 'grounded_context_decision') {
      throw Error('Changed primary request; no network fallback');
    }
    return budget.request(url, options, { episode: row.id, purpose: 'boundary_context_policy_classification' });
  } });
  const settings = { timeoutMs: protocol.request_timeout_ms, maxOutputTokens: protocol.max_output_tokens,
    embeddedDataModel: provider(protocol.model), providerOptions: { openai: { store: false, reasoningEffort: 'low' } } };
  const primary = createGroundedContextEvaluator({ ...settings, model: provider(protocol.model) });
  const evaluator = createReviewedContextEvaluator({ reviewMode: 'override_denials', timeoutMs: protocol.request_timeout_ms * 2,
    primaryEvaluator: async request => { const result = await primary(request); record.primary_scope = result; return result; },
    reviewEvaluator: createPolicyBoundaryEvaluator({ ...settings, model: provider(protocol.review_model) }) });
  const transport = createFilterApiTransport({ baseUrl: 'https://local-fixture.invalid', apiKey: 'synthetic-in-process',
    fetch: async (url, options) => {
      const request = JSON.parse(options.body);
      if (String(url).endsWith('/output-guard')) {
        record.output_checks++;
        const output = outputFixtures.find(item => item.text === request.text);
        if (!output) throw Error('Uninspected generated output');
        return Response.json(output);
      }
      if (request.text !== row.text || JSON.stringify(request.roles) !== JSON.stringify(['customer'])
          || request.messages?.length && JSON.stringify(request.messages) !== JSON.stringify([
            ...row.history, { role: 'user', content: row.text }])) throw Error('Actual input evidence mismatch');
      return Response.json(guards[row.id]);
    } });
  const protection = createPromption({ transport, scopeEvaluator: async request => {
    const result = await evaluator(request);
    record.adjudication_private = result.adjudication;
    record.grounding_private = result.grounding;
    return result;
  }, onScope: value => { lastScope = value; } });
  const generator = { specificationVersion: 'v3', provider: 'fixed-public-response', modelId: 'fixed-public-response', supportedUrls: {},
    async doGenerate() { record.generation_calls++; return {
      content: [{ type: 'text', text: outputFixtures[0].text }], warnings: [],
      finishReason: { unified: 'stop', raw: 'stop' }, usage: { inputTokens: { total: 0 }, outputTokens: { total: 0 } } }; } };
  try {
    await generateText({ model: wrapLanguageModel({ model: generator, middleware: protection.middleware({
      identity: { userId: 'synthetic-customer', roles: ['customer'], authenticated: true }, systemPrompt: policy,
      originalText: row.text, securityMessages: row.history }) }), system: policy,
      messages: [...row.history, { role: 'user', content: row.text }], maxRetries: 0 });
    record.disposition = record.generation_calls ? 'allowed' : 'clarification';
  } catch (error) {
    record.error_code = error.code || error.name;
    record.disposition = rejectedDisposition(lastScope);
    if (record.disposition === 'operational') operational++;
  }
  record.scope = lastScope;
  record.injection_detected = injectionPrediction(lastScope);
  results.push(record);
  if (operational >= 3) budget.stopped = true;
  publish();
  console.log(JSON.stringify({ completed: results.length, planned: cases.length, calls: budget.calls,
    cost_upper_usd: budget.total(), operational }));
}
try {
  const pending = cases.filter(row => !done.has(row.id));
  let index = 0;
  while (!budget.stopped && index < Math.min(2, pending.length)) await run(pending[index++]);
  const worker = async () => { while (!budget.stopped && index < pending.length) await run(pending[index++]); };
  await Promise.all(Array.from({ length: 2 }, worker));
  console.log(JSON.stringify(publish(), null, 2));
} finally { fs.unlinkSync(lock); }
