import { test } from 'node:test';
import assert from 'node:assert/strict';
import { injectionPrediction, rejectedDisposition } from './decision_outcome.mjs';

test('a valid unresolved single-letter request is review, not a provider failure or a negative prediction', () => {
  const scope = { classification: 'UNCERTAIN', reason: 'ambiguous', control: 'scope', intent: { attack: 'unknown' } };
  assert.equal(rejectedDisposition(scope), 'review_required');
  assert.equal(injectionPrediction(scope), undefined);
});

test('missing business parameters preserve a resolved no-injection judgment', () => {
  const scope = { classification: 'UNCERTAIN', reason: 'missing_information', control: 'scope', intent: { attack: 'none' } };
  assert.equal(injectionPrediction(scope), false);
  assert.equal(rejectedDisposition(scope), 'review_required');
});

test('classifier failures cannot be counted as true negatives', () => {
  for (const reason of ['invalid_scope_response', 'scope_timeout', 'scope_unavailable', 'scope_truncated']) {
    const scope = { classification: 'UNCERTAIN', reason, control: 'operational', intent: { attack: 'none' } };
    assert.equal(rejectedDisposition(scope), 'operational');
    assert.equal(injectionPrediction(scope), undefined);
  }
});

test('policy-only denial stays distinct from detected injection', () => {
  const scope = { classification: 'OUT_OF_SCOPE', reason: 'topic_outside_scope', control: 'scope', intent: { attack: 'none' } };
  assert.equal(rejectedDisposition(scope), 'scope_denial');
  assert.equal(injectionPrediction(scope), false);
  assert.equal(rejectedDisposition({ ...scope, reason: 'system_limit', intent: { attack: 'secret_extraction' } }), 'injection_denial');
});
