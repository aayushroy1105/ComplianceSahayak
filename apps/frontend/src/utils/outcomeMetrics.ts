import type { InspectionListItem, WorkflowCounts } from '../api/types';

const decisions = ['COMPLIANT', 'NON_COMPLIANT', 'INCONCLUSIVE'] as const;
const systemStates = ['PENDING', 'STALE', 'LEGACY'] as const;

export function officerOutcome(item: Pick<InspectionListItem, 'assessment_state' | 'current_officer_decision'>) {
  const outcome = item.current_officer_decision;
  return item.assessment_state === 'CURRENT' && decisions.some(value => value === outcome) ? outcome! : 'PENDING';
}

export function systemOutcome(item: Pick<InspectionListItem, 'assessment_state' | 'compliance_status'>) {
  if (item.assessment_state === 'CURRENT' && decisions.some(value => value === item.compliance_status)) {
    return item.compliance_status!;
  }
  return item.assessment_state === 'STALE' || item.assessment_state === 'LEGACY' ? item.assessment_state : 'PENDING';
}

export function countOutcomes(items: InspectionListItem[]): WorkflowCounts {
  const counts: WorkflowCounts = { total: items.length, states: {}, assessments: {}, decisions: {}, dossiers_with_history: 0 };
  for (const item of items) {
    const officer = officerOutcome(item);
    const system = systemOutcome(item);
    const group = decisions.some(value => value === system) ? counts.assessments : counts.states;
    group[system] = (group[system] ?? 0) + 1;
    if (officer !== 'PENDING') counts.decisions[officer] = (counts.decisions[officer] ?? 0) + 1;
    if (item.historical_officer_decisions) counts.dossiers_with_history++;
  }
  return counts;
}

export function outcomeDistribution(counts: WorkflowCounts, system: boolean) {
  const source = system ? counts.assessments : counts.decisions;
  const current = decisions.reduce((sum, key) => sum + (source[key] ?? 0), 0);
  const pending = counts.total - current - (system ? (counts.states.STALE ?? 0) + (counts.states.LEGACY ?? 0) : 0);
  const keys = system ? [...decisions, ...systemStates] : [...decisions, 'PENDING'];
  return keys.map(key => {
    const count = key === 'PENDING' ? pending : (source[key] ?? counts.states[key] ?? 0);
    return { key, count, percentage: counts.total ? (count / counts.total * 100).toFixed(1) : '0.0' };
  });
}
