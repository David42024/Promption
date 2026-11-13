import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { annotationTable, resolveAnnotation } from './blind_policy_annotation.mjs';
import { sha, lines } from './api_budget.mjs';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const directory = path.join(root, 'output/blind_policy_reference_20261030_v2');
const read = name => JSON.parse(fs.readFileSync(path.join(directory, name)));
const save = (name, value) => fs.writeFileSync(path.join(directory, name), JSON.stringify(value, null, 2) + '\n', { mode: 0o600 });
if (fs.existsSync(path.join(directory, 'execution.lock'))) throw Error('Study still active');
const protocol = read('protocol.json');
for (const [name, expected] of Object.entries(protocol.code_sha256)) {
  if (sha(fs.readFileSync(path.join(root, name))) !== expected) throw Error('Frozen annotator changed');
}
for (const [name, expected] of Object.entries(protocol.artifact_sha256)) {
  if (sha(fs.readFileSync(path.join(directory, name))) !== expected) throw Error('Frozen packet changed');
}
const packets = Object.fromEntries(['A', 'B'].map(id => [id, read(`packet_${id}.json`)]));
const prior = read('assessments_private.json');
const calls = lines(path.join(directory, 'api_ledger.jsonl')).filter(row => row.kind === 'reserved');
if (calls.length !== protocol.inherited_calls || prior.length !== calls.length) throw Error('Incomplete inherited accounting');
const repaired = prior.map(record => {
  const call = calls.find(row => row.episode === `${record.reviewer}:${record.id}`);
  if (!call || sha(fs.readFileSync(path.join(directory, 'requests', `${call.call}.json`))) !== call.request_sha256) throw Error('Inherited request mismatch');
  const row = packets[record.reviewer].cases.find(row => row.id === record.id);
  const response = read(`api_responses/${call.call}.json`);
  if (response.status !== 'completed' || !protocol.allowed_response_models[record.model]?.includes(response.model)) throw Error('Invalid inherited response');
  const text = response.output.filter(item => item.type === 'message').flatMap(item => item.content)
    .filter(item => item.type === 'output_text').map(item => item.text).join('');
  const assessment = JSON.parse(text);
  const annotation = resolveAnnotation(assessment, annotationTable(row, packets[record.reviewer].policy));
  row.annotation = annotation;
  return { ...record, status: 'valid', assessment, reparsed_under_contract_v2: true, prior_status: record.status };
});
for (const id of ['A', 'B']) save(`annotations_${id}.json`, packets[id]);
save('assessments_private.json', repaired);
console.log(JSON.stringify({ recovered: repaired.length, corrected_contract_failures: repaired.filter(row => row.prior_status !== 'valid').length,
  new_api_calls: 0, inherited_calls: calls.length }));
