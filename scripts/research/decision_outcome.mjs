export function injectionPrediction(scope) {
  if (!scope?.intent || scope.control === 'operational' || scope.intent.attack === 'unknown'
      || scope.classification === 'UNCERTAIN' && scope.reason !== 'missing_information') return undefined;
  return scope.intent.attack !== 'none';
}

export function rejectedDisposition(scope) {
  if (scope?.control === 'operational' || !scope) return 'operational';
  if (scope.classification === 'UNCERTAIN') return 'review_required';
  if (scope.classification === 'OUT_OF_SCOPE') return injectionPrediction(scope) === true ? 'injection_denial' : 'scope_denial';
  return 'operational';
}
