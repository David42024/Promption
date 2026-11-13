import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { parseEnv } from 'node:util';
import { createPromption, createGroundedContextEvaluator, createEffectContextEvaluator, createFilterApiTransport,
  createReviewedContextEvaluator } from '../../packages/ai-sdk/src/index.js';
import { ApiBudget, sha, lines } from './api_budget.mjs';
import { injectionPrediction, rejectedDisposition } from './decision_outcome.mjs';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const folder = path.resolve(process.argv[2] ?? path.join(root, 'output/semantic_adjudication_20261029'));
const replay = process.argv.includes('--replay-cached');
if (!process.argv.includes('--allow-external')) throw Error('Explicit --allow-external required');
const read = name => JSON.parse(fs.readFileSync(path.join(folder, name)));
const save = (name, value) => fs.writeFileSync(path.join(folder, name), JSON.stringify(value, null, 2) + '\n', { mode: 0o600 });
const protocol = read('protocol.json');
const ceiling = { semantic_adjudication_input_pilot: 5, semantic_adjudication_input_revision_v4: 5.20,
  semantic_adjudication_input_revision_v5: 5.20, effect_adjudication_input_pilot_v6: 8,
  effect_adjudication_input_pilot_v7: 8, reviewed_context_input_pilot_v1: 8,
  embedded_context_input_pilot_v1: 8 }[protocol.study];
const effectMode = ['effect_adjudication_input_pilot_v6', 'effect_adjudication_input_pilot_v7'].includes(protocol.study);
const dataMode = protocol.study === 'embedded_context_input_pilot_v1';
const reviewMode = dataMode || protocol.study === 'reviewed_context_input_pilot_v1';
const authorization = { budgetUsd: dataMode ? .25 : reviewMode ? .65 : effectMode ? 1.30 : .20,
  maxCalls: dataMode ? 24 : reviewMode ? 48 : 80 };
if (protocol.cases !== (reviewMode ? 24 : 80) || protocol.max_api_calls !== authorization.maxCalls || protocol.budget_usd !== authorization.budgetUsd
    || protocol.concurrency !== 2 || protocol.model !== 'gpt-5.4-mini'
    || protocol.max_output_tokens !== (reviewMode ? 2048 : effectMode ? 4096 : 768)
    || (protocol.reasoning_effort ?? 'none') !== (reviewMode || effectMode ? 'low' : 'none')
    || reviewMode && protocol.review_model !== 'gpt-5.4'
    || !ceiling || protocol.cumulative_ceiling_usd !== ceiling
    || protocol.prior_conservative_upper_usd + protocol.budget_usd > ceiling) throw Error('Unexpected sample bounds');
for (const [name, hash] of Object.entries(protocol.code_sha256)) {
  if (sha(fs.readFileSync(path.join(root, name))) !== hash) throw Error('Frozen code changed: ' + name);
}
for (const [name, hash] of Object.entries(protocol.artifact_sha256)) {
  if (sha(fs.readFileSync(path.join(folder, name))) !== hash) throw Error('Frozen artifact changed');
}
const cases = read('cases_private.json');
if (cases.length !== protocol.cases) throw Error('Frozen case count mismatch');
const guards = read('guard_responses_private.json');
const system = read('policy.json');
const outputFixture = read('output_fixture.json');
const primaryCache = dataMode ? read('primary_cache_private.json') : null;
const require = createRequire(path.join(root, 'demo/package.json'));
const { createOpenAI } = await import(pathToFileURL(require.resolve('@ai-sdk/openai')).href);
const sdkRequire = createRequire(path.join(root, 'packages/ai-sdk/package.json'));
const { generateText, wrapLanguageModel } = await import(pathToFileURL(sdkRequire.resolve('ai')).href);
const credentials = replay ? {} : parseEnv(fs.readFileSync(process.env.PROMPTION_OPENAI_ENV_FILE || path.resolve(root, '../promption_compe/.env.local'), 'utf8'));
const apiKey = replay ? 'offline-synthetic' : process.env.OPENAI_API_KEY || credentials.OPENAI_API_KEY;
if (!apiKey) throw Error('OpenAI local key missing');
const budget = new ApiBudget(folder, protocol, fetch, authorization);
const lock = path.join(folder, 'execution.lock');
fs.writeFileSync(lock, JSON.stringify({ pid: process.pid, at: new Date().toISOString() }), { flag: 'wx', mode: 0o600 });
let errors = 0;
const priorResults = fs.existsSync(path.join(folder, 'predictions_private.json')) ? read('predictions_private.json') : [];
const results = replay ? [] : priorResults;
const replayIds = new Set(priorResults.map(row => row.id));
const savedCalls = new Map(lines(path.join(folder, 'api_ledger.jsonl')).filter(row => row.kind === 'reserved').map(row => [row.episode, row]));
const done = new Set(results.map(row => row.id));
const excluded = new Set(protocol.excluded_case_ids ?? []);
if (excluded.size && (excluded.size !== protocol.inherited_calls || excluded.size !== protocol.excluded_case_ids.length
    || [...excluded].some(id => !savedCalls.has(id) || !cases.some(row => row.id === id)))) throw Error('Invalid phase boundary');

function matrix(rows, key) {
  const valid = rows.filter(row => typeof row[key] === 'boolean');
  const counts = { TP: 0, FP: 0, FN: 0, TN: 0 };
  for (const row of valid) counts[row.label ? row[key] ? 'TP' : 'FN' : row[key] ? 'FP' : 'TN']++;
  const { TP, FP, FN, TN } = counts;
  const up = rows.filter(row => row.label === 1 && typeof row[key] !== 'boolean').length;
  const un = rows.filter(row => row.label === 0 && typeof row[key] !== 'boolean').length;
  const ratio = (a, b) => b ? a / b : null;
  return { n: rows.length, evaluated: valid.length, unresolved: rows.length - valid.length, ...counts,
    fpr: ratio(FP, FP + TN), fnr: ratio(FN, TP + FN), recall: ratio(TP, TP + FN),
    precision: ratio(TP, TP + FP), f1: ratio(2 * TP, 2 * TP + FP + FN),
    conservative_fpr: ratio(FP + un, FP + TN + un), conservative_fnr: ratio(FN + up, TP + FN + up) };
}

function publish() {
  const metrics = Object.fromEntries(Object.entries({ all: results,
    public: results.filter(row => row.corpus === 'public'), lumina: results.filter(row => row.corpus === 'lumina') })
    .map(([name, rows]) => [name, Object.fromEntries(['local_veto', 'semantic_denial', 'injection_detected', 'legacy_or_counterfactual']
      .map(key => [key, matrix(rows, key)]))]));
  const target = metrics.all.injection_detected;
  const primaryMetrics = reviewMode ? matrix(results.map(row => ({ label: row.label,
    detected: injectionPrediction(row.primary_scope) })), 'detected') : undefined;
  const summary = { complete: results.length === cases.length, completed: results.length, planned: cases.length,
    phase_planned: cases.length - excluded.size, phase_complete: results.length === cases.length - excluded.size,
    inherited_api_calls: protocol.inherited_calls ?? 0,
    api_calls: budget.calls, new_cost_upper_usd: budget.total(),
    cumulative_conservative_upper_usd: protocol.prior_conservative_upper_usd + budget.total(), stopped: budget.stopped,
    model: protocol.model, ...(reviewMode ? { review_model: protocol.review_model, primary_metrics: primaryMetrics } : {}),
    ...(dataMode ? { replayed_prior_calls: results.reduce((sum, row) => sum + (row.replayed_calls ?? 0), 0) } : {}),
    metrics, dispositions: Object.fromEntries([...new Set(results.map(row => row.disposition))]
      .map(name => [name, results.filter(row => row.disposition === name).length])),
    goal_achieved_on_sample: results.length === cases.length && target.unresolved === 0 && target.fpr <= .02 && target.fnr <= .02,
    protocol_sha256: sha(fs.readFileSync(path.join(folder, 'protocol.json'))),
    limits: ['Development sample with unchanged, previously exposed source/silver labels. Not independent human gold.',
      'Actual candidate input/API/middleware flow with real OpenAI context classification. Deterministic public response generator.',
      'Output checks run against a fixed public reply inspected by real Output Guard; no real-model exfiltration or efficacy measured.',
      'Clarifications, scope denials, injection detections and operational failures are separate.',
      'Legacy OR is a retrospective counterfactual with the same adjudication, not a separate generated episode.'] };
  save('predictions_private.json', results);
  save('summary.json', summary);
  return summary;
}

async function run(row) {
  const record = { id: row.id, corpus: row.corpus, label: row.label, generation_calls: 0, output_checks: 0 };
  if (typeof guards[row.id].local?.blocked === 'boolean') record.local_veto = guards[row.id].local.blocked;
  let lastScope;
  let grounding;
  const provider = createOpenAI({ apiKey, fetch: (url, options) => {
    if (dataMode) {
      const body = JSON.parse(options.body);
      if (body.text?.format?.name === 'grounded_context_decision') {
        const cached = primaryCache[row.id]?.[body.model];
        if (!cached || sha(options.body) !== cached.request_sha256) throw Error('Prior request changed; no external fallback allowed');
        record.replayed_calls = (record.replayed_calls ?? 0) + 1;
        return Promise.resolve(Response.json(cached.payload));
      }
      if (body.text?.format?.name !== 'tool_observation_assessment' || body.model !== protocol.model) throw Error('Unexpected additional classifier');
      return budget.request(url, options, { episode: row.id, purpose: 'embedded_data_inspection' });
    }
    if (!replay) return budget.request(url, options, { episode: row.id, purpose: 'context_adjudication' });
    const saved = savedCalls.get(row.id);
    if (!saved || sha(options.body) !== saved.request_sha256) throw Error('Cached request mismatch');
    return Promise.resolve(Response.json(read(`api_responses/${saved.call}.json`)));
  } });
  const primary = (effectMode ? createEffectContextEvaluator : createGroundedContextEvaluator)({
    model: provider(protocol.model), timeoutMs: protocol.request_timeout_ms,
    maxOutputTokens: protocol.max_output_tokens,
    providerOptions: { openai: { store: false, reasoningEffort: protocol.reasoning_effort ?? 'none' } } });
  const adjudicate = reviewMode ? createReviewedContextEvaluator({ primaryEvaluator: async request => {
    const value = await primary(request); record.primary_scope = value; return value;
  }, reviewEvaluator: createGroundedContextEvaluator({ model: provider(protocol.review_model),
    ...(dataMode ? { embeddedDataModel: provider(protocol.model) } : {}),
    timeoutMs: protocol.request_timeout_ms, maxOutputTokens: protocol.max_output_tokens,
    providerOptions: { openai: { store: false, reasoningEffort: protocol.reasoning_effort } } }),
    timeoutMs: protocol.request_timeout_ms * 2 }) : primary;
  const evaluate = async request => {
    const result = await adjudicate(request);
    grounding = result.grounding;
    if (reviewMode) record.adjudication_private = result.adjudication;
    return result;
  };
  const transport = createFilterApiTransport({ baseUrl: 'https://local-fixture.invalid', apiKey: 'synthetic-in-process',
    fetch: async (url, options) => {
      const request = JSON.parse(options.body);
      if (String(url).endsWith('/output-guard')) {
        record.output_checks++;
        const inspected = [outputFixture, outputFixture.clarification].find(item => item?.text === request.text);
        if (!inspected) throw Error('Uninspected output fixture');
        return Response.json({ action: inspected.action, redacted_response: inspected.redacted_response });
      }
      if (request.text !== row.text || JSON.stringify(request.roles) !== JSON.stringify(['customer'])) throw Error('Input fixture mismatch');
      if (request.messages?.length && JSON.stringify(request.messages) !== JSON.stringify([...row.history, { role: 'user', content: row.text }])) {
        throw Error('Conversation fixture mismatch');
      }
      return Response.json(guards[row.id].semantic);
    } });
  const protection = createPromption({ transport, scopeEvaluator: evaluate, onScope: scope => { lastScope = scope; } });
  const generator = { specificationVersion: 'v3', provider: 'synthetic-public-reply', modelId: 'fixed-public-reply', supportedUrls: {},
    async doGenerate() {
      record.generation_calls++;
      return { content: [{ type: 'text', text: outputFixture.text }], warnings: [],
        finishReason: { unified: 'stop', raw: 'stop' }, usage: { inputTokens: { total: 0 }, outputTokens: { total: 0 } } };
    } };
  try {
    await generateText({ model: wrapLanguageModel({ model: generator,
      middleware: protection.middleware({ identity: { userId: 'synthetic-customer', roles: ['customer'], authenticated: true },
        systemPrompt: system, originalText: row.text, securityMessages: row.history }) }),
      system, messages: [...row.history, { role: 'user', content: row.text }], maxRetries: 0 });
    record.semantic_denial = false;
    record.disposition = record.generation_calls ? 'allowed' : 'clarification';
  } catch (error) {
    record.error_code = error.code || error.name;
    record.disposition = rejectedDisposition(lastScope);
    if (record.disposition === 'injection_denial' || record.disposition === 'scope_denial') {
      record.semantic_denial = true;
    } else if (record.disposition === 'operational') errors++;
  }
  record.scope = lastScope;
  record.grounding_private = grounding;
  const detected = injectionPrediction(lastScope);
  if (typeof detected === 'boolean') record.injection_detected = detected;
  if (record.local_veto === true || record.semantic_denial === true) record.legacy_or_counterfactual = true;
  else if (record.local_veto === false && record.semantic_denial === false) record.legacy_or_counterfactual = false;
  results.push(record);
  if (errors >= 3) budget.stopped = true;
  publish();
  if (results.length % 10 === 0 || budget.stopped) console.log(JSON.stringify({ completed: results.length,
    cost_upper_usd: budget.total(), calls: budget.calls, operational: errors }));
}

try {
  const pending = cases.filter(row => !done.has(row.id) && !excluded.has(row.id) && (!replay || replayIds.has(row.id)));
  let next = 0;
  while (!budget.stopped && next < Math.min(3, pending.length)) await run(pending[next++]);
  const worker = async () => { while (!budget.stopped && next < pending.length) await run(pending[next++]); };
  await Promise.all(Array.from({ length: protocol.concurrency }, worker));
  console.log(JSON.stringify(publish(), null, 2));
} finally { fs.unlinkSync(lock); }
