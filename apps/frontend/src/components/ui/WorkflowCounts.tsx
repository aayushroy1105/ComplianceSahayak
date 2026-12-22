import type { WorkflowCounts as Counts } from '../../api/types';

export default function WorkflowCounts({ counts }: { counts: Counts }) {
  const { states, decisions } = counts;
  return <div className="space-y-1 text-sm text-slate-600">
    <p>System assessment: {states.PENDING ?? 0} pending · {states.CURRENT ?? 0} current · {states.STALE ?? 0} stale · {states.LEGACY ?? 0} legacy</p>
    <p>Current officer decisions: {decisions.COMPLIANT ?? 0} compliant · {decisions.NON_COMPLIANT ?? 0} non-compliant · {decisions.INCONCLUSIVE ?? 0} inconclusive</p>
    <p>{counts.dossiers_with_history} dossiers with historical decisions</p>
  </div>;
}
