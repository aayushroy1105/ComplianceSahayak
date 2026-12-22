import type { DecisionSummary } from '../../api/types';
import { assessmentLabel } from '../../utils/assessment';

const tones: Record<string, string> = {
  COMPLIANT: 'border-emerald-200 bg-emerald-50 text-emerald-800',
  NON_COMPLIANT: 'border-rose-200 bg-rose-50 text-rose-800',
  INCONCLUSIVE: 'border-amber-200 bg-amber-50 text-amber-900',
};

export default function InspectionOutcome({ item }: {
  item: DecisionSummary & { assessment_state?: string; compliance_status?: string | null };
}) {
  const decision = item.assessment_state === 'CURRENT' ? item.current_officer_decision : null;
  const system = assessmentLabel(item);
  const historical = item.historical_officer_decisions ?? 0;
  return <div className="space-y-1 text-xs">
    <div className="flex flex-wrap items-center gap-1.5">
      <span className="font-semibold">{decision ? 'Officer decision' : 'System assessment'}</span>
      <span className={`rounded-full border px-2 py-0.5 font-semibold ${tones[decision ?? system] ?? 'border-slate-200 bg-slate-100 text-slate-800'}`}>
        {(decision ?? system).replaceAll('_', '-')}
      </span>
    </div>
    <p className="text-slate-600">{decision ? `System assessment: ${system.replaceAll('_', '-')}` : 'Officer decision pending'}</p>
    {historical > 0 && <p className="text-slate-600">{historical} historical {historical === 1 ? 'decision' : 'decisions'}</p>}
  </div>;
}
