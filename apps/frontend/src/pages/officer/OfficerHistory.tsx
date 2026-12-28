import { officerOutcome, systemOutcome } from '../../utils/outcomeMetrics';
import InspectionOutcome from '../../components/ui/InspectionOutcome';
import { downloadCsv } from '../../utils/csv';
import { manufacturerLabel } from '../../utils/assessment';
import React, { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import Icon from '../../components/ui/Icon';
import { getAllInspections, inspectionsApi } from '../../api/inspections';
import type { InspectionListItem } from '../../api/types';

const OfficerHistory: React.FC = () => {
  const [inspections, setInspections] = useState<InspectionListItem[]>([]);
  const [currentPage, setCurrentPage] = useState(1);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('ALL');

  const [decisionFilter, setDecisionFilter] = useState('ALL');
  const [attempt, setAttempt] = useState(0);
  const deleteDialog = useRef<HTMLDialogElement>(null);
  const [deleting, setDeleting] = useState<InspectionListItem | null>(null);
  const [deleteBusy, setDeleteBusy] = useState(false);
  const [deleteError, setDeleteError] = useState('');
  const [deletedDocket, setDeletedDocket] = useState('');
  useEffect(() => {
    let active = true;
    getAllInspections().then(items => {
      if (active) setInspections(items);
    }).catch(error => {
      if (active) setLoadError(error instanceof Error ? error.message : 'Inspection dossiers could not be loaded.');
    }).finally(() => {
      if (active) setIsLoading(false);
    });
    return () => { active = false; };
  }, [attempt]);

  const refresh = () => {
    setIsLoading(true);
    setLoadError('');
    setCurrentPage(1);
    setAttempt(value => value + 1);
  };

  const dossierActions = (inspection: InspectionListItem) => (
    <div className="inline-flex flex-wrap justify-end gap-4 sm:flex-col">
      <Link className="portal-button gap-2 whitespace-nowrap" to={`/app/inspection/${inspection.id}`}>
        View Dossier <span aria-hidden="true">→</span>
      </Link>
      {inspection.can_delete && (
        <button type="button" className="portal-button border-rose-200 text-rose-800 hover:bg-rose-50"
          aria-label={`Delete dossier ${inspection.inspection_code}`} onClick={() => {
            setDeleting(inspection);
            setDeleteError('');
            deleteDialog.current?.showModal();
          }}>Delete</button>
      )}
    </div>
  );

  const confirmDelete = async () => {
    if (!deleting || deleteBusy) return;
    setDeleteBusy(true);
    setDeleteError('');
    try {
      await inspectionsApi.deleteDossier(deleting.id);
      deleteDialog.current?.close();
      setDeletedDocket(deleting.inspection_code);
      setInspections(items => items.filter(item => item.id !== deleting.id));
      refresh();
    } catch (error) {
      setDeleteError(error instanceof Error ? error.message : 'The dossier could not be deleted.');
    } finally {
      setDeleteBusy(false);
    }
  };

  const q = searchQuery.trim().toLowerCase();
  const matching = inspections.filter(item =>
    (statusFilter === 'ALL' || systemOutcome(item) === statusFilter) &&
    (decisionFilter === 'ALL' || officerOutcome(item) === decisionFilter) &&
    [item.id, item.inspection_code, item.product_name_ai, item.manufacturer_name]
      .some(value => value?.toLowerCase().includes(q)));
  const totalInspections = matching.length;
  const totalPages = Math.max(1, Math.ceil(totalInspections / 10));
  const filteredInspections = matching.slice((currentPage - 1) * 10, currentPage * 10);

  const exportHistoryCSV = () => {
    const headers = ['Docket ID', 'Product', 'Manufacturer', 'Timestamp', 'System assessment', 'Current officer decision', 'Historical officer decisions', 'Historical findings'];
    const rows = matching.map(i => [
      i.inspection_code,
      i.product_name_ai || '',
      i.manufacturer_name || '',
      i.inspection_date || '',
      systemOutcome(i),
      officerOutcome(i),
      i.historical_officer_decisions ?? 0,
      i.violation_count || 0
    ]);
    downloadCsv(`officer_inspection_history_${new Date().toISOString().slice(0, 10)}.csv`, [headers, ...rows]);
  };

  return (
    <div className="flex-1 space-y-6 pb-8">
      {/* BREADCRUMB & HEADER */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pt-1">
        <div className="space-y-1.5">
          <div className="flex items-center gap-3 flex-wrap">
            <h1 className="text-2xl sm:text-3xl font-bold text-slate-900 tracking-tight">Inspection dossiers</h1>
            <span className="px-2.5 py-1 rounded-full bg-slate-100 text-slate-700 text-xs font-medium border border-slate-200/80">{totalInspections} matching records</span>
          </div>
          <p className="text-xs sm:text-sm text-slate-500 max-w-3xl">Open a dossier to review evidence, system findings and officer decisions.</p>
        </div>
        <div className="flex max-w-full flex-wrap items-center gap-2.5 self-start md:self-auto">
          <button 
            onClick={refresh}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-white border border-slate-200 text-slate-700 hover:bg-slate-50 text-xs font-medium shadow-sm transition-colors cursor-pointer" 
            type="button"
          >
            <Icon name="refresh" className="text-base text-slate-500" />
            <span>Refresh Stream</span>
          </button>
          <button 
            onClick={exportHistoryCSV} disabled={isLoading || !!loadError}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-white border border-slate-200 text-slate-700 hover:bg-slate-50 text-xs font-medium shadow-sm transition-colors cursor-pointer" 
            type="button"
          >
            <Icon name="download" className="text-base text-slate-500" />
            <span>Export History (CSV)</span>
          </button>
          <Link className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-medium shadow-sm transition-colors cursor-pointer" to="/app/inspection/new">
            <Icon name="add" className="text-base" />
            <span>New Inspection</span>
          </Link>
        </div>
      </div>

      {/* SEARCH AND FILTER BAR */}
      <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm space-y-3">
        <div className="flex flex-col lg:flex-row items-stretch lg:items-center gap-3">
          <div className="relative flex-1">
            <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-slate-400">
              <Icon name="search" className="text-lg" />
            </div>
            <input 
              aria-label="Search inspection dossiers"
              value={searchQuery}
              onChange={(e) => { setSearchQuery(e.target.value); setCurrentPage(1); }}
              className="w-full pl-10 pr-4 py-2 text-xs sm:text-sm border border-slate-300 rounded-lg text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-slate-900 focus:border-slate-900" 
              placeholder="Search by ID, product or manufacturer" 
              type="text" 
            />
          </div>
          <div className="flex flex-wrap sm:flex-wrap items-center gap-2.5">
            <select 
              aria-label="Filter by system assessment"
              value={statusFilter}
              onChange={(e) => { setStatusFilter(e.target.value); setCurrentPage(1); }}
              className="text-xs sm:text-sm border border-slate-300 rounded-lg bg-white px-3 py-2 text-slate-700 focus:outline-none focus:ring-2 focus:ring-slate-900 font-medium"
            >
              <option value="ALL">System assessment: All</option>
              <option value="COMPLIANT">Legacy: compliant</option>
              <option value="NON_COMPLIANT">Legacy: non-compliant</option>
              <option value="INCONCLUSIVE">Inconclusive</option>
              <option value="STALE">Reassessment Required</option>
              <option value="LEGACY">Legacy Assessment</option>
              <option value="PENDING">Pending</option>
            </select>
            <select aria-label="Filter by officer decision" className="portal-control" value={decisionFilter}
              onChange={event => { setDecisionFilter(event.target.value); setCurrentPage(1); }}>
              <option value="ALL">Officer decision: All</option>
              <option value="COMPLIANT">Officer compliant</option>
              <option value="NON_COMPLIANT">Officer non-compliant</option>
              <option value="INCONCLUSIVE">Officer inconclusive</option>
              <option value="PENDING">Officer pending</option>
            </select>
            <button
              onClick={() => { setDecisionFilter('ALL'); setSearchQuery(''); setStatusFilter('ALL'); setCurrentPage(1); }}
              className="text-xs font-semibold text-slate-600 hover:text-slate-900 px-3 py-2 rounded-lg hover:bg-slate-100 transition-colors flex items-center gap-1.5 justify-center cursor-pointer" 
              title="Reset all applied filters" 
              type="button"
            >
              <Icon name="restart_alt" className="text-sm" />
              <span>Reset Filters</span>
            </button>
          </div>
        </div>
      </div>

      {loadError && <div className="portal-card space-y-2 p-4">
        <p role="alert" className="text-rose-800">{loadError}</p>
        <button className="portal-button" onClick={refresh}>Retry dossier list</button>
      </div>}
      {/* TABLE CONTAINER */}
      {!isLoading && !loadError && <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
        <div tabIndex={0} role="region" aria-label="Inspection dossier table" className="portal-table-scroll hidden sm:block">
          <table className="w-full text-left text-xs border-collapse">
            <thead className="bg-slate-50/80 border-b border-slate-200 text-slate-600 uppercase font-semibold text-[11px] tracking-wider">
              <tr>
                <th className="py-3 px-4 w-44">Docket &amp; Batch ID</th>
                <th className="py-3 px-4 min-w-[200px]">Commodity &amp; Spec</th>
                <th className="py-3 px-4 min-w-[190px]">Manufacturer</th>
                <th className="py-3 px-4 w-40">Timestamp &amp; Inspector</th>
                <th className="py-3 px-4 w-36">Inspection outcome</th>
                <th className="py-3 px-4 w-28 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-slate-700 font-normal">
              {isLoading ? (
                <tr>
                  <td colSpan={6} className="py-8 text-center text-slate-500">Loading...</td>
                </tr>
              ) : filteredInspections.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-8 text-center text-slate-500">No records found.</td>
                </tr>
              ) : (
                filteredInspections.map((insp) => (
                  <tr key={insp.id} className="hover:bg-slate-50/70 transition-colors">
                    <td className="py-3.5 px-4 align-top">
                      <div className="font-bold text-slate-900">{insp.inspection_code}</div>
                      <div className="text-[11px] text-slate-500 font-mono mt-0.5">ID: {insp.id.substring(0, 8)}...</div>
                    </td>
                    <td className="py-3.5 px-4 align-top">
                      <div className="font-semibold text-slate-900 leading-snug">{insp.product_name_ai || 'Unknown Product'}</div>
                      <div className="text-[11px] text-slate-500 mt-0.5">Category: {insp.product_category_ai || 'N/A'}</div>
                    </td>
                    <td className="py-3.5 px-4 align-top">
                      <div className="font-medium text-slate-900">{manufacturerLabel(insp.manufacturer_name, insp.manufacturer_source)}</div>
                    </td>
                    <td className="py-3.5 px-4 align-top">
                      <div className="font-medium text-slate-800">
                        {insp.inspection_date ? new Date(insp.inspection_date).toLocaleString() : 'N/A'}
                      </div>
                    </td>
                    <td className="py-3.5 px-4 align-top">
                      <InspectionOutcome item={insp} />
                    </td>
                    <td className="py-3.5 px-4 align-top text-right">
                      {dossierActions(insp)}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Mobile Card-based Reflow */}
        <div className="sm:hidden divide-y divide-slate-200 border-t border-slate-200 p-2 space-y-3">
          {filteredInspections.map((insp) => (
            <div key={insp.id} className="bg-white p-3.5 rounded-lg border border-slate-200 space-y-2.5">
              <div className="flex items-start justify-between">
                <div>
                  <span className="font-bold text-slate-900 text-sm">{insp.inspection_code}</span>
                </div>
              </div>
              <InspectionOutcome item={insp} />
              <div>
                <h4 className="font-medium text-xs text-slate-900">{insp.product_name_ai || 'Unknown Product'}</h4>
                <p className="text-[11px] text-slate-500">{manufacturerLabel(insp.manufacturer_name, insp.manufacturer_source)}</p>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-3 text-[11px] text-slate-500 pt-1">
                <span>{insp.inspection_date ? new Date(insp.inspection_date).toLocaleString() : 'N/A'}</span>
                {dossierActions(insp)}
              </div>
            </div>
          ))}
        </div>

        {/* PAGINATION FOOTER */}
        <div className="p-4 border-t border-slate-200 bg-slate-50/60 flex flex-col sm:flex-row items-center justify-between gap-3 text-xs text-slate-600">
          <div className="text-slate-500 text-center sm:text-left">
            Showing page <strong className="font-semibold text-slate-800">{currentPage}</strong> of <strong className="font-semibold text-slate-800">{totalPages}</strong> ({totalInspections} total records)
          </div>
          <div className="flex items-center gap-1.5">
            <button 
              className="px-2.5 py-1.5 rounded-md border border-slate-200 bg-white text-slate-700 hover:bg-slate-50 font-medium text-xs disabled:opacity-50" 
              disabled={currentPage === 1}
              onClick={() => setCurrentPage(p => Math.max(1, p - 1))}
            >
              Previous
            </button>
            <span className="px-3">{currentPage} / {totalPages}</span>
            <button 
              className="px-2.5 py-1.5 rounded-md border border-slate-300 bg-white text-slate-700 hover:bg-slate-50 font-medium text-xs disabled:opacity-50" 
              disabled={currentPage === totalPages}
              onClick={() => setCurrentPage(p => Math.min(totalPages, p + 1))}
            >
              Next
            </button>
          </div>
        </div>
      </div>}
      {isLoading && <p role="status">Loading inspection dossiers…</p>}
      {deletedDocket && <p role="status" className="text-sm text-emerald-800">Dossier {deletedDocket} deleted.</p>}
      <dialog ref={deleteDialog} className="portal-dialog" aria-labelledby="delete-dossier-title"
        onCancel={event => { if (deleteBusy) event.preventDefault(); }}>
        <h2 id="delete-dossier-title" className="text-xl font-semibold">Delete dossier?</h2>
        <p className="mt-3 text-sm text-slate-700">
          Permanently delete {deleting?.inspection_code} and its assessments, photos, reports, and officer decisions.
          This cannot be undone.
        </p>
        {deleteError && <p role="alert" className="mt-2 text-sm text-rose-800">{deleteError}</p>}
        <div className="mt-4 flex flex-wrap justify-end gap-2">
          <button type="button" className="portal-button" autoFocus disabled={deleteBusy}
            onClick={() => deleteDialog.current?.close()}>Cancel</button>
          <button type="button" className="portal-button border-rose-700 bg-rose-700 text-white hover:bg-rose-800"
            disabled={deleteBusy} onClick={confirmDelete}>{deleteBusy ? 'Deleting…' : 'Delete dossier'}</button>
        </div>
      </dialog>
    </div>
  );
};

export default OfficerHistory;
