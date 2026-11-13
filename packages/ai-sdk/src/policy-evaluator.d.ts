import type { LanguageModel } from 'ai';
import type { ScopeEvaluator } from './index.js';

export function createPolicyContextEvaluator(options: {
  model: LanguageModel;
  reviewModel: LanguageModel;
  embeddedDataModel?: LanguageModel;
  timeoutMs?: number;
  maxOutputTokens?: number;
  minimumConfidence?: number;
  providerOptions?: Record<string, unknown>;
  reviewProviderOptions?: Record<string, unknown>;
}): ScopeEvaluator;
