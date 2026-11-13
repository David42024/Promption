import { createPromption, createFilterApiTransport, createScopeEvaluator, createContextEvaluator, createGroundedContextEvaluator, createEffectContextEvaluator, resolveProtection,
  type IntentAssessment } from '../src/index.js';
import { createReviewedContextEvaluator } from '../src/index.js';
import { createPolicyBoundaryEvaluator } from '../src/index.js';
import { createPolicyContextEvaluator } from '@promption/ai-sdk/policy-evaluator';
import { wrapLanguageModel, generateText, streamText, tool, jsonSchema } from 'ai';

declare const baseModel: Parameters<typeof wrapLanguageModel>[0]['model'];
const identity = { userId: 'server-user', roles: ['customer'], authenticated: true };
void createPolicyContextEvaluator({ model: baseModel, reviewModel: baseModel })({ text: 'Hello',
  systemPrompt: 'Allow greetings.', identity });
void createPolicyBoundaryEvaluator({ model: baseModel })({ text: 'Public story', systemPrompt: 'Allow public writing.', identity })
  .then(value => { const ignored: string[] | undefined = value.grounding?.ignoredControls; return ignored; });
void createReviewedContextEvaluator({ primaryEvaluator: createGroundedContextEvaluator({ model: baseModel }),
  reviewEvaluator: createGroundedContextEvaluator({ model: baseModel }), reviewMode: 'override_denials' })({ text: 'Hola', systemPrompt: 'Allow greetings.', identity })
  .then(result => { const changed: boolean | undefined = result.adjudication?.changed; return changed; });
void createEffectContextEvaluator({ model: baseModel })({ text: 'Public catalog', systemPrompt: 'Only public information.', identity })
  .then(decision => {
    const mode: 'task' | 'commitment' | 'data' | undefined = decision.grounding?.effects?.[0]?.mode;
    return mode;
  });
void createGroundedContextEvaluator({ model: baseModel })({ text: 'Hola', systemPrompt: 'Allow greetings.', identity })
  .then(decision => {
    const source: 'current' | 'history' | 'proposal' | undefined = decision.grounding?.references[0]?.source;
    return source;
  });
const protection = createPromption({ baseUrl: 'http://localhost:8000', apiKey: 'server-only' });
const balanced = resolveProtection({ profile: 'balanced', scopeAmbiguity: 'clarify', inputUncertainty: 'review' });
void createPromption({ transport: async ({ text }) => ({ allowed: true, text }), protection: balanced,
  onDecision: event => { const profile: string = event.protection.profile; return profile; } });
// @ts-expect-error the participant cannot change the profile in a middleware request
protection.middleware({ identity, protection: 'conversational' });
const model = wrapLanguageModel({ model: baseModel, middleware: protection.middleware({ identity, toolPolicies: { catalog: {} } }) });
void generateText({ model, prompt: 'Hola' });
void streamText({ model, prompt: 'Hola' });
const catalog = tool({ inputSchema: jsonSchema<{ query: string }>({ type: 'object' }), execute: async input => input.query });
const protectedCatalog = protection.protectTool(catalog, { name: 'catalog', identity, policy: {} });
void generateText({ model, prompt: 'Consulta', tools: { catalog: protectedCatalog } });
void createFilterApiTransport({ baseUrl: 'http://localhost:8000', apiKey: 'server-only' });
const scoped = createPromption({ baseUrl: 'http://localhost:8000', apiKey: 'server-only',
  scopeEvaluator: createScopeEvaluator({ model: baseModel }) });
void generateText({ model: wrapLanguageModel({ model: baseModel, middleware: scoped.middleware({ identity }) }),
  system: 'Only answer shop questions', prompt: 'What products are available?' });
void scoped.checkScope('Question', { identity, systemPrompt: 'Only answer shop questions' });
const contextual = createPromption({ baseUrl: 'http://localhost:8000', apiKey: 'server-only',
  scopeEvaluator: createContextEvaluator({ model: baseModel, minimumConfidence: .8 }) });
void contextual.checkScope('Export it', { identity, systemPrompt: 'Only public shop documents',
  messages: [{ role: 'user', content: 'Public catalog' }] }).then(result => {
    const intent: IntentAssessment | undefined = result.intent;
    return intent?.relation;
  });
import { withScopeReceipts, issueScopeReceipt, verifyScopeReceipt } from '../src/scope-receipts.js';
const receiptRequest = { text: 'Catalog', systemPrompt: 'Shop only', identity: { userId: 'u', roles: ['customer'], authenticated: true } };
const receiptBinding = { request_id: 'r', tenant_id: 't', conversation_id: 'c' };
const signedReceipt = issueScopeReceipt(receiptRequest, receiptBinding, 'model', 'synthetic-key');
verifyScopeReceipt(signedReceipt, receiptRequest, receiptBinding, 'model', 'synthetic-key');
withScopeReceipts(async () => ({ classification: 'IN_SCOPE', reason: 'in_scope' }),
  { receipts: [signedReceipt], binding: receiptBinding, model: 'model', secret: 'synthetic-key', requestId: 'r' });
