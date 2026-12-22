import OutcomeDistribution from '../../components/ui/OutcomeDistribution';
import InspectionOutcome from '../../components/ui/InspectionOutcome';
import { outcomeDistribution } from '../../utils/outcomeMetrics';
import { downloadCsv } from '../../utils/csv';
import { manufacturerLabel } from '../../utils/assessment';
import UnlockDossier from './UnlockDossier';
import { useAuth } from '../../contexts/AuthContext';
import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import Icon from '../../components/ui/Icon';
import { inspectionsApi } from '../../api/inspections';
import type { InspectionListItem, WorkflowCounts as Counts } from '../../api/types';

const OfficerDashboard: React.FC = () => {
  const {user} = useAuth();
  const [recentInspections, setRecentInspections] = useState<InspectionListItem[]>([]);
  const [counts, setCounts] = useState<Counts | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    const fetchDashboardData = async () => {
      try {
        setIsLoading(true);
        // Fetch recent list (for pending/recent) and get global total
        const recentRes = await inspectionsApi.getInspections({ page: 1, page_size: 5 });
        setRecentInspections(recentRes.items);

        setCounts(await inspectionsApi.getWorkflowCounts());
        setErrorMsg(null);
      } catch (err) {
        console.error('Failed to load dashboard data:', err);
        setErrorMsg('Failed to load dashboard metrics. Please try again later.');
      } finally {
        setIsLoading(false);
      }
    };
    fetchDashboardData();
  }, []);

  if (isLoading) {
    return (
      <div role="status" className="flex items-center justify-center h-64">
        <div className="flex flex-col items-center gap-3">
          <div className="w-8 h-8 border-4 border-slate-300 border-t-slate-800 rounded-full animate-spin"></div>
          <p className="text-sm font-medium text-slate-500">Loading Dashboard...</p>
        </div>
      </div>
    );
  }

  if (errorMsg) {
    return (
      <div role="alert" className="bg-red-50 text-red-800 p-6 rounded-lg text-sm border border-red-200 font-medium text-center">
        <p>{errorMsg}</p>
        <button className="portal-button mt-3" onClick={() => window.location.reload()}>Retry dashboard</button>
      </div>
    );
  }
  return (
    <>

      {/* PAGE TITLE & TOP ACTIONS */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <div className="flex items-center gap-3 flex-wrap">
            <h1 className="text-xl sm:text-2xl font-bold text-slate-900 tracking-tight">{user?.role === 'ADMIN' ? 'Inspection administration' : 'Inspections overview'}</h1>
          </div>
        </div>
        <div className="flex items-center gap-2 sm:gap-3 flex-wrap">
          <button onClick={() => window.location.reload()} className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-white border border-slate-200 text-slate-700 hover:bg-slate-50 text-xs font-medium shadow-sm transition-colors cursor-pointer">
            <Icon name="refresh" className="text-[16px] text-slate-500 transition-transform" />
            <span>Refresh</span>
          </button>
          <button 
            onClick={() => {
              if (!counts) return;
              downloadCsv('officer_dashboard_summary.csv', [
                ['Metric', 'Count', 'Percentage'],
                ['Total inspections', counts.total, counts.total ? '100%' : '0%'],
                ...[false, true].flatMap(system => outcomeDistribution(counts, system).map(({ key, count, percentage }) =>
                  [`${system ? 'System assessments' : 'Current officer decisions'}: ${key.toLowerCase().replaceAll('_', '-')}`, count, `${percentage}%`],
                )),
              ]);
            }} 
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-white border border-slate-200 text-slate-700 hover:bg-slate-50 text-xs font-medium cursor-pointer shadow-sm transition-colors" title="Export Dashboard Summary">
            <Icon name="download" className="text-[16px] text-slate-500" />
            <span>Export Summary</span>
          </button>
          <Link className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-medium shadow-sm transition-colors" to="/app/inspection/new">
            <Icon name="add" className="text-[16px]" />
            <span>New Inspection</span>
          </Link>
        </div>
      </div>

      {user?.role === 'ADMIN' && <p className="text-sm text-slate-600">Open an inspection dossier to review its assignment or transfer it to an active officer.</p>}
      {user?.role === 'OFFICER' && user.officer_profile && <UnlockDossier />}

      {counts && <div className="portal-card divide-y divide-slate-200 px-4 sm:px-5">
        <OutcomeDistribution counts={counts} compact />
        <OutcomeDistribution counts={counts} system compact />
      </div>}
      <div>
        {/* LEFT COLUMN: PENDING OFFICER REVIEW */}
        <div className="lg:col-span-8 bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="px-5 py-4 border-b border-slate-200 bg-slate-50/60 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <h2 className="text-sm sm:text-base font-bold text-slate-900">Recent Inspections</h2>
              <span className="px-2 py-0.5 rounded-full bg-slate-200 text-slate-700 text-xs font-semibold font-mono">{recentInspections.length} Items</span>
            </div>
            <div className="inline-flex p-1 bg-slate-200/70 rounded-lg text-xs font-medium text-slate-600 overflow-x-auto">
              <button className="px-3 py-1.5 rounded-md bg-white text-slate-900 font-semibold shadow-sm transition-colors shrink-0">Recent</button>
            </div>
          </div>
          
          <div className="divide-y divide-slate-100">
            {recentInspections.length === 0 ? (
              <div className="p-8 text-center text-sm text-slate-500">
                No recent inspections found.
              </div>
            ) : (
              recentInspections.map((insp) => (
                <div key={insp.id} className="p-5 hover:bg-slate-50/80 transition-colors">
                  <div className="flex flex-wrap items-center justify-between gap-4">
                    <div className="flex flex-col space-y-1.5 min-w-0 pr-2">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="font-mono text-xs font-bold text-slate-900 bg-slate-100 px-2 py-0.5 rounded border border-slate-200 shrink-0">
                          {insp.inspection_code}
                        </span>
                      </div>
                      <h3 className="font-semibold text-slate-900 text-sm leading-snug break-words">
                        {insp.product_name_ai || 'Unknown Product'}
                      </h3>
                      <InspectionOutcome item={insp} />
                      <div className="flex items-center gap-2 text-xs text-slate-500 flex-wrap">
                        <span className="text-slate-700 font-medium">{manufacturerLabel(insp.manufacturer_name, insp.manufacturer_source)}</span>
                        {insp.violation_count > 0 && (
                          <>
                            <span>•</span>
                            <span className="text-rose-600 font-medium">{insp.violation_count} Violations Detected</span>
                          </>
                        )}
                      </div>
                    </div>
                    <div className="flex items-center gap-3 shrink-0">
                      <span className="text-xs font-mono text-slate-400">
                        {insp.inspection_date ? new Date(insp.inspection_date).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : 'N/A'}
                      </span>
                      <Link to={`/app/inspection/${insp.id}`} className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-medium transition-colors shadow-sm">
                        <span>View Dossier</span>
                        <Icon name="arrow_forward" className="text-[14px]" />
                      </Link>
                    </div>
                  </div>
                </div>
              ))
            )}
          </div>
          
          <div className="px-5 py-4 bg-slate-50/80 border-t border-slate-200 flex flex-col sm:flex-row items-center justify-between gap-3">
            <span className="text-xs text-slate-500 text-center sm:text-left">Showing latest {recentInspections.length} active items</span>
            <div className="flex items-center gap-2">
              <Link to="/app/history" className="px-3.5 py-1.5 rounded-md bg-white border border-slate-200 text-slate-800 hover:bg-slate-50 text-xs font-semibold shadow-sm">View Full History</Link>
            </div>
          </div>
        </div>

      </div>
    </>
  );
};

export default OfficerDashboard;
