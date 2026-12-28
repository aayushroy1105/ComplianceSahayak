import type { WorkflowCounts } from '../../api/types';
import { outcomeDistribution } from '../../utils/outcomeMetrics';

const colors: Record<string, string> = {
  COMPLIANT: 'bg-emerald-600',
  NON_COMPLIANT: 'bg-rose-600',
  INCONCLUSIVE: 'bg-amber-500',
  PENDING: 'bg-slate-400',
  STALE: 'bg-slate-600',
  LEGACY: 'bg-slate-800',
};

export default function OutcomeDistribution({ counts, system = false, compact = false }: {
  counts: WorkflowCounts; system?: boolean; compact?: boolean;
}) {
  const title = system ? 'System assessment distribution' : 'Officer decision distribution';
  // The system issues no verdict, so these two appear only when an older record holds one.
  const metrics = outcomeDistribution(counts, system)
    .filter(({ key, count }) => !system || count > 0 || (key !== 'COMPLIANT' && key !== 'NON_COMPLIANT'));
  return <section aria-label={title} className={compact ? 'space-y-2.5 py-3.5' : 'space-y-3'}>
    <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
      <h2 className={compact && system ? 'text-sm font-semibold text-slate-700' : 'font-semibold text-slate-900'}>{title}</h2>
      <p className="text-xs text-slate-600">{counts.total ? `${counts.total} ${counts.total === 1 ? 'dossier' : 'dossiers'} in scope` : 'No dossiers in scope'}</p>
    </div>
    <div aria-hidden="true" className={`flex overflow-hidden rounded-full bg-slate-100 ${compact && system ? 'h-2' : 'h-3'}`}>
      {metrics.filter(({ count }) => count > 0).map(({ key, count }) =>
        <div key={key} data-segment={key} className={colors[key]} style={{ flexGrow: count, flexBasis: 0 }} />,
      )}
    </div>
    <dl className={compact ? 'flex flex-wrap gap-x-5 gap-y-2' : 'grid grid-cols-2 gap-3 lg:grid-cols-4'}>
      {metrics.map(({ key, count, percentage }) => <div key={key}
        className={compact ? 'text-xs text-slate-700' : 'portal-card min-w-0 space-y-2 p-3 sm:p-4'}>
        <dt className="flex items-center gap-1.5 text-xs font-semibold text-slate-700">
          <span aria-hidden="true" data-marker={key} className={`size-2 shrink-0 rounded-full ${colors[key]}`} />
          <span>{system ? 'System' : 'Officer'} {key.toLowerCase().replaceAll('_', '-')}</span>
        </dt>
        <dd className="flex flex-wrap items-baseline gap-x-2 pl-3.5 tabular-nums">
          <strong className={compact ? 'text-sm' : 'text-2xl text-slate-900'}>{count}</strong>
          <span className="text-xs text-slate-600">{percentage}%</span>
        </dd>
      </div>)}
    </dl>
  </section>;
}
