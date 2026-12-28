import { useEffect, useRef, useState } from 'react';
import { inspectionsApi } from '../../api/inspections';
import { ApiClient } from '../../api/client';
import { useAuth } from '../../contexts/AuthContext';
import RemediationReview from './RemediationReview';

type Field = {
  value: string | number | null; applicability: string; source: string | null; uncertain: boolean;
  suggestion?: string;
  ocr?: {
    raw_value?: string | null; normalized_value?: string | number | null; normalized_unit?: string | null;
    confidence?: number; extraction_status?: string; review_status?: string; source_image_id?: string | null;
    bounding_box?: number[] | null;
  } | null;
};
type RequirementOutcome = 'PASS' | 'FAIL' | 'NOT_APPLICABLE' | 'INCONCLUSIVE' | 'NOT_ASSESSED';
type Assessment = {id: string; revision: number; evidence_revision: number | null; state: string; at: string; result: {
  status: string; ocr_evidence_revision?: number | null; ocr_used?: boolean; coverage?: string; legal_version?: string; catalogue_sha256?: string; inspection_date?: string | null; source?: string; legacy?: boolean; outcome_reason?: string;
  assessment_coverage?: { approved_scope_complete: boolean; counts: Record<RequirementOutcome, number> };
  findings: {kind?: string; requirement_summary?: boolean; pdf_page_end?: number; requirement_outcome?: RequirementOutcome; title?: string; field?: string; finding?: string; reference?: string; source?: string; description?: string; evidence_state?: string; source_sha256?: string; publication_date?: string; effective_date?: string; verification?: string; source_document?: string; pdf_page?: number; requirement?: string; applicability?: string; observed?: Record<string, Field>}[];
}};
type ArchivedRevision = { number: number; actor: string | null; created_at: string;
  fields: Record<string, Field>; snapshot: Record<string, unknown> };
type LockRequirement = 'ASSESSMENT_MISSING' | 'ASSESSMENT_STALE' | 'DECISION_MISSING' | 'ACKNOWLEDGMENT_REQUIRED' | 'READY';
type AuditEvent = {order:number; actor:string|null; event:string; at:string; details:Record<string,unknown> | null};
const lockingMessages: Record<LockRequirement, string> = {
  ASSESSMENT_MISSING: 'Run a system assessment before locking.',
  ASSESSMENT_STALE: 'Reassess the current declarations and evidence before locking.',
  DECISION_MISSING: 'The assigned officer must record a final decision before locking.',
  ACKNOWLEDGMENT_REQUIRED: 'The current assessment is inconclusive.',
  READY: 'The current assessment and final decision are ready to lock.',
};

type View = {
  officer_id: string | null;
  active_legal_version: string;
  lock_requirement: LockRequirement;
  evidence_revision: number; assessment_state: string; current_assessment_id: string | null;
  current_decision_id: string | null; revisions: { number: number; at: string }[];
  attempts: {id: string; status: string; evidence_revision: number; at: string; details: Record<string, unknown>}[];
  revision: number; locked: boolean; imported: string; catalogue: Record<string,string>;
  fields: Record<string,Field>; reasons: Record<string,string>; assessments: Assessment[];
  decisions: {id:string; sequence:number; current:boolean; outcome:string; assessment_id:string; at:string; reason:string | null; explanation:string | null}[];
  audit: AuditEvent[];
  audit_before: number | null;
};
const applicability = ['UNRESOLVED', 'APPLICABLE', 'NOT_APPLICABLE'];
const control = 'portal-control';
const button = 'portal-button';
const primary = button + ' portal-button-primary';

const outcomes = ['COMPLIANT', 'NON_COMPLIANT', 'INCONCLUSIVE'];
const disclosure = 'cursor-pointer rounded focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-blue-600';
const readable = (value: string) => value.replaceAll('_', ' ').toLowerCase();
const rulesetLabel = (version: string) => version.replace(/^(PCR (?:provisional|PROVISIONAL Gazette) review) v\d+ [a-f0-9]{12,16}$/, '$1');
const outcomeLabel = (value: string) => value.replaceAll('_', '-');
const outcomeTone: Record<string, string> = {
  COMPLIANT: 'bg-emerald-100 text-emerald-900',
  NON_COMPLIANT: 'bg-rose-100 text-rose-900',
  INCONCLUSIVE: 'bg-amber-100 text-amber-900',
};
// Rule status under the provisional ruleset. None of these says whether a rule is met.
const photoStatus: Record<string, string> = {
  DETECTED: 'Detected',
  NOT_DETECTED_IN_PHOTOS: 'Not detected in these photos',
  OFFICER_MUST_VERIFY: 'Officer must verify',
  OBSERVATION: 'Observation',
};
type ReasonOption = [code: string, label: string, guidance: string];
const otherReason: ReasonOption = ['OTHER', 'Other', 'Explain what supports your decision and why the listed reasons do not fit.'];
const disagreementReasons: Record<string, ReasonOption[]> = {
  'NON_COMPLIANT:COMPLIANT': [
    ['EXTRACTION', 'Extraction error behind the finding', 'Identify the value or declaration the system read incorrectly.'],
    ['EVIDENCE', 'Evidence does not support the finding', 'Identify the package evidence that undermines the finding and supports your decision.'],
    ['CLASSIFICATION', 'Incorrect product classification', 'Use when the corrected product classification changes the finding.'],
    ['APPLICABILITY', 'Cited requirement does not apply', 'Use when the cited requirement does not cover the confirmed facts.'],
    ['EXEMPTION', 'Applicable exception or exemption', 'Use when the evidence establishes the conditions for an exception or exemption.'],
  ],
  'COMPLIANT:NON_COMPLIANT': [
    ['EXTRACTION', 'Missed declaration check or incorrect extracted value', 'Identify the extraction error that concealed a declaration issue.'],
    ['EVIDENCE', 'Package evidence contradicts the assessment', 'Use when the package evidence supports a finding the system did not identify.'],
    ['CLASSIFICATION', 'Corrected classification changes the requirement', 'Use when the correct product classification brings a requirement into scope.'],
    ['APPLICABILITY', 'Applicable requirement was omitted', 'Use when the system overlooked a requirement supported by the confirmed facts.'],
  ],
  'INCONCLUSIVE:COMPLIANT': [
    ['EVIDENCE', 'Evidence supports compliance', 'Use when verified evidence resolves the gap and supports compliance.'],
    ['EXTRACTION', 'Corrected extraction resolves uncertainty', 'Use when checking or correcting the extracted value supports compliance.'],
    ['APPLICABILITY', 'Applicability resolved in favour of compliance', 'Use when the confirmed scope of the requirement supports compliance.'],
    ['EXEMPTION', 'Evidence establishes an exception or exemption', 'Use when the confirmed facts satisfy the conditions of the exception or exemption.'],
  ],
  'INCONCLUSIVE:NON_COMPLIANT': [
    ['EVIDENCE', 'Evidence establishes a declaration issue', 'Use when verified evidence resolves the gap and supports a finding.'],
    ['EXTRACTION', 'Corrected extraction establishes an issue', 'Use when checking or correcting the extracted value reveals a declaration issue.'],
    ['APPLICABILITY', 'Confirmed requirement unmet', 'Use when the evidence establishes both applicability and an unmet requirement.'],
  ],
  'COMPLIANT:INCONCLUSIVE': [
    ['EVIDENCE', 'Evidence insufficient to confirm compliance', 'Use when evidence is missing, unreadable or contradictory.'],
    ['EXTRACTION', 'Extraction still needs verification', 'Use when an extracted value cannot yet be confirmed from the package.'],
    ['APPLICABILITY', 'Applicable requirement remains uncertain', 'Use when an unresolved scope question prevents a determination.'],
  ],
  'NON_COMPLIANT:INCONCLUSIVE': [
    ['EVIDENCE', 'Evidence insufficient to sustain the finding', 'Use when missing or contradictory evidence leaves the finding unconfirmed.'],
    ['EXTRACTION', 'Extraction behind the finding is uncertain', 'Use when the reading supporting the finding still needs verification.'],
    ['APPLICABILITY', 'Applicability of the cited requirement is unresolved', 'Use when the requirement or an exception needs further review.'],
  ],
};

export default function DeclarationReview({id, onLocked, onUpdated}: {id:string; onLocked: () => Promise<void>; onUpdated?: () => Promise<void>}) {
  const { user } = useAuth();
  const [view, setView] = useState<View|null>(null);
  const [editing, setEditing] = useState('');
  const [value,setValue] = useState('');
  const [status,setStatus] = useState('');
  const [decision,setDecision] = useState('');
  const [reason,setReason] = useState('');
  const [explanation,setExplanation] = useState('');
  const [error,setError] = useState('');
  const [success,setSuccess] = useState('');
  const [loadAttempt,setLoadAttempt] = useState(0);
  const [busy,setBusy] = useState(false);
  const inFlight = useRef(false);
  const [acknowledgedDecision, setAcknowledgedDecision] = useState<string | null>(null);
  const [archived,setArchived] = useState<ArchivedRevision|null>(null);
  const [loadingAudit, setLoadingAudit] = useState(false);
  const [drafts, setDrafts] = useState<Record<string, {value: string; applicability: string}> | null>(null);
  const [importedDraft, setImportedDraft] = useState('UNKNOWN');
  const base = '/inspections/' + encodeURIComponent(id);
  useEffect(() => {
    let active = true;
    ApiClient.get<View>(base+'/workflow', { audit_limit: 50 }).then(v => {if(active) setView(v)}).catch(e => {if(active) setError(e.message)});
    return () => {active = false};
  }, [base, loadAttempt]);
  if (!view) return <section id="declaration-review" className="portal-card p-4">
    {error ? <><p role="alert">{error}</p><button className={button} onClick={() => {
      setError(''); setLoadAttempt(attempt => attempt + 1);
    }}>Retry officer review</button></> : <p role="status">Loading officer review…</p>}
  </section>;
  const current = view.assessments.find(a => a.id === view.current_assessment_id);
  const disagrees = !!current && !!decision && decision !== current.result.status;
  const reasonOptions = disagrees ? [
    ...(disagreementReasons[current.result.status + ':' + decision] ?? []), otherReason,
  ].filter(([code]) => Object.hasOwn(view.reasons, code)) : [];
  const selectedReason = reasonOptions.find(([code]) => code === reason);
  const decisionReady = !!decision && (!disagrees || (!!selectedReason && (reason !== 'OTHER' || !!explanation.trim())));
  const writable = !view.locked && user?.role === 'OFFICER' && !!user.officer_profile && user.officer_profile.id === view.officer_id && !busy;
  const hasHistory = view.assessments.length > 0;
  const previous = view.assessments[0];
  const assessmentDetails = current ?? previous;
  const coverage = current?.result.assessment_coverage;
  const officerDecision = view.decisions.find(entry => entry.id === view.current_decision_id)?.outcome ?? 'PENDING';
  const systemStatus = current?.result.status ?? (view.assessment_state === 'STALE' || view.assessment_state === 'LEGACY'
    ? view.assessment_state : hasHistory ? 'STALE' : 'PENDING');
  const staleInputs = previous ? [
    previous.revision !== view.revision ? 'declaration revision' : null,
    previous.evidence_revision !== view.evidence_revision ? 'evidence revision' : null,
    previous.result.legal_version !== view.active_legal_version ? 'legal ruleset version' : null,
  ].filter(Boolean) : [];
  const submit = async (path:string, payload:Record<string,unknown>, patch=false) => {
    if (!writable || inFlight.current) return;
    inFlight.current = true;
    setBusy(true); setError(''); setSuccess('');
    try {
      const body = { ...payload, evidence_revision: view.evidence_revision };
      if (patch) await ApiClient.patch(base+path,body);
      else await ApiClient.post(base+path,body);
      setView(await ApiClient.get<View>(base+'/workflow', { audit_limit: 50 }));
      setEditing('');
      setDecision('');
      setReason('');
      setExplanation('');
      setDrafts(null);
      setAcknowledgedDecision(null);
      setSuccess(path === '/decisions' ? 'Officer decision recorded.' : patch ? 'Declaration revision saved.' : 'System assessment updated.');
      await onUpdated?.();
    } catch(e) { setError(e instanceof Error ? e.message : 'Save failed'); }
    finally { inFlight.current = false; setBusy(false); }
  };
  const loadOlderAudit = async () => {
    if (!view.audit_before || loadingAudit) return;
    setLoadingAudit(true);
    setError('');
    try {
      const page = await ApiClient.get<{items: AuditEvent[]; before: number | null}>(
        base + '/workflow/audit', { before: view.audit_before },
      );
      setView(existing => existing === view ? { ...view, audit: [...page.items, ...view.audit], audit_before: page.before } : existing);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load earlier events');
    } finally {
      setLoadingAudit(false);
    }
  };
  const needsAcknowledgment = view.lock_requirement === 'ACKNOWLEDGMENT_REQUIRED';
  const acknowledgmentKey = view.current_assessment_id && view.current_decision_id
    ? view.current_assessment_id + '/' + view.current_decision_id : null;
  const acknowledged = needsAcknowledgment && acknowledgmentKey !== null && acknowledgedDecision === acknowledgmentKey;
  const canLock = writable && !!view.current_assessment_id && !!view.current_decision_id &&
    (view.lock_requirement === 'READY' || acknowledged);
  const lockDossier = async () => {
    if (!canLock || inFlight.current || !view.current_assessment_id || !view.current_decision_id) return;
    inFlight.current = true;
    setBusy(true);
    setError('');
    try {
      await inspectionsApi.lock(id, view.current_assessment_id, view.current_decision_id, acknowledged);
      await onLocked();
    } catch (e) { setError(e instanceof Error ? e.message : 'Lock failed'); }
    finally { inFlight.current = false; setBusy(false); }
  };
  const openRevision = async (number: number) => {
    try {
      setError('');
      setArchived(await ApiClient.get<ArchivedRevision>(base + '/revisions/' + number));
    } catch (e) { setError(e instanceof Error ? e.message : 'Unable to load revision'); }
  };
  const row = (key:string, label:string) => {
    const f = view.fields[key];
    const conditional = ['MANUFACTURING_DATE','EXPIRY_DATE'].includes(key);
    const draft = drafts?.[key];
    const notApplicable = ['IMPORTER', 'COUNTRY_OF_ORIGIN'].includes(key) && importedDraft === 'NO';
    return <div key={key} className="border-b border-slate-200 py-3 grid sm:grid-cols-[minmax(7rem,10rem)_minmax(0,1fr)] xl:grid-cols-[12rem_minmax(0,1fr)_auto] gap-2 items-center">
      <strong>{label}</strong>
      {draft ? <div className="flex min-w-0 flex-wrap gap-2">
        {conditional && <select aria-label={label+' applicability'} className={control} disabled={!writable}
          value={draft.applicability} onChange={event=>setDrafts({...drafts, [key]: {...draft, applicability:event.target.value}})}>
          {applicability.map(option=><option key={option}>{option}</option>)}
        </select>}
        {notApplicable || draft.applicability === 'NOT_APPLICABLE' && conditional
          ? <span>Not applicable</span>
          : <input aria-label={label} maxLength={5000} className={control+' w-full min-w-0'} disabled={!writable}
            value={draft.value} onChange={event=>setDrafts({...drafts, [key]: {...draft, value:event.target.value}})}/>}
      </div> : editing === key ? <div className="flex flex-wrap gap-2">
        {conditional && <select aria-label={label+' applicability'} className={control} value={status} onChange={e=>setStatus(e.target.value)}>
          {applicability.map(s=><option key={s}>{s}</option>)}</select>}
        {status !== 'NOT_APPLICABLE' && <input aria-label={label} className={control} value={value} onChange={e=>setValue(e.target.value)}/>}
        <button disabled={!writable} className={button} onClick={()=>submit('/declarations',{revision:view.revision,field:key,
          ...(conditional ? {applicability:status} : {}), ...(status==='NOT_APPLICABLE' ? {} : {value})},true)}>Save</button>
        <button className={button} onClick={()=>setEditing('')}>Cancel</button>
      </div> : <div className="min-w-0 break-words">
        <p>{f.value ?? 'No value recorded'}</p>
        <p className="mt-1 text-xs text-slate-600">{f.applicability.replaceAll('_', ' ').toLowerCase()}
          {f.uncertain && ' · Uncertain OCR'}
          {f.source === 'OFFICER' ? ' · Officer entry' : f.source === 'OCR' ? ' · Extracted, unconfirmed' : ''}
        </p>
      </div>}
      {writable && !drafts && editing!==key && (conditional || f.applicability!=='NOT_APPLICABLE') && <button className={button} onClick={()=>{
        setEditing(key);setValue(String(f.value??''));setStatus(f.applicability);
      }}>Edit {label}</button>}
      {f.suggestion && <p className="min-w-0 break-words rounded bg-amber-50 p-2 text-sm text-amber-950 xl:col-start-2">
        Officer must verify: the vision model suggests “{f.suggestion}”. This is not a detected value.</p>}
      {f.ocr && !draft && editing !== key && <details className="text-sm text-slate-600 xl:col-start-2">
        <summary>OCR provenance</summary>
        <dl className="mt-2 break-words">
          <dt>Original recognized value</dt><dd>{f.ocr.raw_value ?? 'No recognized value'}</dd>
          <dt>Normalized value</dt><dd>{f.ocr.normalized_value ?? 'Unresolved'} {f.ocr.normalized_unit}</dd>
          <dt>Extraction and review status</dt><dd>{f.ocr.extraction_status} {f.ocr.review_status}</dd>
          {typeof f.ocr.confidence === 'number' && <><dt>OCR extraction score</dt><dd>{(f.ocr.confidence * 100).toFixed(0)}%</dd></>}
        </dl>
      </details>}
    </div>;
  };
  const startEditing = () => {
    setEditing('');
    setImportedDraft(view.imported);
    setDrafts(Object.fromEntries(Object.entries(view.fields).map(([field, entry])=>[field, {
      value:String(entry.value ?? ''), applicability:entry.applicability,
    }])));
  };
  const saveDeclarations = () => {
    if (!drafts || !writable) return;
    const changes: Record<string, Record<string, string>> = {};
    for (const [field, draft] of Object.entries(drafts)) {
      const previous = view.fields[field];
      const conditional = ['MANUFACTURING_DATE', 'EXPIRY_DATE'].includes(field);
      const applicable = !(['IMPORTER', 'COUNTRY_OF_ORIGIN'].includes(field) && importedDraft === 'NO') &&
        !(conditional && draft.applicability === 'NOT_APPLICABLE');
      const changedValue = applicable && draft.value.trim() !== String(previous.value ?? '');
      const changedApplicability = conditional && draft.applicability !== previous.applicability;
      if (changedValue || changedApplicability) changes[field] = {
        ...(changedValue ? {value:draft.value} : {}),
        ...(changedApplicability ? {applicability:draft.applicability} : {}),
      };
    }
    const changedImport = importedDraft !== view.imported;
    if (!Object.keys(changes).length && !changedImport) { setDrafts(null); return; }
    submit('/declarations', {revision:view.revision,
      ...(Object.keys(changes).length ? {fields:changes} : {}),
      ...(changedImport ? {imported:importedDraft} : {}),
    }, true);
  };
  const published = view.attempts.find(attempt => attempt.status === 'SUCCESS' || attempt.details.failed_photos);
  const failedPhotos = (published?.details.failed_photos ?? []) as {number: number; filename: string; reason: string}[];
  return <section id="declaration-review" className="portal-card min-w-0 p-4 sm:p-6 space-y-5">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <h2 className="text-xl font-semibold">Declaration review</h2>
      {writable && !drafts && <button className={button} onClick={startEditing}>Edit Declarations</button>}
    </div>
    <p className="text-sm text-slate-600">Officer corrections retain the original OCR evidence and create an audited revision. Missing OCR text calls for checking the package evidence. A system assessment runs when requested.</p>
    {error && <p role="alert" className="rounded border border-rose-200 bg-rose-50 p-3 text-rose-800">{error}</p>}
    {success && <p role="status" className="rounded border border-emerald-200 bg-emerald-50 p-3 text-emerald-800">{success}</p>}
    {failedPhotos.length > 0 && <p role="alert" className="rounded-lg bg-amber-50 p-3 text-sm text-amber-950 [overflow-wrap:anywhere]">
      Text could not be read from {failedPhotos.map(photo => `photo ${photo.number} (${photo.filename}: ${readable(photo.reason)})`).join(', ')}.
      Values printed only on {failedPhotos.length === 1 ? 'that photo' : 'those photos'} are missing below. Check the package, or replace the photo and extract again.</p>}
    {drafts && <p>Enter missing values or correct individual fields. Dates may use the format printed on the package.</p>}
    <label>Imported product <select className={control} value={drafts ? importedDraft : view.imported} disabled={!writable}
      onChange={e=>drafts ? setImportedDraft(e.target.value) : submit('/declarations',{revision:view.revision,imported:e.target.value},true)}>
      {['UNKNOWN','YES','NO'].map(s=><option key={s}>{s}</option>)}</select></label>
    <div>{Object.entries(view.catalogue).map(([key,label])=>row(key,label))}</div>
    {drafts && <div className="flex flex-wrap gap-3">
      <button className={primary} disabled={!writable} onClick={saveDeclarations}>{busy ? 'Saving…' : 'Save Declarations'}</button>
      <button className={button} disabled={busy} onClick={()=>setDrafts(null)}>Cancel</button>
    </div>}
    <p>Assigned officer: {user && user.officer_profile?.id === view.officer_id ? user.name : view.officer_id ?? 'Unassigned'}</p>
    {!view.locked && (user?.role !== 'OFFICER' || user.officer_profile?.id !== view.officer_id) && <p>Read-only review. The assigned officer performs dossier actions.</p>}
    <div className="space-y-2 border-t border-slate-200 pt-5">
      <p className="flex flex-wrap items-center gap-2 text-lg font-semibold">
        Officer decision
        <span className={`rounded-full px-2.5 py-1 text-xs ${outcomeTone[officerDecision] ?? 'bg-slate-100 text-slate-800'}`}>
          {outcomeLabel(officerDecision)}
        </span>
      </p>
      <p className="text-sm text-slate-600">The officer’s final decision and the automated system assessment are recorded separately.</p>
    </div>
    <section aria-labelledby="system-assessment" className="space-y-3 border-t border-slate-200 pt-5">
      <div className="flex flex-wrap items-center gap-2">
        <h2 id="system-assessment" className="text-lg font-semibold">System assessment</h2>
        <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${outcomeTone[current?.result.status ?? ''] ?? 'bg-slate-100 text-slate-800'}`}>
          {outcomeLabel(systemStatus)}
        </span>
      </div>
      <p className="text-sm text-slate-700">{current
        ? current.result.outcome_reason || current.result.coverage || 'Review the recorded assessment findings.'
        : view.assessment_state === 'LEGACY' ? 'Legacy assessment · reassessment required'
          : hasHistory ? 'Stale assessment · reassessment required' : 'Awaiting initial assessment'}</p>
      <dl className="flex flex-wrap gap-x-4 gap-y-1 break-words text-xs text-slate-700">
        <div className="min-w-0"><dt className="inline font-semibold">Ruleset </dt><dd className="inline [overflow-wrap:anywhere]">{rulesetLabel(current?.result.legal_version || view.active_legal_version)}</dd></div>
        <div><dt className="inline font-semibold">Declaration revision </dt><dd className="inline">{view.revision}</dd></div>
        <div><dt className="inline font-semibold">Evidence revision </dt><dd className="inline">{view.evidence_revision}</dd></div>
      </dl>
      {!current && hasHistory && <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-950">
        {staleInputs.length ? `Changed since the previous assessment: ${staleInputs.join(', ')}.` : 'The previous assessment no longer matches the current dossier.'}
        {' '}Previous decisions remain in history. Reassess before recording a new decision.
      </p>}
      {current && current.result.ocr_evidence_revision !== current.evidence_revision && <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-950">
        {current.result.ocr_used === false
          ? 'This assessment used officer entries. Run extraction to include OCR from the current evidence.'
          : 'OCR does not cover this full evidence revision.'}
      </p>}
      {current && <div className="space-y-1 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm">
        <h3 className="font-semibold">Assessment coverage</h3>
        {coverage ? <>
          <dl className="grid gap-1 sm:grid-cols-3">
            <div><dt className="inline text-slate-600">Resolved checks: </dt><dd className="inline font-semibold">{coverage.counts.PASS + coverage.counts.FAIL + coverage.counts.NOT_APPLICABLE}</dd></div>
            <div><dt className="inline text-slate-600">Unresolved checks: </dt><dd className="inline font-semibold">{coverage.counts.INCONCLUSIVE}</dd></div>
            <div><dt className="inline text-slate-600">Not assessed: </dt><dd className="inline font-semibold">{coverage.counts.NOT_ASSESSED}</dd></div>
          </dl>
          {!coverage.approved_scope_complete && <p className="text-slate-700"><strong>Important limitation:</strong> Full legal assessment coverage has not yet been approved.</p>}
          <details className="text-slate-700">
            <summary className={disclosure}>What these counts mean</summary>
            <ul className="mt-2 list-disc space-y-1 pl-5">
              <li>Resolved: {coverage.counts.PASS} passed, {coverage.counts.FAIL} failed, {coverage.counts.NOT_APPLICABLE} did not apply.</li>
              <li>Unresolved: evidence or applicability was insufficient to decide.</li>
              <li>Not assessed: the check was outside the supported evaluation.</li>
            </ul>
            <p className="mt-2">Counts cover recorded checks only. Unresolved and not-assessed checks establish no violation.</p>
          </details>
        </> : <p className="text-slate-600">Coverage counts were not recorded for this assessment.</p>}
      </div>}
      {current?.result.legal_version?.includes('PROVISIONAL') && <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-950">
        Provisional ruleset, not legally approved. It shows what was read from the photos and makes no finding about compliance.</p>}
      {current && current.result.findings.length > 0 && <>
        <h3 className="text-sm font-semibold">Assessment findings</h3>
        {(() => {
          // Checklist entries are reminders for the officer; keep them out of the way of what was read.
          const findingRow = (finding: Assessment['result']['findings'][number], i: number) => <li key={i}
            className="grid gap-x-3 gap-y-1 px-3 py-2 text-sm [overflow-wrap:anywhere] lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_minmax(0,2fr)]">
            <strong>{finding.title ?? view.catalogue[finding.field ?? ''] ?? finding.field ?? 'Legal provision'}</strong>
            <div className="flex flex-wrap content-start items-start gap-1">
              {photoStatus[finding.finding ?? ''] && <span className={`rounded px-1.5 py-0.5 text-xs font-medium ${finding.finding === 'DETECTED' || finding.finding === 'OBSERVATION' ? 'bg-slate-100 text-slate-800' : 'bg-amber-100 text-amber-900'}`}>{photoStatus[finding.finding ?? '']}</span>}
              {!photoStatus[finding.finding ?? ''] && finding.requirement_outcome && <span className={`rounded px-1.5 py-0.5 text-xs font-medium capitalize ${
                finding.requirement_outcome === 'PASS' ? outcomeTone.COMPLIANT :
                finding.requirement_outcome === 'FAIL' ? outcomeTone.NON_COMPLIANT :
                finding.requirement_outcome === 'INCONCLUSIVE' ? outcomeTone.INCONCLUSIVE : 'bg-slate-100 text-slate-800'
              }`}>{readable(finding.requirement_outcome)}</span>}
              {!photoStatus[finding.finding ?? ''] && finding.finding && <span className={`rounded px-1.5 py-0.5 text-xs font-medium capitalize ${/UNRESOLVED|EVIDENCE|REVIEW/.test(finding.finding) ? 'bg-amber-100 text-amber-900' : 'bg-slate-100 text-slate-800'}`}>{readable(finding.finding)}</span>}
              {finding.applicability && finding.finding !== 'APPLICABILITY_' + finding.applicability && <span className="text-xs text-slate-700">Applicability: {readable(finding.applicability)}</span>}
            </div>
            <div className="space-y-1 text-slate-700">
              {finding.description && <p>{finding.description}</p>}
              {finding.evidence_state && finding.evidence_state !== finding.finding && <p>Evidence: {readable(finding.evidence_state)}</p>}
              {finding.source ? <a className="underline" href={finding.source} target="_blank" rel="noreferrer">{finding.reference || 'Legal source'}</a> : finding.reference}
              {(finding.source_document || finding.requirement || finding.observed) && <details>
                <summary className={disclosure}>Legal requirement and source details</summary>
                {finding.source_document && <p>{finding.source_document}{finding.pdf_page != null && (finding.pdf_page_end ? ` · PDF pages ${finding.pdf_page} to ${finding.pdf_page_end}` : ` · PDF page ${finding.pdf_page}`)}</p>}
                {finding.requirement && <p>{finding.requirement_summary && <strong>Summary, not a quotation: </strong>}{finding.requirement}</p>}
                {finding.publication_date && <p>Published: {finding.publication_date}</p>}
                {finding.effective_date && <p>Effective date: {finding.effective_date}</p>}
                {finding.verification && <p>Verification: {finding.verification}</p>}
                {Object.entries(finding.observed ?? {}).map(([key, entry]) => <p key={key}>
                  {view.catalogue[key] || key}: {entry.value ?? 'No value recorded'} {entry.source ? `(${entry.source})` : ''}
                </p>)}
              </details>}
            </div>
          </li>;
          const read = current.result.findings.filter(finding => finding.kind !== 'checklist');
          const checklist = current.result.findings.filter(finding => finding.kind === 'checklist');
          const list = 'divide-y divide-slate-200 rounded-lg border border-slate-200';
          return <>
            <ul className={list}>{read.map(findingRow)}</ul>
            {checklist.length > 0 && <details className="text-sm">
              <summary className={disclosure}>Officer checklist: {checklist.length} items photos cannot settle</summary>
              <ul className={list + ' mt-2'}>{checklist.map(findingRow)}</ul>
            </details>}
          </>;
        })()}
      </>}
      {assessmentDetails && <details className="rounded-lg border border-slate-200 p-3 text-sm">
        <summary className={disclosure}>Assessment details and provenance</summary>
        <div className="mt-2 space-y-1 [overflow-wrap:anywhere]">
          {assessmentDetails.result.coverage && assessmentDetails.result.coverage !== (current?.result.outcome_reason || current?.result.coverage) && <p>{assessmentDetails.result.coverage}</p>}
          {!current && assessmentDetails.result.outcome_reason && <p>{assessmentDetails.result.outcome_reason}</p>}
          {!current && assessmentDetails.result.legal_version && <p>Previous ruleset: {rulesetLabel(assessmentDetails.result.legal_version)}</p>}
          {!current && <p>Previous assessment · Declaration revision {assessmentDetails.revision} · Evidence revision {assessmentDetails.evidence_revision ?? 'Unverified'}</p>}
          <p>Assessment recorded: {new Date(assessmentDetails.at).toLocaleString()}</p>
          {assessmentDetails.result.inspection_date && <p>Inspection date: {assessmentDetails.result.inspection_date}</p>}
          {assessmentDetails.result.ocr_evidence_revision != null && <p>OCR evidence revision: {assessmentDetails.result.ocr_evidence_revision}</p>}
          {assessmentDetails.result.catalogue_sha256 && <p>Catalogue SHA-256: {assessmentDetails.result.catalogue_sha256}</p>}
          {assessmentDetails.result.source && <a className="underline" href={assessmentDetails.result.source} target="_blank" rel="noreferrer">Assessment source</a>}
        </div>
      </details>}
      {writable && !current && <button className={primary} disabled={!!drafts || !!editing} onClick={()=>submit(hasHistory?'/reassess':'/assess',{revision:view.revision})}>{hasHistory?'Reassess Compliance':'Assess Compliance'}</button>}
      {(drafts || editing) && <p>Save or cancel declaration edits before assessing.</p>}
    </section>
    {busy && <p role="status">Saving workflow action…</p>}
    <section aria-labelledby="officer-decision" className="space-y-3 border-t border-slate-200 pt-5 text-sm leading-normal text-slate-700">
      <h2 id="officer-decision" className="text-lg font-semibold text-slate-900">Officer final decision</h2>
      <p className="text-sm text-slate-600">Record your own decision from the evidence. A disagreement requires a reason.</p>
      <p className="flex flex-wrap items-center gap-2">
        <span className="font-medium">Recorded decision</span>
        <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${outcomeTone[officerDecision] ?? 'bg-slate-100 text-slate-800'}`}>
          {officerDecision === 'PENDING' ? 'Pending current decision' : outcomeLabel(officerDecision)}
        </span>
      </p>
      {!current && <p>Run a current system assessment to record an independent officer decision.</p>}
      {writable && current && !drafts && !editing && <form className="space-y-3" onSubmit={event => {
        event.preventDefault();
        if (!decisionReady) return;
        void submit('/decisions', { revision: view.revision, assessment_id: current.id,
          expected_sequence: view.decisions[0]?.sequence ?? 0, outcome: decision,
          ...(disagrees ? { reason, explanation: explanation.trim() } : {}) });
      }}>
        <label className="grid max-w-md gap-1 text-sm font-medium">Final decision
          <select className={control + ' w-full min-w-0'} aria-label="Final decision" required value={decision} onChange={event => {
            setDecision(event.target.value); setReason(''); setExplanation('');
          }}>
            <option value="">Choose decision</option>
            {outcomes.map(outcome => <option key={outcome} value={outcome}>{outcomeLabel(outcome)}</option>)}
          </select>
        </label>
        {disagrees && <div className="max-w-2xl space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-3">
          <p id="decision-comparison" className="text-sm text-slate-700">
            A reason is required because your decision ({outcomeLabel(decision)}) differs from the system assessment ({outcomeLabel(current.result.status)}).
          </p>
          <label className="grid gap-1 text-sm font-medium">Disagreement reason
            <select className={control + ' w-full min-w-0'} required value={reason}
              aria-describedby={selectedReason ? 'decision-comparison decision-reason-help' : 'decision-comparison'}
              onChange={event => { setReason(event.target.value); setExplanation(''); }}>
              <option value="">Choose reason</option>
              {reasonOptions.map(([code, label]) => <option key={code} value={code} title={label}>{label}</option>)}
            </select>
          </label>
          {selectedReason && <p id="decision-reason-help" className="text-sm text-slate-700">{selectedReason[2]}</p>}
          {reason === 'OTHER' && <label className="grid gap-1 text-sm font-medium">Explain disagreement
            <textarea className={control + ' w-full min-w-0'} required maxLength={5000} rows={3}
              value={explanation} onChange={event => setExplanation(event.target.value)} />
          </label>}
        </div>}
        <button className={primary} disabled={!decisionReady}>Record decision</button>
      </form>}
    </section>
    {import.meta.env.VITE_REMEDIATION_REVIEW === 'true' && <RemediationReview key={id} id={id} writable={writable}
      revisionKey={view.revision + ':' + view.evidence_revision} onEvidenceChanged={async () => {
        setView(await ApiClient.get<View>(base + '/workflow', { audit_limit: 50 }));
        await onUpdated?.();
      }} />}
    <section aria-labelledby="dossier-lock-title" className="space-y-2 border-t border-slate-200 pt-4 text-sm leading-normal text-slate-700">
      <h2 id="dossier-lock-title" className="text-lg font-semibold text-slate-900">Dossier locking</h2>
      {view.locked ? <p role="status" className="inline-flex rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-800">Docket locked</p> : <>
        <p>{lockingMessages[view.lock_requirement]}</p>
        {needsAcknowledgment && writable && <label className="flex items-start gap-2">
          <input type="checkbox" checked={acknowledged} onChange={event =>
            setAcknowledgedDecision(event.target.checked ? acknowledgmentKey : null)} />
          I acknowledge that the system assessment is inconclusive.
        </label>}
        {writable && <button type="button" className={primary}
          disabled={!canLock || !!drafts || !!editing} onClick={lockDossier}>Lock Docket</button>}
      </>}
    </section>
    <details className="space-y-2 rounded-lg border border-slate-200 p-3 text-sm leading-normal text-slate-700"><summary className={disclosure + ' font-semibold text-slate-900'}>Assessment and decision history</summary>{!view.assessments.length && <p>No assessments recorded.</p>}{view.assessments.map(a=><div className="space-y-1 border-t border-slate-200 pt-2 break-words" key={a.id}>
      Declaration revision {a.revision} · Evidence revision {a.evidence_revision ?? 'Unverified'} · {a.state} · {a.result.status} · {new Date(a.at).toLocaleString()}{a.result.legacy && ' · Historical system result'}
      {view.decisions.filter(d=>d.assessment_id===a.id).map(d=><p className="text-sm text-slate-800" key={d.id}>{d.current ? 'Current' : 'Historical'} decision {d.sequence} · {d.outcome} · {new Date(d.at).toLocaleString()} {view.reasons[d.reason||'']} {d.explanation}</p>)}
    </div>)}</details>
    <details><summary>Declaration revision history</summary>
      {!view.revisions.length && <p>No declaration revisions recorded.</p>}
      {view.revisions.map(revision => <button className={control} key={revision.number}
        onClick={() => openRevision(revision.number)}>Review revision {revision.number}</button>)}
      {archived && <section>
        <h3>Revision {archived.number}</h3>
        <p>{new Date(archived.created_at).toLocaleString()} · {archived.actor ?? 'Historical record'}</p>
        <dl>{Object.entries(archived.fields).map(([field, entry]) => <div key={field}>
          <dt>{view.catalogue[field] ?? (field === 'PACKER' ? 'Packer (historical)' : field)}</dt><dd>{entry.value ?? 'No value recorded'}</dd>
        </div>)}</dl>
        <details><summary>Archived OCR text, image IDs and coordinates</summary>
          <pre className="max-w-full overflow-auto whitespace-pre-wrap [overflow-wrap:anywhere]">{JSON.stringify(archived.snapshot.ocr, null, 2)}</pre>
        </details>
      </section>}
    </details>
    <details><summary>Extraction attempts</summary>
      {!view.attempts.length && <p>No extraction attempts recorded.</p>}
      {view.attempts.map(attempt => <p key={attempt.id}>{attempt.status} · Evidence revision {attempt.evidence_revision} · {new Date(attempt.at).toLocaleString()}</p>)}
    </details>
    <details className="rounded-lg border border-slate-200 p-3">
      <summary className={disclosure + ' text-sm font-semibold'}>
        <h2 className="inline text-base">Audit timeline</h2>
        <span className="ml-2 font-normal text-slate-600">
          {view.audit.length}{view.audit_before ? '+' : ''} {view.audit.length === 1 && !view.audit_before ? 'event' : 'events'}
        </span>
      </summary>
      <div className="mt-3 space-y-2">
        {view.audit_before && <button className={button} onClick={loadOlderAudit} disabled={loadingAudit}>
          {loadingAudit ? 'Loading earlier events…' : 'Load earlier events'}
        </button>}
        {!view.audit.length && <p>No audit events recorded.</p>}
        <ol className="divide-y divide-slate-200">{view.audit.map(event=><li className="break-words py-2 text-sm" key={event.order}>
          <strong>{event.event.replaceAll('_',' ')}</strong> · <time dateTime={event.at}>{new Date(event.at).toLocaleString()}</time> · {event.actor ?? 'Historical record'}
          <details className="mt-1"><summary className={disclosure}>Event details</summary>
            <pre className="max-w-full overflow-auto whitespace-pre-wrap [overflow-wrap:anywhere]">{JSON.stringify(event.details,null,2)}</pre>
          </details>
        </li>)}</ol>
      </div>
    </details>
  </section>;
}
