import type { DecisionSummary } from '../api/types';

export function assessmentLabel(item: { assessment_state?: string; compliance_status?: string | null }) {
  if (item.assessment_state === 'CURRENT') return item.compliance_status ?? 'INCONCLUSIVE';
  if (item.assessment_state === 'LEGACY') return 'LEGACY ASSESSMENT';
  if (item.assessment_state === 'STALE') return 'REASSESSMENT REQUIRED';
  return 'PENDING';
}

export function decisionLabel(item: DecisionSummary) {
  const current = item.current_officer_decision?.replaceAll('_', ' ');
  const historical = item.historical_officer_decisions ?? 0;
  return [
    current ? `Officer decision: ${current}` : 'Officer decision pending',
    historical ? `${historical} historical ${historical === 1 ? 'decision' : 'decisions'}` : null,
  ].filter(Boolean).join(' · ');
}

export function manufacturerLabel(name?: string | null, source?: string | null) {
  if (!name) return 'Manufacturer unrecorded';
  if (source === 'OCR') return name + ' (extracted, unconfirmed)';
  if (source === 'OFFICER') return name + ' (officer entry)';
  return name;
}
