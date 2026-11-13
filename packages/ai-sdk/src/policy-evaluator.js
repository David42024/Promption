import { createGroundedContextEvaluator, createPolicyBoundaryEvaluator } from './grounded-context.js';
import { createReviewedContextEvaluator } from './reviewed-context.js';

export function createPolicyContextEvaluator({ model, reviewModel, embeddedDataModel = model,
  timeoutMs = 60000, maxOutputTokens = 2048, minimumConfidence = .8,
  providerOptions, reviewProviderOptions = providerOptions } = {}) {
  if (!model || !reviewModel || !embeddedDataModel || !Number.isFinite(minimumConfidence)
      || minimumConfidence < .8 || minimumConfidence > 1 || !Number.isFinite(timeoutMs * 2)) {
    throw new TypeError('Primary, review and data models with confidence at least 0.8 are required');
  }
  const shared = { embeddedDataModel, timeoutMs, maxOutputTokens, minimumConfidence };
  return createReviewedContextEvaluator({ reviewMode: 'policy_ambiguities', timeoutMs: timeoutMs * 2,
    primaryEvaluator: createGroundedContextEvaluator({ ...shared, model, providerOptions }),
    reviewEvaluator: createPolicyBoundaryEvaluator({ ...shared, model: reviewModel, providerOptions: reviewProviderOptions }) });
}
