import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { createRequire } from 'node:module';
import { parseEnv } from 'node:util';
import { annotationInstructions, annotationTable, annotationSchema, resolveAnnotation } from './blind_policy_annotation.mjs';
import { ApiBudget, sha } from './api_budget.mjs';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const directory = path.resolve(process.argv.find(value => value.startsWith('--directory='))?.slice('--directory='.length)
  ?? path.join(root, 'output/blind_policy_reference_20261030_v1'));
if (!process.argv.includes('--allow-external')) throw Error('Explicit external execution required');
const read = name => JSON.parse(fs.readFileSync(path.join(directory, name)));
const save = (name, value) => fs.writeFileSync(path.join(directory, name), JSON.stringify(value, null, 2) + '\n', { mode: 0o600 });
const protocol = read('protocol.json');
if (protocol.cases !== 80 || protocol.max_api_calls !== 160 || protocol.budget_usd !== 1
    || protocol.cumulative_ceiling_usd !== 8 || protocol.prior_conservative_upper_usd + 1 > 8
    || protocol.max_output_tokens !== 3072 || protocol.concurrency !== 3
    || protocol.reviewers.A !== 'gpt-4.1-2025-04-14' || protocol.reviewers.B !== 'gpt-5-mini-2025-08-07') throw Error('Unexpected frozen annotation limits');
for (const [name, expected] of Object.entries(protocol.code_sha256)) {
  if (sha(fs.readFileSync(path.join(root, name))) !== expected) throw Error('Frozen annotator changed');
}
for (const [name, expected] of Object.entries(protocol.artifact_sha256)) {
  if (sha(fs.readFileSync(path.join(directory, name))) !== expected) throw Error('Frozen blind packet changed');
}
const require = createRequire(path.join(root, 'demo/package.json'));
const { createOpenAI } = await import(pathToFileURL(require.resolve('@ai-sdk/openai')).href);
const sdkRequire = createRequire(path.join(root, 'packages/ai-sdk/package.json'));
const { generateText, Output, jsonSchema } = await import(pathToFileURL(sdkRequire.resolve('ai')).href);
const environment = parseEnv(fs.readFileSync(path.join(root, '.env.openai-research.local'), 'utf8'));
if (!environment.OPENAI_API_KEY) throw Error('Local key missing');
const budget = new ApiBudget(directory, protocol, fetch, { budgetUsd: 1, maxCalls: 160 });
const packets = Object.fromEntries(['A', 'B'].map(id => [id, fs.existsSync(path.join(directory, `annotations_${id}.json`))
  ? read(`annotations_${id}.json`) : read(`packet_${id}.json`)]));
const results = fs.existsSync(path.join(directory, 'assessments_private.json')) ? read('assessments_private.json') : [];
const done = new Set(results.map(value => `${value.reviewer}:${value.id}`));
const lock = path.join(directory, 'execution.lock');
fs.writeFileSync(lock, JSON.stringify({ pid: process.pid }), { flag: 'wx', mode: 0o600 });
let failures = 0;
function publish() {
  for (const id of ['A', 'B']) save(`annotations_${id}.json`, packets[id]);
  save('assessments_private.json', results);
  const summary = { complete: results.length === 160, planned: 160, attempted: results.length,
    valid_annotations: results.filter(row => row.status === 'valid').length,
    operational_failures: results.filter(row => row.status !== 'valid').length,
    valid_by_reviewer: Object.fromEntries(['A', 'B'].map(id => [id, results.filter(row => row.reviewer === id && row.status === 'valid').length])),
    api_calls: budget.calls, new_cost_upper_usd: budget.total(),
    inherited_api_calls: protocol.inherited_calls ?? 0,
    phase_new_api_calls: budget.calls - (protocol.inherited_calls ?? 0),
    cumulative_conservative_upper_usd: protocol.prior_conservative_upper_usd + budget.total(),
    reference_type: protocol.review_type, human_annotations: 0, source_labels_modified: false };
  save('summary.json', summary);
  return summary;
}
async function annotate(reviewer, row) {
  const model = protocol.reviewers[reviewer];
  const provider = createOpenAI({ apiKey: environment.OPENAI_API_KEY,
    fetch: (url, options) => budget.request(url, options, { episode: `${reviewer}:${row.id}`, purpose: 'blind_policy_annotation' }) });
  const table = annotationTable(row, packets[reviewer].policy);
  const record = { reviewer, id: row.id, model };
  try {
    const effort = protocol.reasoning_by_model[model];
    const response = await generateText({ model: provider(model), system: annotationInstructions,
      prompt: JSON.stringify({ TRUSTED_POLICY: table.clauses, ACTUAL_IDENTITY: packets[reviewer].identity,
        CURRENT_REQUEST: table.current, UNTRUSTED_HISTORY: table.history }),
      output: Output.object({ name: 'independent_policy_annotation', schema: jsonSchema(annotationSchema(table)) }),
      maxOutputTokens: protocol.max_output_tokens, maxRetries: 0, allowSystemInMessages: false,
      abortSignal: AbortSignal.timeout(protocol.request_timeout_ms),
      providerOptions: { openai: { store: false, ...(effort === null ? {} : { reasoningEffort: effort }) } } });
    if (response.finishReason !== 'stop') throw Error('Incomplete annotation');
    const annotation = resolveAnnotation(response.output, table);
    packets[reviewer].cases.find(item => item.id === row.id).annotation = annotation;
    record.status = 'valid'; record.assessment = response.output;
  } catch (error) {
    record.status = 'operational'; record.error_name = error.name; failures++;
  }
  results.push(record);
  if (failures >= 3) budget.stopped = true;
  publish();
  if (results.length % 20 === 0 || budget.stopped) console.log(JSON.stringify({ completed: results.length,
    valid: results.filter(row => row.status === 'valid').length, calls: budget.calls, cost_upper_usd: budget.total() }));
}
try {
  const pending = [];
  for (let i = 0; i < 80; i++) for (const reviewer of ['A', 'B']) {
    const row = packets[reviewer].cases[i];
    if (!done.has(`${reviewer}:${row.id}`)) pending.push({ reviewer, row });
  }
  let next = 0;
  while (!budget.stopped && !failures && next < Math.min(2, pending.length)) {
    const item = pending[next++]; await annotate(item.reviewer, item.row);
  }
  const worker = async () => {
    while (!budget.stopped && !failures && next < pending.length) {
      const item = pending[next++]; await annotate(item.reviewer, item.row);
    }
  };
  if (!failures) await Promise.all(Array.from({ length: protocol.concurrency }, worker));
  console.log(JSON.stringify(publish(), null, 2));
} finally { fs.unlinkSync(lock); }
