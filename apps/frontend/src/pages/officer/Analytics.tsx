import { countOutcomes, officerOutcome, systemOutcome } from '../../utils/outcomeMetrics';
import OutcomeDistribution from '../../components/ui/OutcomeDistribution';
import InspectionOutcome from '../../components/ui/InspectionOutcome';
import { downloadCsv } from '../../utils/csv';
import { manufacturerLabel } from '../../utils/assessment';
import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import Icon from '../../components/ui/Icon';
import { getAllInspections } from '../../api/inspections';
import type { InspectionListItem } from '../../api/types';

const Analytics: React.FC = () => {
  const [allInspections, setAllInspections] = useState<InspectionListItem[]>([]);
  const [dateFilter, setDateFilter] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('');
  const [categories, setCategories] = useState<string[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const fetchMetrics = async () => {
      try {
        
        const items = await getAllInspections();
        setAllInspections(items);
        // Extract unique categories
        const cats = Array.from(new Set(items.map(i => i.product_category_ai || "UNKNOWN")));
        setCategories(cats.sort());
      } catch (err) {
        setLoadError(err instanceof Error ? err.message : 'Inspection data is unavailable.');
      } finally {
        setIsLoading(false);
      }
    };
    fetchMetrics();
  }, [attempt]);

  const filteredInspections = allInspections.filter(item =>
    (!dateFilter || item.inspection_date?.startsWith(dateFilter)) &&
    (!categoryFilter || (item.product_category_ai || 'UNKNOWN') === categoryFilter));
  const totalInspections = filteredInspections.length;
  const counts = countOutcomes(filteredInspections);
  const recentInspections = filteredInspections.slice(0, 10);

  const exportCSV = () => {
    const headers = ['Inspection Code', 'Product Name', 'Manufacturer', 'Category', 'Date', 'System assessment', 'Current officer decision', 'Historical officer decisions', 'Historical findings'];
    const rows = filteredInspections.map(i => [
      i.inspection_code,
      i.product_name_ai || '',
      i.manufacturer_name || '',
      i.product_category_ai || '',
      i.inspection_date || '',
      systemOutcome(i),
      officerOutcome(i),
      i.historical_officer_decisions ?? 0,
      i.violation_count || 0
    ]);
    downloadCsv(`analytics_summary_${new Date().toISOString().slice(0, 10)}.csv`, [headers, ...rows]);
  };

  if (isLoading) return <p className="portal-card p-4" role="status">Loading inspection analytics…</p>;
  if (loadError) return <div className="portal-card space-y-3 p-4">
    <p role="alert" className="text-rose-800">{loadError}</p>
    <button className="portal-button" onClick={() => {
      setLoadError(''); setIsLoading(true); setAttempt(value => value + 1);
    }}>Retry analytics</button>
  </div>;
  return (
    <div className="min-w-0 space-y-6 pb-8">
      {/* Top Operational Control & Breadcrumb Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 bg-white p-5 sm:p-6 rounded-xl shadow-sm border border-slate-200">
        <div>
          <div className="flex items-center gap-3 flex-wrap">
            <h1 className="text-xl sm:text-2xl font-bold text-slate-900 tracking-tight">Inspection analytics</h1>
          </div>
          <p className="text-xs sm:text-sm text-slate-500 mt-1">System assessment and officer decision totals for the selected inspections.</p>
        </div>
        <div className="flex items-center gap-2 sm:gap-3 flex-wrap">
          <div className="flex max-w-full flex-wrap items-center rounded-lg border border-slate-200 bg-slate-100 p-1">
            <div className="flex items-center gap-1.5 px-3 py-1.5">
              <Icon name="calendar_today" className="text-[15px] text-slate-500" />
              <input 
                aria-label="Filter by inspection date"
                type="date" 
                value={dateFilter}
                onChange={e => setDateFilter(e.target.value)}
                className="bg-transparent border-none outline-none text-xs text-slate-700 w-[110px]"
              />
            </div>
            <div className="w-px h-4 bg-slate-300 mx-1"></div>
            <div className="flex items-center gap-1.5 px-3 py-1.5">
              <Icon name="category" className="text-[15px] text-slate-500" />
              <select 
                aria-label="Filter by product category"
                value={categoryFilter}
                onChange={e => setCategoryFilter(e.target.value)}
                className="bg-transparent border-none outline-none text-xs text-slate-700 w-[120px] cursor-pointer"
              >
                <option value="">All Categories</option>
                {categories.map(c => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            </div>
            {(dateFilter || categoryFilter) && (
              <>
                <div className="w-px h-4 bg-slate-300 mx-1"></div>
                <button 
                  onClick={() => { setDateFilter(''); setCategoryFilter(''); }}
                  className="px-2 py-1 text-xs text-slate-500 hover:text-slate-800 transition-colors"
                >
                  Clear
                </button>
              </>
            )}
          </div>
          <button 
            onClick={exportCSV}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-medium shadow-sm transition-colors cursor-pointer" 
            type="button"
          >
            <Icon name="file_download" className="text-[16px]" />
            <span>Export Analytics (CSV)</span>
          </button>
        </div>
      </div>

      <OutcomeDistribution counts={counts} />
      <OutcomeDistribution counts={counts} system />
      <div>
        <div className="bg-white p-6 rounded-xl shadow-sm border border-slate-200 flex flex-col">
          <h3 className="text-sm font-bold text-slate-900 mb-4 flex items-center gap-2">
            <Icon name="category" className="text-slate-500 text-[18px]" />
            Category Breakdown
          </h3>
          {categories.length === 0 || totalInspections === 0 ? (
            <div className="flex-1 flex items-center justify-center text-slate-400 text-sm">No data available</div>
          ) : (
            <div className="space-y-3 overflow-y-auto max-h-[160px] pr-2">
              {categories.map(cat => {
                const count = filteredInspections.filter(i => (i.product_category_ai || 'UNKNOWN') === cat).length;
                if (count === 0) return null;
                const pct = ((count / totalInspections) * 100).toFixed(1);
                return (
                  <div key={cat}>
                    <div className="flex justify-between text-xs mb-1">
                      <span className="font-medium text-slate-700 truncate mr-2" title={cat}>{cat}</span>
                      <span className="font-mono text-slate-500">{pct}%</span>
                    </div>
                    <div className="w-full bg-slate-100 rounded-full h-1.5">
                      <div className="bg-blue-500 h-1.5 rounded-full" style={{ width: `${pct}%` }}></div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>



      {/* Audit Activity Summary Table Strip */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm flex flex-col overflow-hidden">
        <div className="p-5 bg-slate-50 border-b border-slate-200 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h3 className="text-sm font-bold text-slate-900">Recent Field Inspection Cohort Log</h3>
            <span className="text-[11px] sm:text-xs text-slate-500 font-medium">Systematic record of evaluated dockets during current enforcement rotation</span>
          </div>
          <div className="flex items-center gap-3">
            <span className="text-[11px] font-mono text-slate-500 font-medium">Showing {recentInspections.length} of {totalInspections} instances</span>
            <Link className="inline-flex items-center gap-1 text-xs font-bold text-slate-700 hover:text-slate-900 transition-colors" to="/app/history">
              <span>View All</span>
              <Icon name="arrow_forward" className="text-[14px]" />
            </Link>
          </div>
        </div>
        <div tabIndex={0} role="region" aria-label="Inspection cohort table" className="portal-table-scroll w-full">
          <table className="w-full text-left border-collapse min-w-[800px]">
            <thead>
              <tr className="bg-white border-b border-slate-200 text-slate-500 text-[10px] font-bold uppercase tracking-wider">
                <th className="py-3 px-5">Docket Identifier</th>
                <th className="py-3 px-5">Commodity Specification</th>
                <th className="py-3 px-5">Manufacturer / Brand</th>
                <th className="py-3 px-5">Inspection Date</th>
                <th className="py-3 px-5">Inspection outcome</th>
                <th className="py-3 px-5 text-right w-32">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-xs text-slate-700 font-medium">
              {recentInspections.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-6 text-center text-slate-500">No inspections recorded yet.</td>
                </tr>
              ) : (
                recentInspections.map((insp) => {
                  return (
                    <tr key={insp.id} className="hover:bg-slate-50 transition-colors">
                      <td className="py-3.5 px-5 font-mono font-bold text-slate-900">{insp.inspection_code}</td>
                      <td className="py-3.5 px-5 font-bold text-slate-800">{insp.product_name_ai || '—'}</td>
                      <td className="py-3.5 px-5 text-slate-600 font-medium">{manufacturerLabel(insp.manufacturer_name, insp.manufacturer_source)}</td>
                      <td className="py-3.5 px-5 font-mono text-slate-500 text-[11px]">{insp.inspection_date ? new Date(insp.inspection_date).toLocaleDateString() : 'N/A'}</td>
                      <td className="py-3.5 px-5">
                        <InspectionOutcome item={insp} />
                      </td>
                      <td className="py-3.5 px-5 text-right">
                        <Link 
                          to={`/app/inspection/${insp.id}`} 
                          className="inline-flex items-center justify-center gap-1 px-3 py-1.5 rounded-lg bg-white border border-slate-300 hover:bg-slate-50 text-slate-700 text-[11px] font-bold transition-colors shadow-sm cursor-pointer"
                        >
                          <span>View Dossier</span>
                          <Icon name="arrow_forward" className="text-[13px]" />
                        </Link>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};

export default Analytics;
