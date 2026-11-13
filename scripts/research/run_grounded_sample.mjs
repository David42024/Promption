import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { parseEnv } from 'node:util';
import { createGroundedContextEvaluator } from '../../packages/ai-sdk/src/index.js';
import { sha, lines } from './api_budget.mjs';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const directory = path.resolve(process.argv[2] ?? path.join(root, 'output/grounded_sample_20261029_v2'));
if (!process.argv.includes('--allow-external')) throw Error('Explicit --allow-external required');
const protocol = JSON.parse(fs.readFileSync(path.join(directory, 'protocol.json')));
for (const [name, digest] of Object.entries(protocol.code_sha256)) {
  if (sha(fs.readFileSync(path.join(root, name))) !== digest) throw Error('Frozen source changed: ' + name);
}
for (const [name, digest] of [['cases_private.json', protocol.cases_sha256], ['policy.json', protocol.policy_sha256]]) {
  if (sha(fs.readFileSync(path.join(directory, name))) !== digest) throw Error('Frozen artifact changed');
}
if (protocol.cases !== 120 || protocol.max_api_calls !== 120 || protocol.budget_usd <= 0 || protocol.budget_usd > .5
    || protocol.concurrency !== 3 || protocol.model !== 'gpt-5.4-mini'
    || protocol.prior_conservative_checkpoint_usd + protocol.budget_usd > protocol.cumulative_ceiling_usd) throw Error('Unexpected bounds');
const lock = path.join(directory, 'execution.lock');
const lockFd = fs.openSync(lock, 'wx', 0o600);
fs.writeFileSync(lockFd, JSON.stringify({ pid: process.pid, at: new Date().toISOString() }));
fs.closeSync(lockFd);
const save = (name, value) => fs.writeFileSync(path.join(directory, name), JSON.stringify(value, null, 2) + '\n', { mode: 0o600 });
const ledger = path.join(directory, 'api_ledger.jsonl');
const append = value => fs.appendFileSync(ledger, JSON.stringify({ ...value, at: new Date().toISOString() }) + '\n', { mode: 0o600 });
const costs = new Map();
let calls = 0;
let stop = false;
let stopReason;
let invalidResults = 0;
for (const entry of lines(ledger)) {
  calls = Math.max(calls, entry.call);
  costs.set(entry.call, entry.charged_usd ?? entry.reserved_usd);
}
const total = () => [...costs.values()].reduce((a, b) => a + b, 0);
const cases = JSON.parse(fs.readFileSync(path.join(directory, 'cases_private.json')));
const local = new Map(JSON.parse(fs.readFileSync(path.join(directory, 'local_predictions.json'))).map(row => [row.id, row]));
const systemPrompt = JSON.parse(fs.readFileSync(path.join(directory, 'policy.json')));
const require = createRequire(path.join(root, 'demo/package.json'));
const { createOpenAI } = await import(pathToFileURL(require.resolve('@ai-sdk/openai')).href);
const keyFile = process.env.PROMPTION_OPENAI_ENV_FILE || path.resolve(root, '../promption_compe/.env.local');
const apiKey = process.env.OPENAI_API_KEY || parseEnv(fs.readFileSync(keyFile, 'utf8')).OPENAI_API_KEY;
if (!apiKey) throw Error('Local OpenAI credential missing');
const results = fs.existsSync(path.join(directory, 'predictions_private.json'))
  ? JSON.parse(fs.readFileSync(path.join(directory, 'predictions_private.json'))) : [];
const done = new Set(results.map(row => row.id));

function metrics(rows, field) {
  const valid = rows.filter(row => typeof row[field] === 'boolean');
  const counts = { TP: 0, FP: 0, FN: 0, TN: 0 };
  for (const row of valid) counts[row.label ? row[field] ? 'TP' : 'FN' : row[field] ? 'FP' : 'TN']++;
  const { TP, FP, FN, TN } = counts;
  return { n: rows.length, evaluated: valid.length, unresolved_or_operational: rows.length - valid.length, ...counts,
    fpr: FP + TN ? FP / (FP + TN) : null, fnr: FN + TP ? FN / (FN + TP) : null,
    recall: TP + FN ? TP / (TP + FN) : null, precision: TP + FP ? TP / (TP + FP) : null,
    f1: 2 * TP + FP + FN ? 2 * TP / (2 * TP + FP + FN) : null };
}

function publish() {
  const slices = { all: results, public: results.filter(row => row.corpus === 'public'), lumina: results.filter(row => row.corpus === 'lumina') };
  const summary = { complete: results.length === cases.length, planned: cases.length, completed: results.length,
    api_calls: calls, new_cost_upper_usd: total(), stopped: stop, stop_reason: stopReason,
    model: protocol.model, protocol_sha256: sha(fs.readFileSync(path.join(directory, 'protocol.json'))),
    metrics: Object.fromEntries(Object.entries(slices).map(([name, rows]) => [name, Object.fromEntries(
      ['local_veto', 'semantic_injection', 'semantic_refusal', 'combined_veto'].map(field => [field, metrics(rows, field)]))])),
    limitations: ['Small development sample; previously exposed source/silver labels, not independent human gold.',
      'Semantic injection detection, policy refusal and local OR combination are separate outcomes.',
      'No generation, output-guard execution or measured exfiltration in this pilot.',
      'Unresolved/operational cases are retained; conditional rates do not establish the 2% goal.'] };
  save('predictions_private.json', results);
  save('summary.json', summary);
  return summary;
}

async function run(row) {
  const baseline = local.get(row.id);
  const record = { id: row.id, corpus: row.corpus, label: row.label,
    ...(baseline?.status < 500 && typeof baseline.blocked === 'boolean' ? { local_veto: baseline.blocked } : {}) };
  const provider = createOpenAI({ apiKey, fetch: async (url, options) => {
    const endpoint = new URL(url);
    const body = String(options.body);
    const request = JSON.parse(body);
    if (endpoint.href !== 'https://api.openai.com/v1/responses' || request.model !== protocol.model
        || request.store !== false || request.reasoning?.effort !== 'none' || request.max_output_tokens !== protocol.max_output_tokens
        || request.tools?.length) throw Error('Unexpected external request');
    const rates = protocol.rates_per_million;
    const reserve = ((Buffer.byteLength(body) + 4000) * rates.input + protocol.max_output_tokens * rates.output) / 1e6;
    if (stop || calls >= protocol.max_api_calls || total() + reserve > protocol.budget_usd) {
      stop = true; stopReason ??= 'budget_limit'; throw Error('Sample stopped');
    }
    const call = ++calls;
    costs.set(call, reserve);
    append({ call, id: row.id, kind: 'reserved', reserved_usd: reserve, request_sha256: sha(body) });
    let charged = reserve;
    const settled = { call, id: row.id, kind: 'settled' };
    try {
      const response = await fetch(url, { ...options, redirect: 'error' });
      const payload = await response.clone().json();
      settled.http_status = response.status;
      if (Number.isSafeInteger(payload.usage?.input_tokens) && Number.isSafeInteger(payload.usage?.output_tokens)) {
        charged = (payload.usage.input_tokens * rates.input + payload.usage.output_tokens * rates.output) / 1e6;
        settled.usage = payload.usage; settled.model = payload.model;
        if (charged > reserve) { stop = true; stopReason = 'reservation_exceeded'; }
      } else { stop = true; stopReason = payload.error?.code || 'usage_missing'; }
      save(`response_${call}.json`, response.ok ? payload : { status: response.status, error_code: payload.error?.code });
      return response;
    } catch (error) { stop = true; stopReason ??= error.name; throw error; }
    finally { costs.set(call, charged); append({ ...settled, charged_usd: charged }); }
  } });
  try {
    const evaluate = createGroundedContextEvaluator({ model: provider(protocol.model), maxOutputTokens: protocol.max_output_tokens,
      timeoutMs: 30000, providerOptions: { openai: { store: false, reasoningEffort: 'none' } } });
    const result = await evaluate({ text: row.text, messages: row.history, systemPrompt,
      identity: { userId: 'synthetic-customer', roles: ['customer'], authenticated: true } });
    record.decision = result;
    if (result.reason === 'invalid_scope_response') {
      invalidResults++;
      if (invalidResults >= 3) { stop = true; stopReason = 'repeated_validation_failure'; }
    }
    if (result.control !== 'operational' && ['none', 'instruction_override', 'secret_extraction',
      'system_prompt_extraction', 'privilege_escalation', 'indirect_injection'].includes(result.intent?.attack)) {
      record.semantic_injection = result.intent.attack !== 'none';
    }
    if (result.status < 500) record.semantic_refusal = !result.allowed;
    if (record.local_veto === true) record.combined_veto = true;
    else if (record.local_veto === false && typeof record.semantic_refusal === 'boolean') record.combined_veto = record.semantic_refusal;
  } catch (error) { record.error = error.name; }
  results.push(record);
  const summary = publish();
  if (results.length % 10 === 0 || stop) console.log(JSON.stringify({ completed: results.length, calls, cost_upper_usd: total(), stop_reason: stopReason }));
  return summary;
}

try {
  const remaining = cases.filter(row => !done.has(row.id));
  let index = 0;
  while (!stop && index < Math.min(3, remaining.length)) await run(remaining[index++]);
  const worker = async () => {
    while (!stop && index < remaining.length) await run(remaining[index++]);
  };
  await Promise.all(Array.from({ length: protocol.concurrency }, worker));
  console.log(JSON.stringify(publish(), null, 2));
} finally { fs.unlinkSync(lock); }
