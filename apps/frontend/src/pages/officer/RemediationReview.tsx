import { useEffect, useState, type FormEvent } from 'react';
import { ApiClient } from '../../api/client';
import { inspectionsApi } from '../../api/inspections';
import { isCorpusFailure, researchError } from '../../api/researchErrors';
import CorpusResearch, { type Pin } from './CorpusResearch';

type FactSpec = { kind: 'date' | 'boolean' | 'text' | 'quantity'; role: string; condition: string; source_types: string[] };
type Rule = { id: string; requirement: string; event_basis: string | null; facts: Record<string, FactSpec> };
type Context = {
  binding: {
    dossier_id: string; product_id: string; package_id: string; layer: string;
    evidence_revision: number; declaration_revision: number; rulebook_version: string;
  };
  locked: boolean;
  dossier_generation?: number;
  sources: { id: string; sha256: string; type: string; uploaded_at: string }[];
  assessments: { id: string; event_date: string; jurisdiction: string; corpus_release?: Pin | null }[];
};
type Observation = {
  key: string; role: string; source_id: string; source_sha256: string; captured_on: string; note: string;
  value: { kind: string; value: string | boolean; unit?: string; surface?: string };
  region?: number[]; qr_payload?: string; qr_source_id?: string; verified: boolean;
};
type Assessment = {
  id: string; outcome: string; stale: boolean; reason: string;
  stale_reasons?: string[];
  actor_id?: string;
  binding?: Context['binding'] & {
    image_ids: string[]; dossier_generation?: number; event_date: string; event_basis: string;
    jurisdiction: string; officer_id?: string;
  };
  sources?: {id: string; sha256: string}[];
  corpus_release?: Pin & {
    classification: string; qualification_status: string; imported_predicates_executed: number;
    open_question_ids: string[]; quarantine_ids: string[];
    referenced_provisions: {provision_id:string; source_id:string; source_sha256:string; pdf_pages:number[]; clause:string}[];
  };
  findings: { id: string; state: string; checks: Record<string, boolean | string>;
    facts: Record<string, string>; review_question: string | null;
    technical_state?: string; finding_origin?: string; applicability?: string;
    research_mapping?: {status:string; provision_id:string | null; open_question_ids:string[];
      quarantine_ids:string[]; qualified_legal_approval:string};
    citation: { official_url: string | null; source_id: string; pdf_page: number | null; clause: string; source_sha256?: string } }[];
};

const control = 'portal-control';
const button = 'portal-button';
const display = (value: string) => value.replaceAll('_', ' ').replaceAll('-', ' ');
const fieldsFor = (form: FormData, key: string) => String(form.get(key) ?? '');
const scopes = 'AN AP AR AS BR CH CT DH DL GA GJ HP HR JH JK KA KL LA LD MH ML MN MP MZ NL OD PB PY RJ SK TN TR TS UK UP WB'.split(' ');

export default function RemediationReview({id, writable, revisionKey, onEvidenceChanged}: {
  id: string; writable: boolean; revisionKey: string; onEvidenceChanged: () => Promise<void>;
}) {
  const base = '/inspections/' + encodeURIComponent(id) + '/remediation';
  const downloadFindings = async (event: React.MouseEvent<HTMLAnchorElement>, assessmentId: string) => {
    event.preventDefault();
    try {
      const blob = await ApiClient.getBlob(base + '/assessments/' + assessmentId + '?download=true');
      const link = document.createElement('a');
      link.href = URL.createObjectURL(blob);
      link.download = 'review-' + assessmentId + '.json';
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    } catch (error) {
      setError(researchError(error));
    }
  };

  const [context, setContext] = useState<Context>();
  const [contextRevision, setContextRevision] = useState('');
  const [rules, setRules] = useState<Rule[]>([]);
  const [ruleId, setRuleId] = useState('');
  const [key, setKey] = useState('');
  const [observations, setObservations] = useState<Observation[]>([]);
  const [result, setResult] = useState<Assessment>();
  const [assessmentId, setAssessmentId] = useState<string>();
  const [resultLoading, setResultLoading] = useState(false);
  const [resultEpoch, setResultEpoch] = useState(0);
  const [verifiedAt, setVerifiedAt] = useState('');
  const [mode, setMode] = useState<'bundled' | 'research'>('bundled');
  const [pin, setPin] = useState<Pin | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    ApiClient.get<Context>(base).then(async view => {
      const rulebook = await ApiClient.get<{rules: Rule[]}>(
        '/inspections/remediation/rulebooks/' + encodeURIComponent(view.binding.rulebook_version));
      if (!active) return;
      setContext(view);
      setContextRevision(revisionKey);
      setRules(rulebook.rules.filter(rule => rule.event_basis));
    }).catch(error => { if (active) setError(researchError(error)); });
    return () => { active = false; };
  }, [base, revisionKey]);

  const rule = rules.find(rule => rule.id === ruleId);
  const spec = rule?.facts[key];
  const listing = rule?.event_basis === 'listing_event' || observations.some(fact => fact.role === 'LISTING');
  const sources = context?.sources.filter(source => spec?.source_types.includes(source.type)) ?? [];
  const canPin = !!pin && context?.dossier_generation != null && contextRevision === revisionKey;
  const freshnessKey = `${base}:${revisionKey}:${assessmentId ?? ''}:${resultEpoch}`;
  const recheck = () => { setResult(undefined); setResultEpoch(epoch => epoch + 1); };
  useEffect(() => {
    if (!assessmentId) return;
    let active = true;
    ApiClient.get<Assessment>(base + '/assessments/' + encodeURIComponent(assessmentId)).then(snapshot => {
      if (active) { setResult(snapshot); setVerifiedAt(freshnessKey); }
    }).catch(error => { if (active) setError(researchError(error)); })
      .finally(() => { if (active) setResultLoading(false); });
    return () => { active = false; };
  }, [base, assessmentId, freshnessKey]);
  useEffect(() => {
    if (!assessmentId) return;
    const refresh = () => { setResultLoading(true); setResultEpoch(epoch => epoch + 1); };
    window.addEventListener('focus', refresh);
    return () => window.removeEventListener('focus', refresh);
  }, [assessmentId]);
  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    setError('');
    try { await action(); } catch (error) { setError(researchError(error)); } finally { setBusy(false); }
  };

  const add = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!spec) return;
    const form = new FormData(event.currentTarget);
    const source = sources.find(source => source.id === fieldsFor(form, 'source'));
    if (!source) return;
    const raw = fieldsFor(form, 'value');
    const value: Observation['value'] = {kind: spec.kind, value: spec.kind === 'boolean' ? raw === 'true' : raw};
    if (spec.kind === 'quantity') {
      value.unit = fieldsFor(form, 'unit');
      value.surface = fieldsFor(form, 'surface');
    }
    const fact: Observation = {key, role: spec.role, source_id: source.id, source_sha256: source.sha256,
      captured_on: fieldsFor(form, 'captured'), value, note: fieldsFor(form, 'note'), verified: form.has('verified')};
    if (spec.role === 'QR') {
      fact.qr_payload = fieldsFor(form, 'payload') || undefined;
      fact.region = ['left', 'top', 'right', 'bottom'].map(position => Number(fieldsFor(form, position)));
    }
    if (key === 'printed_scan_instruction' && value.value === true) {
      fact.qr_source_id = fieldsFor(form, 'linkedQr') || undefined;
    }
    setObservations(entries => [...entries, fact]);
    event.currentTarget.reset();
  };

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!context || context.locked || !writable || busy || !rule || !observations.length ||
      (mode === 'research' && !canPin)) return;
    const form = new FormData(event.currentTarget);
    const binding = {...context.binding, event_basis: rule.event_basis, event_date: fieldsFor(form, 'event'),
      jurisdiction: fieldsFor(form, 'jurisdiction'), listing: listing ? {
        listing_id: fieldsFor(form, 'listing'), seller_id: fieldsFor(form, 'seller'),
        observed_at: new Date(fieldsFor(form, 'observed')).toISOString(),
      } : null};
    void run(async () => {
      const saved = await ApiClient.post<{id: string}>(base + '/assessments', {
        binding, facts: observations,
        ...(mode === 'research' ? {corpus_release: pin, dossier_generation: context.dossier_generation} : {}),
      }).catch(error => {
        if (mode === 'research' && isCorpusFailure(error)) setPin(null);
        throw error;
      });
      setAssessmentId(saved.id);
      setResultLoading(true);
      recheck();
      setContext(await ApiClient.get<Context>(base));
      setObservations([]);
    });
  };

  return <details className="space-y-3 border-t border-slate-200 pt-4">
    <summary className="font-semibold">Candidate legal review</summary>
    <p>Candidate findings require qualified legal review. Record the officer decision in the ordinary dossier workflow.</p>
    <label>Candidate mode <select className={control} value={mode} disabled={busy} onChange={event => {
      setMode(event.target.value as typeof mode); setPin(null); setError('');
      setRuleId(''); setKey(''); setObservations([]);
    }}>
      <option value="bundled">Existing bundled candidate</option>
      <option value="research">Persisted legal corpus research</option>
    </select></label>
    {mode === 'research' && <CorpusResearch blocked={busy} onSelection={setPin} pin={pin} />}
    {mode === 'research' && pin && context?.dossier_generation == null &&
      <p role="alert">Dossier generation is unavailable. Reload the dossier before saving a research assessment.</p>}
    {error && <p role="alert">{error}</p>}
    {writable && context && !context.locked && (mode === 'bundled' || pin) && <>
      {mode === 'research' && <h4 className="font-semibold">Existing bounded technical checks</h4>}
      <form className="space-y-2" onSubmit={event => {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        const file = form.get('file');
        if (!(file instanceof File) || !file.size) return;
        void run(async () => {
          await inspectionsApi.uploadImage(id, file, fieldsFor(form, 'imageType'));
          if (assessmentId) { setResultLoading(true); recheck(); }
          setContext(await ApiClient.get<Context>(base));
          await onEvidenceChanged();
        });
      }}>
        <label>Attach evidence image <input name="file" type="file" accept="image/png,image/jpeg,image/webp" required /></label>
        <label>Evidence type <select name="imageType" className={control}>
          <option value="EVIDENCE">Document or listing capture</option><option value="LABEL">Package label</option>
          <option value="QR">Package QR image</option>
        </select></label>
        <button className={button} disabled={busy}>Upload evidence</button>
      </form>
      <label>Rule <select aria-label="Rule" className={control} value={ruleId}
        onChange={event => {setRuleId(event.target.value); setKey(''); setObservations([]);}}>
        <option value="">Select rule</option>
        {rules.map(item => <option key={item.id} value={item.id}>{display(item.id)}</option>)}
      </select></label>
      {rule && <>
        <p>{rule.requirement}</p>
        <ul>{Object.entries(rule.facts).map(([fact, requirement]) => {
          const recorded = observations.filter(observation => observation.key === fact);
          return <li key={fact}>{display(fact)} · {requirement.condition} · {
            recorded.some(observation => observation.verified) ? 'attested' : recorded.length ? 'awaiting verification' : 'missing'
          }</li>;
        })}</ul>
        <label>Fact to record <select aria-label="Fact to record" className={control} value={key} onChange={event => setKey(event.target.value)}>
          <option value="">Select fact</option>
          {Object.keys(rule.facts).map(name => <option key={name} value={name}>{display(name)}</option>)}
        </select></label>
        {spec && <form key={key} className="space-y-2" onSubmit={add}>
          <label>Evidence source <select name="source" className={control} required defaultValue="">
            <option value="">Select {display(spec.role)} source</option>
            {sources.map(source => <option key={source.id} value={source.id}>
              {source.type} · {source.uploaded_at.slice(0, 10)} · {source.id.slice(0, 8)}
            </option>)}
          </select></label>
          <label>Capture or document date <input name="captured" type="date" className={control} required /></label>
          <label>Observed value {spec.kind === 'boolean' ?
            <select name="value" className={control} defaultValue="" required>
              <option value="">Select observation</option><option value="true">Yes</option><option value="false">No</option>
            </select> :
            <input name="value" type={spec.kind === 'date' ? 'date' : 'text'} className={control} required />
          }</label>
          {spec.kind === 'quantity' && <>
            <label>Unit <select name="unit" className={control}>
              {['g', 'kg', 'ml', 'L', 'mm', 'cm', 'm', 'cm2', 'm2'].map(unit => <option key={unit}>{unit}</option>)}
            </select></label>
            <label>Measured surface or contents <input name="surface" className={control} required /></label>
          </>}
          {spec.role === 'QR' && <>
            <label>Decoded payload, if readable <input name="payload" className={control} maxLength={2048} /></label>
            {['left', 'top', 'right', 'bottom'].map(position => <label key={position}>QR {position} (0–1)
              <input name={position} type="number" min="0" max="1" step="any" className={control} required />
            </label>)}
          </>}
          {key === 'printed_scan_instruction' && <label>QR shown by this instruction
            <select name="linkedQr" className={control} defaultValue="">
              <option value="">Select QR source when instruction is present</option>
              {context.sources.filter(source => source.type === 'QR').map(source =>
                <option value={source.id} key={source.id}>QR · {source.id.slice(0, 8)}</option>)}
            </select>
          </label>}
          <label>Evidence locator and observation note <input name="note" className={control} maxLength={400} required /></label>
          <label><input name="verified" type="checkbox" /> I verified this observation against the selected source</label>
          <button className={button} disabled={busy || !sources.length}>Add observation</button>
        </form>}
        {observations.length > 0 && <ul>{observations.map((observation, index) => <li key={index}>
          {display(observation.key)} · {String(observation.value.value)} · {observation.note}{' '}
          <button className={button} onClick={() => setObservations(entries => entries.filter((_, i) => i !== index))}>Remove</button>
        </li>)}</ul>}
        <form className="space-y-2" onSubmit={submit}>
          <label>Legal event date <input name="event" type="date" className={control} required /></label>
          <label>Jurisdiction <select name="jurisdiction" className={control} defaultValue="" required>
            <option value="">Select State or Union Territory code</option>
            {scopes.map(scope => <option key={scope}>IN-{scope}</option>)}
          </select></label>
          {listing && <>
            <label>Listing ID <input name="listing" className={control} required /></label>
            <label>Seller ID <input name="seller" className={control} required /></label>
            <label>Observation time <input name="observed" type="datetime-local" className={control} required /></label>
          </>}
          <button className={button} disabled={busy || !observations.length || (mode === 'research' && !canPin)}>
            {mode === 'research' ? 'Save corpus-pinned candidate assessment' : 'Save candidate assessment'}
          </button>
        </form>
      </>}
    </>}
    {context?.assessments.length ? <h4 className="font-semibold">Candidate assessment history</h4> : null}
    {context?.assessments.map(assessment => <div key={assessment.id} className="space-y-1">
      <button className={button} disabled={busy} onClick={() => {
        setError(''); setAssessmentId(assessment.id); setResultLoading(true); recheck();
      }}>Review {assessment.event_date} · {assessment.jurisdiction}{assessment.corpus_release ? ' · Corpus-pinned' : ''}</button>
      {assessment.corpus_release && <p className="break-all">Release {assessment.corpus_release.release_id} · SHA-256 {assessment.corpus_release.sha256}</p>}
    </div>)}
    {resultLoading && <p role="status">Verifying assessment snapshot and freshness…</p>}
    {result && verifiedAt === freshnessKey && <section className="space-y-2">
      <h3>{result.outcome}{result.stale ? ' · Historical snapshot' : ''}</h3>
      {result.stale && <p role="status" className="font-semibold">Stale assessment. {result.stale_reasons?.map(display).join(', ')}</p>}
      <p>{result.reason}</p>
      {result.corpus_release && <SnapshotProvenance result={result} />}
      <a href="#remediation-review" onClick={event => void downloadFindings(event, result.id)}>Download candidate findings</a>
      {result.findings.filter(finding => result.corpus_release || !ruleId || finding.id === ruleId).map(finding => <details key={finding.id}>
        <summary>{display(finding.id)} · {display(finding.state)}</summary>
        <p>{finding.citation.source_id} · {finding.citation.clause} · page {finding.citation.pdf_page ?? 'unknown'}</p>
        {finding.research_mapping && <>
          <p>{finding.finding_origin === 'EXISTING_BOUNDED_CANDIDATE' ? 'Existing bounded technical check' : 'Existing review catalogue'}</p>
          <p>Technical evidence state {display(finding.technical_state ?? finding.state)}</p>
          <p>{finding.research_mapping.status === 'SUPPORTED' ? 'Source-supported citation' : 'Research mapping ' + display(finding.research_mapping.status)}
            {finding.research_mapping.provision_id && ' · ' + finding.research_mapping.provision_id}</p>
          <p>{finding.applicability ? 'Applicability: ' + display(finding.applicability) : 'Applicability not established in this snapshot.'}</p>
          <p>Qualified legal approval pending.</p>
          {finding.research_mapping.open_question_ids.length > 0 && <p>Open questions {finding.research_mapping.open_question_ids.join(', ')}</p>}
          {finding.research_mapping.quarantine_ids.length > 0 && <p>Quarantine {finding.research_mapping.quarantine_ids.join(', ')}</p>}
        </>}
        <ul>{Object.entries({...finding.facts, ...finding.checks}).map(([key, value]) =>
          <li key={key}>{display(key)} · {display(String(value))}</li>)}</ul>
        {finding.review_question && <p>{finding.review_question}</p>}
      </details>)}
    </section>}
  </details>;
}

function SnapshotProvenance({result}: {result: Assessment}) {
  const release = result.corpus_release!;
  const binding = result.binding;
  const fields = [
    ['Release ID', release.release_id], ['Release SHA-256', release.sha256], ['Classification', release.classification],
    ['Candidate evaluator', binding?.rulebook_version], ['Declaration revision', binding?.declaration_revision],
    ['Evidence revision', binding?.evidence_revision], ['Dossier generation', binding?.dossier_generation],
    ['Actor', result.actor_id], ['Assigned officer', binding?.officer_id], ['Legal event', binding?.event_date],
    ['Event basis', binding?.event_basis], ['Jurisdiction', binding?.jurisdiction],
    ['Imported predicates executed', release.imported_predicates_executed],
  ];
  return <section aria-label="Assessment provenance" className="space-y-2 rounded border border-slate-200 p-3">
    <h4 className="font-semibold">Pinned research snapshot</h4>
    <p>Research candidate only. Qualified legal approval is pending.</p>
    <dl className="grid gap-2 sm:grid-cols-2">{fields.map(([label, value]) => <div key={label} className="min-w-0">
      <dt className="font-medium">{label}</dt><dd className="break-all">{value ?? 'Unavailable'}</dd>
    </div>)}</dl>
    <details><summary>Image manifest ({binding?.image_ids.length ?? 0})</summary>
      <ul>{binding?.image_ids.map(id => <li key={id} className="break-all">{id}
        {result.sources?.find(source => source.id === id)?.sha256 && ' · SHA-256 ' + result.sources.find(source => source.id === id)!.sha256}
      </li>)}</ul>
    </details>
    <details><summary>Referenced provisions and source digests ({release.referenced_provisions.length})</summary>
      <ul>{release.referenced_provisions.map(item => <li className="break-words" key={item.provision_id}>
        {item.provision_id} · {item.source_id} · physical pages {item.pdf_pages.join(', ')} · {item.clause}
        <p className="break-all">SHA-256 {item.source_sha256}</p>
      </li>)}</ul>
    </details>
    <p>Open questions {release.open_question_ids.join(', ')}</p>
    <details><summary>Quarantine IDs ({release.quarantine_ids.length})</summary>
      <ul>{release.quarantine_ids.map(id => <li key={id}>{id}</li>)}</ul>
    </details>
  </section>;
}
