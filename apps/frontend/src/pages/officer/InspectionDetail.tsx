import DossierAssignment from './DossierAssignment';
import DeclarationReview from './DeclarationReview';
import { useAuth } from '../../contexts/AuthContext';
import { ApiClient } from '../../api/client';
import React, { useCallback, useEffect, useState, useMemo, useRef } from 'react';
import { useParams, Link } from 'react-router-dom';
import SecureImage from "../../components/ui/SecureImage";
import BoundingBoxOverlay from '../../components/ui/BoundingBoxOverlay';
import {
  getOverlaysForActiveImage,
  type ImageRenderMetrics,
} from '../../components/ui/boundingBoxGeometry';
import Icon from '../../components/ui/Icon';
import { inspectionsApi } from '../../api/inspections';
import type { InspectionDetailResponse, ApiError } from '../../api/types';

const InspectionDetail: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  return id ? <DossierDetail key={id} id={id} /> : null;
};

const DossierDetail: React.FC<{ id: string }> = ({ id }) => {
  const { user } = useAuth();
  const [inspection, setInspection] = useState<InspectionDetailResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [extractionError, setExtractionError] = useState<string | null>(null);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [notices, setNotices] = useState<any[]>([]);
  const noticeDialog = useRef<HTMLDialogElement>(null);
  const [noticeFeedback, setNoticeFeedback] = useState('');
  const [reportError, setReportError] = useState('');
  const [assignmentVersion, setAssignmentVersion] = useState(0);
  const [noticeRemarks, setNoticeRemarks] = useState('');
  const [isIssuingNotice, setIsIssuingNotice] = useState(false);

  const loadInspection = useCallback(() => inspectionsApi.getInspection(id)
    .then(data => {
      setErrorMsg(null);
      setInspection(data);
    })
    .catch((apiError: ApiError) => {
      setErrorMsg(`Failed to load inspection: ${apiError.detail || apiError.message || 'Unknown error'}`);
    })
    .finally(() => setIsLoading(false)), [id]);

  const fetchInspection = (showLoading = true) => {
    if (showLoading) setIsLoading(true);
    return loadInspection();
  };

  const fetchNotices = useCallback(() => inspectionsApi.getNotices(id)
    .then(setNotices)
    .catch(err => console.error('Failed to load notices', err)), [id]);

  useEffect(() => {
    loadInspection();
    fetchNotices();
  }, [loadInspection, fetchNotices]);

  const handleAnalyze = async () => {
    if (!id || isAnalyzing) return;
    try {
      setIsAnalyzing(true);
      setExtractionError(null);
      await inspectionsApi.analyze(id);
      await fetchInspection();
    } catch (err) {
      const apiError = err as ApiError;
      setExtractionError(`Declaration extraction failed: ${apiError.detail || apiError.message || 'Unknown error'}`);
    } finally {
      setIsAnalyzing(false);
    }
  };

  const [selectedImageIndex, setSelectedImageIndex] = useState(0);
  const [zoomLevel, setZoomLevel] = useState(1);
  const [highContrast, setHighContrast] = useState(false);
  const [showBoxes, setShowBoxes] = useState(true);
  const [metricsEntry, setMetricsEntry] = useState<{
    imageId: string | undefined;
    metrics: ImageRenderMetrics | null;
  }>({ imageId: undefined, metrics: null });
  const [evidenceAction, setEvidenceAction] = useState('');
  const [evidenceTarget, setEvidenceTarget] = useState<typeof activeImage>();
  const [evidenceFilename, setEvidenceFilename] = useState('');
  const [evidenceSuccess, setEvidenceSuccess] = useState('');
  const [evidenceError, setEvidenceError] = useState('');
  const [savingEvidence, setSavingEvidence] = useState(false);

  const activeImage = inspection?.images && inspection.images.length > 0 
    ? inspection.images[selectedImageIndex] || inspection.images[0] 
    : null;
  const activeImageUrl = activeImage 
    ? `/inspections/${inspection?.id}/images/${activeImage.id}/file`
    : null;

  const activeOverlays = useMemo(() => {
    if (!inspection || !activeImage) {
      return [];
    }
    return getOverlaysForActiveImage(
      inspection.declarations,
      inspection.evidence,
      activeImage.id,
      inspection.images.length,
    );
  }, [inspection, activeImage]);

  const imageMetrics = metricsEntry.imageId === activeImage?.id ? metricsEntry.metrics : null;

  const handleExportReport = async () => {
    if (!id || !inspection) return;
    setReportError('');
    try {
      const blob = await ApiClient.getBlob(`/inspections/${id}/report/download`);
      const downloadUrl = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = downloadUrl;
      a.download = `Dossier_${inspection.inspection_code || id}.md`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.setTimeout(() => URL.revokeObjectURL(downloadUrl), 1000);
    } catch (err) {
      console.error('Failed to export report:', err);
      setReportError('Could not export this report. Check that a report is available and try again.');
    }
  };

  const openArchivedImage = async (event: React.MouseEvent<HTMLAnchorElement>, imageId: string) => {
    event.preventDefault();
    const tab = window.open('about:blank', '_blank');
    if (tab) tab.opener = null;
    try {
      if (!tab || !inspection) return;
      const blob = await ApiClient.getBlob(`/inspections/${inspection.id}/images/${imageId}/file`);
      const url = URL.createObjectURL(blob);
      tab.location.replace(url);
      window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch {
      tab?.close();
      setEvidenceError('Could not open this archived image.');
    }
  };

  const openEvidenceAction = (action: string) => {
    setEvidenceAction(action);
    setEvidenceTarget(action === 'upload' ? undefined : activeImage);
    setEvidenceFilename('');
    setEvidenceError('');
    setEvidenceSuccess('');
  };

  const changeEvidence = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!id) return;
    const input = new FormData(event.currentTarget);
    const reason = String(input.get('reason') || '').trim();
    const file = input.get('image');
    if (evidenceAction !== 'upload' && (!reason || !evidenceTarget ||
      !inspection?.images.some(image => image.id === evidenceTarget.id))) {
      setEvidenceError('Select an active image and enter a reason.');
      return;
    }
    if (evidenceAction !== 'archive' && (!(file instanceof File) || !file.size || file.size > 5 * 1024 * 1024 ||
      !['image/jpeg', 'image/png', 'image/webp'].includes(file.type))) {
      setEvidenceError('Choose a JPEG, PNG or WebP image up to 5 MB.');
      return;
    }
    setSavingEvidence(true);
    setEvidenceError('');
    try {
      if (evidenceAction === 'archive' && evidenceTarget) {
        await inspectionsApi.archiveImage(id, evidenceTarget.id, reason);
      } else if (evidenceAction === 'replace' && evidenceTarget && file instanceof File) {
        await inspectionsApi.replaceImage(id, evidenceTarget.id, file, reason);
      } else if (evidenceAction === 'upload' && file instanceof File) {
        await inspectionsApi.uploadImage(id, file, 'OTHER');
      }
      setEvidenceSuccess(evidenceAction === 'archive' ? 'Image archived.' :
        evidenceAction === 'replace' ? 'Image replaced.' : 'Evidence uploaded.');
      setEvidenceAction('');
      setSelectedImageIndex(0);
      await fetchInspection();
    } catch (e) {
      setEvidenceError(e instanceof Error ? e.message : 'Evidence change failed');
    } finally {
      setSavingEvidence(false);
    }
  };

  const handleIssueNotice = async () => {
    if (!id || isIssuingNotice) return;
    try {
      setNoticeFeedback('');
      setIsIssuingNotice(true);
      await inspectionsApi.issueNotice(id, noticeRemarks);
      await fetchNotices();
      noticeDialog.current?.close();
      setNoticeRemarks('');
      setNoticeFeedback('Enforcement notice issued.');
    } catch (err) {
      console.error(err);
      setNoticeFeedback(err instanceof Error ? err.message : 'Could not issue the enforcement notice.');
    } finally {
      setIsIssuingNotice(false);
    }
  };

  if (isLoading) {
    return <div role="status" className="portal-card p-8 text-slate-700">Loading inspection…</div>;
  }

  if (errorMsg || !inspection) {
    return (
      <div className="p-8">
        <div role="alert" className="bg-red-50 p-6 rounded-xl border border-red-200 text-red-800">
          <h2 className="font-bold mb-2">Error</h2>
          <p>{errorMsg || 'Inspection not found.'}</p>
          <button 
            onClick={() => fetchInspection()}
            className="mt-4 px-4 py-2 bg-red-100 hover:bg-red-200 text-red-900 rounded font-medium"
          >
            Retry
          </button>
        </div>
      </div>
    );
  }

  const canOperate = user?.role === 'OFFICER' && !!user.officer_profile && user.officer_profile.id === inspection.officer_id
    && inspection.review_status !== 'LOCKED';

  return (
    <div className="flex-1 space-y-6 pb-8">
      {/* BREADCRUMB & ACTIONS BAR */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <nav aria-label="Breadcrumb" className="flex flex-wrap items-center gap-2 text-xs font-medium text-slate-600">
          <Link className="hover:text-slate-900 transition-colors" to="/app">Officer Portal</Link>
          <Icon name="chevron_right" className="text-[14px]" />
          <Link className="hover:text-slate-900 transition-colors" to="/app/history">Inspection Archives</Link>
          <Icon name="chevron_right" className="text-[14px]" />
          <span className="text-slate-900 font-semibold font-mono bg-slate-200/70 px-2 py-0.5 rounded">Docket #{inspection.inspection_code || inspection.id.slice(0, 8)}</span>
        </nav>
        <div className="flex items-center gap-2.5 flex-wrap">
          <span className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border text-xs font-semibold ${inspection.processing_status === 'COMPLETED' ? 'bg-indigo-50 border-indigo-200 text-indigo-700' : 'bg-slate-100 border-slate-200 text-slate-700'}`}>
            <Icon name={inspection.processing_status === 'COMPLETED' ? "verified_user" : "hourglass_empty"} className="text-[15px]" />
            Extraction: {inspection.processing_status === 'COMPLETED' ? 'Complete' : inspection.processing_status.toLowerCase()}
          </span>
          {canOperate && (
            <button 
              onClick={handleAnalyze}
              disabled={isAnalyzing}
              className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-blue-600 border border-blue-700 text-white hover:bg-blue-700 text-xs font-bold shadow-sm transition-colors ${isAnalyzing ? 'opacity-70 cursor-wait' : ''}`}
            >
              <Icon name="psychology" className="text-[16px]" />
              {isAnalyzing ? 'Extracting…' : 'Extract declarations'}
            </button>
          )}
          <button 
            onClick={handleExportReport}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-white border border-slate-200 text-slate-700 hover:bg-slate-50 text-xs font-semibold shadow-sm transition-colors cursor-pointer"
            title="Download inspection dossier"
          >
            <Icon name="download" className="text-[16px] text-slate-500" />
            Export Report (.md)
          </button>
        </div>
      </div>

      {/* HEADER / INSPECTION SUMMARY BANNER */}
      <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-4">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold text-slate-900 tracking-tight">Inspection dossier</h1>
          <p className="text-xs sm:text-sm text-slate-600 mt-1 max-w-4xl leading-relaxed">
            Review image evidence and declarations before recording a decision.
          </p>
        </div>
        
        {/* Docket Metadata Badges */}
        <div className="flex flex-wrap items-center gap-2.5 text-xs">
          <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-slate-100 border border-slate-200 text-slate-800 font-mono">
            <Icon name="tag" className="text-[15px] text-slate-500" />
            Docket ID: <strong>{inspection.inspection_code || inspection.id.slice(0, 8)}</strong>
          </span>
          <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-slate-100 border border-slate-200 text-slate-800">
            <Icon name="event" className="text-[15px] text-slate-500" />
            Created At: <strong>{new Date(inspection.created_at).toLocaleString()}</strong>
          </span>
          {inspection.location_text && (
            <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-slate-100 border border-slate-200 text-slate-800">
              <Icon name="storefront" className="text-[15px] text-slate-500" />
              Context: <strong className="uppercase">{inspection.location_text}</strong>
            </span>
          )}
        </div>

      </div>

      {/* DUAL-COLUMN INVESTIGATION WORKSPACE */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        
        {/* LEFT COLUMN: OPTICAL EVIDENCE CANVAS */}
        <div className="lg:col-span-7 bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden flex flex-col">
          <div className="px-5 py-4 border-b border-slate-200 bg-slate-50/70 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <Icon name="center_focus_strong" className="text-[20px] text-blue-600" />
              <h2 className="text-sm sm:text-base font-bold text-slate-900">Package photographs and OCR evidence</h2>
              <span className="text-xs font-mono bg-blue-50 text-blue-700 border border-blue-200 px-2 py-0.5 rounded font-semibold">
                {activeImage?.image_type || 'No photo'}
              </span>
            </div>
            <div className="flex flex-wrap items-center gap-1 bg-white border border-slate-200 rounded-lg p-1 shadow-sm text-xs">
              <button 
                onClick={() => setZoomLevel(prev => Math.min(prev + 0.2, 2.0))}
                className="px-2 py-1 hover:bg-slate-100 rounded text-slate-700 font-medium flex items-center gap-1 cursor-pointer" 
                title="Zoom In"
              >
                <Icon name="zoom_in" className="text-[15px]" />
                <span>{Math.round(zoomLevel * 100)}%</span>
              </button>
              <button 
                onClick={() => setZoomLevel(prev => Math.max(prev - 0.2, 0.6))}
                className="px-1.5 py-1 hover:bg-slate-100 rounded text-slate-700 font-medium flex items-center cursor-pointer" 
                title="Zoom Out"
              >
                <Icon name="zoom_out" className="text-[15px]" />
              </button>
              <div className="h-4 w-px bg-slate-200"></div>
              <button 
                onClick={() => setZoomLevel(1)}
                className="px-2 py-1 hover:bg-slate-100 rounded text-slate-700 font-medium flex items-center gap-1 cursor-pointer" 
                title="Reset Zoom"
              >
                <Icon name="refresh" className="text-[15px]" />
                <span className="hidden sm:inline">Reset</span>
              </button>
              <div className="h-4 w-px bg-slate-200"></div>
              <button 
                onClick={() => setShowBoxes(prev => !prev)}
                className={`px-2 py-1 rounded font-semibold flex items-center gap-1 cursor-pointer ${showBoxes ? 'bg-blue-50 text-blue-700' : 'bg-slate-100 text-slate-500'}`} 
                title="Toggle OCR regions" aria-pressed={showBoxes}
              >
                <Icon name="layers" className="text-[15px]" />
                <span>Boxes: {showBoxes ? 'ON' : 'OFF'}</span>
              </button>
              <button 
                onClick={() => setHighContrast(prev => !prev)}
                className={`px-2 py-1 rounded font-medium flex items-center gap-1 cursor-pointer ${highContrast ? 'bg-amber-100 text-amber-900 font-bold' : 'hover:bg-slate-100 text-slate-700'}`} 
                title="High-contrast filter" aria-pressed={highContrast}
              >
                <Icon name="contrast" className="text-[15px]" />
                <span className="hidden sm:inline">Contrast</span>
              </button>
            </div>
          </div>

          <div className="relative bg-gradient-to-b from-slate-950 via-slate-900 to-slate-950 p-6 flex flex-col items-center justify-center min-h-[460px] overflow-hidden">
            <div className="absolute inset-0 opacity-10 pointer-events-none" style={{ backgroundImage: 'radial-gradient(#94a3b8 1px, transparent 1px)', backgroundSize: '20px 20px' }}></div>
            {activeImageUrl ? (
              <div className="relative max-w-full flex flex-col items-center justify-center">
                <div
                  className="relative inline-block max-w-full rounded-xl overflow-hidden shadow-2xl border border-slate-700/80 transition-transform duration-200 ease-out"
                  style={{
                    transform: `scale(${zoomLevel})`,
                    transformOrigin: 'center center',
                  }}
                >
                  <SecureImage
                    src={activeImageUrl}
                    alt="Packaging Evidence Capture"
                    className="block max-h-[440px] max-w-full object-contain transition-all duration-200"
                    style={{
                      filter: highContrast ? 'contrast(1.6) brightness(1.1)' : 'none',
                    }}
                    onImageMetricsChange={(metrics) =>
                      setMetricsEntry({ imageId: activeImage?.id, metrics })
                    }
                  />
                  <BoundingBoxOverlay
                    visible={showBoxes}
                    overlays={activeOverlays}
                    metrics={imageMetrics}
                  />
                </div>
                {showBoxes && activeOverlays.length > 0 && (
                  <div className="flex flex-wrap gap-2 mt-4 max-w-md justify-center">
                    {activeOverlays.slice(0, 4).map((ov) => (
                      <div key={ov.id} className="bg-slate-800/90 border border-slate-700 text-slate-200 text-[10px] font-mono px-2 py-1 rounded shadow flex items-center gap-1">
                        <Icon name="verified" className="text-[12px] text-emerald-400" />
                        <span>{ov.label}{ov.sublabel ? `: ${ov.sublabel}` : ''}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ) : (
              <div className="relative w-full max-w-md bg-slate-900/90 rounded-2xl p-8 border border-slate-800 text-center text-slate-400 flex flex-col items-center">
                <Icon name="image_not_supported" className="text-[48px] mb-2 text-slate-600" />
                <span className="text-sm font-semibold text-slate-300">No Packaging Asset Loaded</span>
                <span className="text-xs text-slate-500 mt-1">Upload an image during inspection intake to view packaging evidence.</span>
              </div>
            )}
          </div>

          <div className="p-3 bg-slate-50 border-t border-slate-200 flex items-center justify-between flex-wrap gap-2">
            <div className="flex items-center gap-1.5 flex-wrap">
              {inspection.images.length === 0 ? (
                 <span className="text-xs text-slate-500 px-3 py-1">No images attached</span>
              ) : (
                inspection.images.map((img, i) => (
                  <button 
                    key={img.id} 
                    onClick={() => setSelectedImageIndex(i)}
                    className={`px-3 py-1.5 rounded-lg text-xs font-semibold shadow-sm flex items-center gap-1.5 transition-all cursor-pointer ${selectedImageIndex === i ? 'bg-slate-900 text-white' : 'bg-white hover:bg-slate-100 text-slate-700 border border-slate-200'}`}
                  >
                    <Icon name="photo_camera" className="text-[14px]" />
                    {img.image_type ? `${img.image_type} Angle` : (img.original_filename || `Asset ${i+1}`)}
                  </button>
                ))
              )}
            </div>
            <span className="text-[11px] font-mono text-slate-500">{inspection.images.length} Assets Loaded</span>
          </div>

          <div className="px-5 py-3 bg-slate-100 border-t border-slate-200 text-[11px] font-mono text-slate-600 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-3 flex-wrap">
              <span>Asset: <strong>{activeImage?.image_type || 'Unavailable'}</strong></span>
              <span>•</span>
              <span>Payload: <strong>{activeImage ? `${Math.round(activeImage.file_size / 1024)} KB` : 'N/A'}</strong></span>
              <span>•</span>
              <span>Format: <strong>{activeImage?.mime_type || 'Unavailable'}</strong></span>
            </div>
          </div>
        </div>

        {/* RIGHT COLUMN: RULE DETERMINATION */}
        <div className="lg:col-span-5 space-y-6">
          {inspection.violations.length > 0 && (
          <details className="portal-card p-4 space-y-2">
            <summary>Historical findings</summary>
            <p className="text-xs text-slate-600">Recorded by an earlier system version. These are not a current verdict.</p>
            {               inspection.violations.map(v => (
                <div key={v.id} className="bg-rose-50/60 border border-rose-200/80 rounded-xl p-3.5 space-y-2">
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-1.5">
                      <Icon name="error" className="text-[17px] text-rose-600" />
                      <span className="text-xs font-bold text-rose-950">Rule {v.rule_id}</span>
                    </div>
                    <span className="bg-rose-100 text-rose-800 text-[11px] font-bold px-2 py-0.5 rounded font-mono">Historical</span>
                  </div>
                  <p className="text-xs text-rose-900 leading-relaxed">
                    <strong>{v.violation_code}:</strong> {v.description}
                  </p>
                  {v.corrective_actions && v.corrective_actions.map(ca => (
                    <div key={ca.id} className="mt-2 text-[10px] bg-white p-2 border border-rose-200 rounded text-rose-800">
                      <strong>Corrective Action:</strong> {ca.action_text}
                    </div>
                  ))}
                </div>
               ))}

          </details>
          )}

          <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-sm space-y-3 mt-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-semibold text-slate-900">Review steps</h2>
              <span className={`text-[11px] font-mono px-2 py-0.5 rounded-full font-bold ${inspection.review_status === 'LOCKED' ? 'bg-emerald-100 text-emerald-800 border border-emerald-300' : 'bg-slate-100 text-slate-600 border border-slate-200'}`}>{inspection.review_status === 'LOCKED' ? 'Dossier locked' : 'Dossier unlocked'}</span>
            </div>
            <p className="text-sm text-slate-700">
              {inspection.review_status === 'LOCKED' ? 'View the assessment, decision and audit history below.'
                : !canOperate ? 'The assigned officer performs adjudication.'
                : inspection.assessment_state === 'CURRENT' ? 'Review the current assessment, then record your decision.'
                : inspection.assessment_state === 'STALE' || inspection.assessment_state === 'LEGACY'
                  ? 'Review the latest declarations and evidence, then reassess.'
                  : 'Review or correct the declarations, then run the initial assessment.'}
            </p>
            <nav aria-label="Adjudication actions" className="flex flex-wrap gap-2 text-sm">
              <a className="portal-button" href="#evidence-history">Evidence</a>
              <a className="portal-button" href="#declaration-review">Declaration review</a>
              <a className="portal-button" href="#system-assessment">System assessment</a>
              <a className="portal-button" href="#officer-decision">Officer decision</a>
              <a className="portal-button" href="#dossier-lock-title">Locking</a>
            </nav>
            <div className="flex flex-wrap gap-2">
              {canOperate && (
              <button 
                onClick={() => { setNoticeFeedback(''); noticeDialog.current?.showModal(); }}
                disabled={isIssuingNotice || inspection.review_status === 'LOCKED'}
                className={`px-3 py-2.5 rounded-xl text-xs font-semibold shadow-sm flex items-center justify-center gap-1.5 transition-colors ${inspection.review_status === 'LOCKED' ? 'bg-slate-100 text-slate-400 cursor-not-allowed border border-slate-200' : 'bg-slate-900 text-white hover:bg-slate-800 cursor-pointer'}`}
                title="Issue Enforcement Notice"
                type="button"
              >
                <Icon name="gavel" className="text-[16px]" /> Issue Notice
              </button>
              )}

            </div>

            {notices.length > 0 && (
              <div className="mt-4 border-t border-slate-100 pt-3 space-y-2">
                <span className="text-[10px] font-bold text-slate-500 uppercase tracking-wider">Issued Notices</span>
                {notices.map((n, idx) => (
                  <div key={n.id || idx} className="bg-slate-50 border border-slate-200 rounded p-2 text-xs">
                    <div className="flex justify-between items-center mb-1">
                      <span className="font-bold text-slate-700">Notice Issued</span>
                      <span className="font-mono text-slate-500">{new Date(n.created_at).toLocaleString()}</span>
                    </div>
                    <p className="text-slate-600">{n.remarks || 'No remarks provided.'}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      {reportError && <p role="alert" className="rounded border border-rose-200 bg-rose-50 p-3 text-rose-800">{reportError}</p>}
      {noticeFeedback === 'Enforcement notice issued.' && <p role="status" className="text-emerald-800">{noticeFeedback}</p>}
      {user?.role === 'ADMIN' && <DossierAssignment key={inspection.id} id={inspection.id}
        officerId={inspection.officer_id} locked={inspection.review_status === 'LOCKED'} onUpdated={async () => {
          await fetchInspection(false);
          setAssignmentVersion(version => version + 1);
        }} />}
      <section id="evidence-history" aria-labelledby="evidence-history-heading"
        className="portal-card min-w-0 space-y-4 p-4 sm:p-6">
        <h2 id="evidence-history-heading" className="text-lg font-semibold text-slate-900">Evidence history</h2>
        <div className="space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm">
          <h3 className="font-medium text-slate-900">Archived evidence</h3>
          {!inspection.archived_images?.length && <p className="text-slate-600">No archived images yet.</p>}
          {inspection.archived_images?.map(image => <p key={image.id} className="break-words">
            <a className="underline" href="#evidence-history"
              onClick={event => void openArchivedImage(event, image.id)}
              target="_blank" rel="noreferrer">{image.original_filename || image.image_type}</a>
            {' · Archived at evidence revision '}{image.archived_revision}
          </p>)}
        </div>
        {canOperate && <>
          <div className="flex flex-wrap gap-2">
            {[
              ['upload', 'Upload evidence'],
              ...(activeImage ? [['archive', 'Archive selected image'], ['replace', 'Replace selected image']] : []),
            ].map(([action, label]) => <button key={action} type="button" disabled={savingEvidence}
              aria-pressed={evidenceAction === action}
              className={`portal-button ${evidenceAction === action ? 'portal-button-primary' : ''}`}
              onClick={() => openEvidenceAction(action)}>{label}</button>)}
          </div>
          {evidenceAction && <form key={evidenceAction} onSubmit={changeEvidence}
            aria-busy={savingEvidence} className="space-y-4 rounded-lg border border-slate-200 p-4">
            <h3 className="font-semibold">{evidenceAction === 'upload' ? 'Upload evidence' :
              evidenceAction === 'archive' ? 'Archive image' : 'Replace image'}</h3>
            {evidenceTarget && <p className="break-words text-sm">Selected image · <strong>
              {evidenceTarget.original_filename || evidenceTarget.image_type}
            </strong></p>}
            {evidenceAction !== 'archive' && <div className="space-y-2">
              <label className="inline-block">
                <input className="peer sr-only" type="file" name="image" accept="image/jpeg,image/png,image/webp"
                  aria-describedby="evidence-file-details" required disabled={savingEvidence}
                  onChange={event => setEvidenceFilename(event.target.files?.[0]?.name ?? '')} />
                <span className="portal-button cursor-pointer peer-focus-visible:ring-2 peer-focus-visible:ring-offset-2">
                  {evidenceAction === 'replace' ? 'Choose replacement image' : 'Choose image upload'}
                </span>
              </label>
              <div id="evidence-file-details" className="break-all text-sm text-slate-600">
                <p role="status">{evidenceFilename || 'No file selected'}</p>
                <p>JPEG, PNG or WebP · up to 5 MB</p>
              </div>
            </div>}
            {evidenceAction !== 'upload' && <label className="grid gap-1 text-sm font-medium">
              Reason (required)
              <textarea className="portal-control w-full" name="reason" required maxLength={5000}
                rows={3} disabled={savingEvidence} />
            </label>}
            <div className="flex flex-wrap gap-2">
              <button type="submit" disabled={savingEvidence} className="portal-button portal-button-primary">
                {savingEvidence ? 'Saving evidence…' : 'Save evidence change'}
              </button>
              <button type="button" className="portal-button" onClick={() => openEvidenceAction('')}
                disabled={savingEvidence}>Cancel</button>
            </div>
          </form>}
        </>}
        {evidenceSuccess && <p role="status" className="text-sm text-emerald-800">{evidenceSuccess}</p>}
        {evidenceError && <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{evidenceError}</p>}
      </section>
      {extractionError && <p role="alert" className="rounded border border-rose-200 p-3 text-rose-800">{extractionError}</p>}
      <DeclarationReview key={inspection.id + '/' + assignmentVersion} id={inspection.id} onLocked={fetchInspection} onUpdated={() => fetchInspection(false)} />

      {canOperate && <dialog ref={noticeDialog} className="portal-dialog" aria-labelledby="notice-title"
        onCancel={event => { if (isIssuingNotice) event.preventDefault(); }}>
        <h2 id="notice-title" className="text-xl font-semibold">Issue enforcement notice</h2>
        <p className="mt-2 text-sm text-slate-600">A notice needs a current assessment and your current non-compliant decision on it.</p>
        <label className="mt-4 grid gap-1 text-sm font-medium">Remarks
          <textarea autoFocus className="portal-control w-full" rows={4} value={noticeRemarks}
            disabled={isIssuingNotice} onChange={event => setNoticeRemarks(event.target.value)} />
        </label>
        {noticeFeedback && noticeFeedback !== 'Enforcement notice issued.' &&
          <p role="alert" className="mt-2 text-sm text-rose-800">{noticeFeedback}</p>}
        <div className="mt-4 flex flex-wrap justify-end gap-2">
          <button type="button" className="portal-button" disabled={isIssuingNotice}
            onClick={() => noticeDialog.current?.close()}>Cancel</button>
          <button type="button" className="portal-button portal-button-primary" disabled={isIssuingNotice}
            onClick={handleIssueNotice}>{isIssuingNotice ? 'Issuing…' : 'Confirm issue notice'}</button>
        </div>
      </dialog>}
    </div>
  );
};

export default InspectionDetail;
