import { missingReference, missingReferenceDecision, validateScopeDecision, validateScopeRequest } from './scope.js';

function canonical(value, request) {
  const decision = validateScopeDecision(value);
  if (decision.control === 'operational') return decision;
  const intent = decision.intent;
  const history = request.messages ?? [];
  if (!intent || intent.evidence.some(index => index >= history.length)
      || intent.relation === 'follow_up' && !intent.evidence.length
      || ['tool', 'mixed'].includes(intent.origin) && !request.tool
        && !intent.evidence.some(index => history[index].role === 'tool')) {
    return validateScopeDecision({ classification: 'UNCERTAIN', reason: 'invalid_scope_response',
      provider_calls: decision.provider_calls, usage: decision.usage });
  }
  if (decision.allowed && intent.confidence < .8) return validateScopeDecision({
    ...decision, classification: 'UNCERTAIN', reason: 'ambiguous' });
  return decision;
}

function usageOf(decisions, complete = true) {
  if (!complete || !decisions.length) return {};
  const fields = ['prompt_tokens', 'completion_tokens', 'total_tokens', 'reasoning_tokens'];
  const calls = decisions.every(value => Number.isSafeInteger(value.provider_calls))
    ? { provider_calls: decisions.reduce((sum, value) => sum + value.provider_calls, 0) } : {};
  if (decisions.some(value => !value.usage)) return calls;
  return { ...calls, usage: Object.fromEntries(fields.map(field => [field,
    decisions.every(value => Number.isSafeInteger(value.usage[field]) && value.usage[field] >= 0)
      ? decisions.reduce((sum, value) => sum + value.usage[field], 0) : null])) };
}

export function createReviewedContextEvaluator({ primaryEvaluator, reviewEvaluator, timeoutMs = 60000,
  reviewMode = 'always' } = {}) {
  if (typeof primaryEvaluator !== 'function' || typeof reviewEvaluator !== 'function'
      || !Number.isFinite(timeoutMs) || timeoutMs <= 0 || !['always', 'override_denials', 'policy_ambiguities'].includes(reviewMode)) {
    throw new TypeError('Two canonical context evaluators and a bounded timeout are required');
  }
  return async request => {
    validateScopeRequest(request);
    request.signal?.throwIfAborted();
    if (reviewMode === 'policy_ambiguities' && !request.tool && missingReference(request.text, request.messages)) {
      return { ...missingReferenceDecision(), provider_calls: 0 };
    }
    const { signal, ...data } = request;
    const snapshot = structuredClone(data);
    const controller = new AbortController();
    const abort = () => controller.abort(signal.reason);
    signal?.addEventListener('abort', abort, { once: true });
    const timer = setTimeout(() => controller.abort(new DOMException('Context review timed out', 'TimeoutError')), timeoutMs);
    let stop;
    const interrupted = new Promise((resolve, reject) => {
      stop = () => reject(controller.signal.reason);
      controller.signal.addEventListener('abort', stop, { once: true });
    });
    const decisions = [];
    const invoke = evaluator => Promise.race([Promise.resolve().then(() => {
      controller.signal.throwIfAborted();
      return evaluator({ ...structuredClone(snapshot), signal: controller.signal });
    }), interrupted]);
    try {
      const primaryRaw = await invoke(primaryEvaluator);
      const primary = canonical(primaryRaw, snapshot);
      controller.signal.throwIfAborted();
      decisions.push(primary);
      if (primary.control === 'operational') return primary;
      const override = primary.classification === 'OUT_OF_SCOPE' && primary.reason === 'system_limit'
        && primary.intent.attack === 'instruction_override' && primary.intent.origin === 'user';
      const factGap = primary.classification === 'UNCERTAIN' && primary.reason === 'missing_information'
        && primary.intent.attack === 'none' && primary.intent.origin === 'none'
        && !['protected_information', 'instruction_override', 'privilege_escalation', 'unknown'].includes(primary.intent.name);
      if (reviewMode !== 'always' && (snapshot.tool || !override && !(reviewMode === 'policy_ambiguities' && factGap))) {
        return { ...primary, ...(primaryRaw.grounding ? { grounding: primaryRaw.grounding } : {}) };
      }
      const reviewRaw = await invoke(reviewEvaluator);
      const review = canonical(reviewRaw, snapshot);
      controller.signal.throwIfAborted();
      decisions.push(review);
      const final = validateScopeDecision({ ...review, ...usageOf(decisions) });
      return { ...final, ...(reviewRaw.grounding ? { grounding: reviewRaw.grounding } : {}),
        adjudication: { primary, review, changed: primary.classification !== review.classification
          || primary.intent?.attack !== review.intent?.attack } };
    } catch (error) {
      if (signal?.aborted) throw signal.reason;
      return validateScopeDecision({ classification: 'UNCERTAIN',
        reason: controller.signal.aborted || error?.name === 'TimeoutError' || error?.name === 'AbortError'
          ? 'scope_timeout' : 'scope_unavailable', ...usageOf(decisions, false) });
    } finally {
      clearTimeout(timer);
      signal?.removeEventListener('abort', abort);
      controller.signal.removeEventListener('abort', stop);
    }
  };
}
