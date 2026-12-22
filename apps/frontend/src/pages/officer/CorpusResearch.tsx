import { useEffect, useRef, useState, type ReactNode } from 'react';
import { ApiClient } from '../../api/client';
import { isCorpusFailure, researchError } from '../../api/researchErrors';

const releases = '/inspections/remediation/releases';
const button = 'portal-button';
const control = 'portal-control';
const kinds = {
  source: 'Sources', page: 'Pages', provision: 'Provisions', obligation: 'Obligations',
  amendment: 'Amendments', exemption: 'Exemptions', evidence: 'Evidence requirements',
  hindi: 'Hindi comparisons', question: 'Open legal questions', quarantine: 'Quarantine inventory',
  overlay: 'Proposed overlays', applicability: 'Applicability matrix',
};
type Kind = keyof typeof kinds;
export type Pin = { release_id: string; sha256: string };
type Release = Pin & {
  classification: string; validation_status: string; record_counts: Record<string, number>;
  activation_supported: boolean; executable_predicates: number; qualified_legal_approval: string;
  qualified_legal_approvals: number;
};
type ReleaseRow = (Release & { availability: 'VERIFIED' }) |
  { release_id: string; availability: 'UNAVAILABLE'; error: string };
type Page<T> = { items: T[]; next_offset: number | null; total?: number; release_id?: string };
type Edge = { from_kind: Kind; from_id: string; relation: string; to_kind: Kind; to_id: string };
type ResearchRecord = {
  release_id: string; kind: Kind; record_id: string; original: Record<string, unknown>;
  normalized: Record<string, unknown>; relationships: Edge[]; artifacts: { role: string; sha256: string }[];
};
type RecordLocation = { kind: Kind; id: string };

const accepted = {
  id: '900b1047-c3e9-5292-bc96-d59589f7eaa1',
  digest: 'c1c297405f1b6455a26093cc6b02ebd95cd8a3c7b40a3bd748dd505f5a727900',
  counts: {source:41, page:196, provision:181, obligation:23, amendment:19, exemption:11,
    evidence:23, hindi:36, question:6, quarantine:79, overlay:79, applicability:1},
};

function releaseProblem(release: Release) {
  if (release.classification !== 'RESEARCH_CANDIDATE' || release.activation_supported !== false ||
    release.validation_status !== 'VALIDATED_WITH_QUARANTINE' || release.executable_predicates !== 0 ||
    release.qualified_legal_approval !== 'PENDING' || release.qualified_legal_approvals !== 0 || !/^[a-f0-9]{64}$/.test(release.sha256)) {
    return 'Backend release metadata does not establish an eligible research candidate.';
  }
  if (release.release_id === accepted.id || release.sha256 === accepted.digest) {
    if (release.release_id !== accepted.id || release.sha256 !== accepted.digest) return 'Accepted release identity or digest mismatch.';
    const differences = Object.entries(accepted.counts).filter(([key, count]) => release.record_counts?.[key] !== count);
    if (differences.length) return 'Accepted inventory mismatch. ' + differences.map(([key, count]) =>
      `${kinds[key as Kind]} expected ${count}, received ${release.record_counts?.[key] ?? 'no count'}`).join('. ');
  }
  if (Object.keys(kinds).some(key => !Number.isSafeInteger(release.record_counts?.[key]) || release.record_counts[key] < 0)) {
    return 'Backend release inventory is incomplete or invalid.';
  }
  return '';
}

function counts(release: Release) {
  return <dl className="grid grid-cols-2 gap-x-4 gap-y-1 sm:grid-cols-3">
    {Object.entries(kinds).map(([key, label]) => <div key={key}><dt>{label}</dt><dd className="font-semibold">{release.record_counts?.[key] ?? 'Unavailable'}</dd></div>)}
  </dl>;
}

function endpoint(id: string) { return releases + '/' + encodeURIComponent(id); }

export default function CorpusResearch({onSelection, pin, blocked}: {
  onSelection: (pin: Pin | null) => void; pin: Pin | null; blocked: boolean;
}) {
  const [page, setPage] = useState<Page<ReleaseRow>>();
  const [offset, setOffset] = useState(0);
  const [selected, setSelected] = useState<Release>();
  const [loading, setLoading] = useState(true);
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);
  const selectionRequest = useRef(0);
  useEffect(() => {
    let active = true;
    ApiClient.get<Page<ReleaseRow>>(releases, {limit: 5, offset}).then(result => {
      if (active) setPage(result);
    }).catch(error => { if (active) setError(researchError(error)); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [offset, retry]);
  useEffect(() => () => { selectionRequest.current += 1; }, []);

  const choose = async (row: Release) => {
    const request = ++selectionRequest.current;
    setChecking(true); setError(''); setSelected(undefined); onSelection(null);
    try {
      const detail = await ApiClient.get<Release>(endpoint(row.release_id));
      if (request !== selectionRequest.current) return;
      if (detail.release_id !== row.release_id || detail.sha256 !== row.sha256) throw new Error('Release identity or SHA-256 digest mismatch.');
      const problem = releaseProblem(detail);
      if (problem) throw new Error(problem);
      setSelected(detail);
      onSelection({release_id: detail.release_id, sha256: detail.sha256});
    } catch (error) {
      if (request === selectionRequest.current) setError(researchError(error));
    } finally {
      if (request === selectionRequest.current) setChecking(false);
    }
  };
  const loadPage = (target: number) => {
    setLoading(true); setPage(undefined); setError(''); setOffset(target); setRetry(value => value + 1);
  };

  return <section aria-label="Persisted legal corpus research" className="space-y-3">
    <h3 className="font-semibold">Persisted legal corpus research</h3>
    <p>Research candidate only. This is not a legally approved compliance determination. Record the officer decision in the ordinary dossier workflow.</p>
    {loading && <p role="status">Loading research releases…</p>}
    {checking && <p role="status">Verifying selected release…</p>}
    {error && <p role="alert">{error}</p>}
    {!selected && !checking && <p>Choose a verified release to explore its records and pin a candidate assessment.</p>}
    {!loading && !page && <button className={button} onClick={() => loadPage(offset)}>Retry releases</button>}
    {page && !page.items.length && <p>No research releases are available on this page.</p>}
    <ul className="space-y-2">{page?.items.map(row => {
      const problem = row.availability === 'VERIFIED' ? releaseProblem(row) : row.error;
      return <li key={row.release_id} className="space-y-1 rounded border border-slate-200 p-3">
        <p className="break-all">{row.release_id}</p>
        <p>Availability {row.availability} · Integrity {row.availability === 'VERIFIED' ? 'verified by backend' : 'unavailable'}</p>
        {row.availability === 'VERIFIED' && <>
          <p>{row.classification} · {row.validation_status}</p>
          <p className="break-all">SHA-256 {row.sha256}</p>
          {counts(row)}
          <button className={button} disabled={blocked || checking || !!problem}
            aria-pressed={row.release_id === pin?.release_id}
            onClick={() => void choose(row)}>Select release {row.release_id}</button>
        </>}
        {problem && <p role="alert">{problem}</p>}
      </li>;
    })}</ul>
    <nav aria-label="Release pages" className="flex flex-wrap gap-2">
      <button className={button} disabled={loading || !offset} onClick={() => loadPage(Math.max(0, offset - 5))}>Previous releases</button>
      <button className={button} disabled={loading || page?.next_offset == null} onClick={() => loadPage(page!.next_offset!)}>Next releases</button>
    </nav>
    {selected && <section className="space-y-2 rounded border border-slate-200 p-3">
      <h4 className="font-semibold">Selected research release</h4>
      <p className="break-all">{selected.release_id}</p>
      <p className="break-all">SHA-256 {selected.sha256}</p>
      <p>{selected.classification} · {pin ? 'Integrity verified by backend' : 'Release needs re-verification'} · {selected.validation_status}</p>
      {counts(selected)}
      <p>Executable predicates {selected.executable_predicates} · Qualified legal approval pending ({selected.qualified_legal_approvals} approved)</p>
      <RecordExplorer key={selected.release_id} release={selected} onSelection={onSelection} />
    </section>}
  </section>;
}

function RecordExplorer({release, onSelection}: {release: Release; onSelection: (pin: Pin | null) => void}) {
  const base = endpoint(release.release_id) + '/records/';
  const [tab, setTab] = useState<Kind>('source');
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<Page<ResearchRecord>>();
  const [request, setRequest] = useState<RecordLocation>();
  const [detail, setDetail] = useState<ResearchRecord>();
  const [search, setSearch] = useState('');
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [listError, setListError] = useState('');
  const [detailError, setDetailError] = useState('');
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    const {signal} = controller;
    async function load() {
      if (!query) return ApiClient.get<Page<ResearchRecord>>(base + tab, {limit:20, offset}, signal);
      const matches: ResearchRecord[] = [];
      let next: number | null = 0;
      while (!signal.aborted && next !== null) {
        const result: Page<ResearchRecord> = await ApiClient.get(base + tab, {limit:50, offset:next}, signal);
        if (result.release_id !== release.release_id) throw new Error('CORPUS_INTEGRITY_FAILURE: Record page belongs to a different release.');
        matches.push(...result.items.filter(record => JSON.stringify(record).toLocaleLowerCase().includes(query)));
        if (result.next_offset !== null && result.next_offset <= next) throw new Error('Invalid record pagination.');
        next = result.next_offset;
      }
      return {release_id: release.release_id, total: matches.length, items: matches.slice(offset, offset + 20),
        next_offset: matches.length > offset + 20 ? offset + 20 : null};
    }
    load().then(result => {
      if (result.release_id !== release.release_id ||
        result.items.some(row => row.release_id !== release.release_id || row.kind !== tab)) {
        throw new Error('CORPUS_INTEGRITY_FAILURE: Record page belongs to a different release or record type.');
      }
      if (!signal.aborted) setPage(result);
    }).catch(error => { if (!signal.aborted) {
      setListError(researchError(error));
      if (isCorpusFailure(error)) onSelection(null);
    } })
      .finally(() => { if (!signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [base, tab, offset, query, retry, release.release_id, onSelection]);
  useEffect(() => {
    if (!request) return;
    let active = true;
    ApiClient.get<ResearchRecord>(base + request.kind + '/' + encodeURIComponent(request.id)).then(row => {
      if (row.release_id !== release.release_id || row.kind !== request.kind || row.record_id !== request.id) {
        throw new Error('CORPUS_INTEGRITY_FAILURE: Record identity differs from the requested release or record.');
      }
      if (active) setDetail(row);
    }).catch(error => { if (active) {
      setDetailError(researchError(error));
      if (isCorpusFailure(error)) onSelection(null);
    } })
      .finally(() => { if (active) setDetailLoading(false); });
    return () => { active = false; };
  }, [base, request, release.release_id, onSelection]);

  function open(location: RecordLocation) {
    setDetail(undefined); setDetailError(''); setDetailLoading(true); setRequest(location);
  }
  function browse(kind: Kind, start: number, term: string) {
    setPage(undefined); setListError(''); setLoading(true); setTab(kind); setOffset(start);
    setQuery(term); setRetry(value => value + 1);
  }
  const recordLabel = (row: ResearchRecord) =>
    String(row.normalized.title ?? row.original.exact_provision_identifier ?? row.original.instrument_title ?? row.original.reason ?? '');

  return <section aria-label="Research record explorer" className="space-y-3">
    <h4 className="font-semibold">Research record explorer</h4>
    <div className="flex flex-wrap gap-2">
      <button className={button} onClick={() => {setSearch(''); browse('quarantine', 0, '');}}>View quarantine inventory</button>
      <button className={button} onClick={() => {setSearch(''); browse('question', 0, '');}}>View open legal questions</button>
    </div>
    <label>Record type <select className={control} value={tab} onChange={event => {
      setSearch(''); browse(event.target.value as Kind, 0, '');
    }}>{Object.entries(kinds).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
    <form className="flex flex-wrap items-end gap-2" onSubmit={event => {
      event.preventDefault(); browse(tab, 0, search.trim().toLocaleLowerCase());
    }}>
      <label>Search records <input className={control} value={search} onChange={event => setSearch(event.target.value)} /></label>
      <button className={button}>Search</button>
      {query && <button type="button" className={button} onClick={() => {setSearch(''); browse(tab, 0, '');}}>Clear search</button>}
    </form>
    {tab === 'quarantine' && <p>Review pending. Execution blockers and proposed corrections are shown as research records.</p>}
    {tab === 'overlay' && <p>Proposed overlays are unapplied.</p>}
    {loading && <p role="status">{query ? 'Searching record pages…' : 'Loading records…'}</p>}
    {listError && <p role="alert">{listError}</p>}
    {page && <p role="status">{page.total ?? page.items.length} records{query ? ' matched' : ''}.</p>}
    {page && !page.items.length && <p>No matching records.</p>}
    <ul className="space-y-1">{page?.items.map(row => <li key={row.record_id}>
      <button className={button + ' max-w-full text-left'} onClick={() => open({kind:tab, id:row.record_id})}>
        {row.record_id}{recordLabel(row) && ' · ' + recordLabel(row)}
      </button>
    </li>)}</ul>
    <nav aria-label="Record pages" className="flex flex-wrap gap-2">
      <button className={button} disabled={loading || offset === 0} onClick={() => browse(tab, Math.max(0, offset - 20), query)}>Previous records</button>
      <button className={button} disabled={loading || page?.next_offset == null} onClick={() => browse(tab, page!.next_offset!, query)}>Next records</button>
    </nav>
    {detailLoading && <p role="status">Loading record detail…</p>}
    {detailError && <p role="alert">{detailError}</p>}
    {detail && <RecordDetail key={detail.kind + ':' + detail.record_id} row={detail} open={open} onSelection={onSelection} />}
  </section>;
}

function RecordDetail({row, open, onSelection}: {
  row: ResearchRecord; open: (location: RecordLocation) => void; onSelection: (pin: Pin | null) => void;
}) {
  const [pdf, setPdf] = useState<{url:string; page?:number; id:string}>();
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const mounted = useRef(false);
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  useEffect(() => { heading.current?.focus(); }, []);
  useEffect(() => () => { if (pdf) URL.revokeObjectURL(pdf.url); }, [pdf]);
  const original = row.original;
  const normalized = row.normalized;
  const sid = String(normalized.source_id ?? original.source_id ?? (row.kind === 'source' ? row.record_id : ''));
  const pageIndices = Array.isArray(normalized.pdf_page_indices) ? normalized.pdf_page_indices : [normalized.pdf_page_index];
  const citations = Array.isArray(original.references) ? original.references as {source_id:string; pdf_pages?:number[]; sha256?:string}[] : [];
  const pdfLinks = new Map<string, {id:string; page?:number}>();
  if (/^SRC-\d+$/.test(sid)) pdfLinks.set(sid, {id:sid, page:typeof pageIndices[0] === 'number' ? pageIndices[0] : undefined});
  for (const ref of citations) if (/^SRC-\d+$/.test(ref.source_id)) {
    const page = ref.pdf_pages?.[0];
    if (!pdfLinks.has(ref.source_id) || (page && !pdfLinks.get(ref.source_id)?.page)) {
      pdfLinks.set(ref.source_id, {id:ref.source_id, page});
    }
  }
  if (row.kind === 'hindi') pdfLinks.set('SRC-029', {id:'SRC-029', page:Number(original.hindi_page_index)});
  const value = (label: string, raw: unknown): ReactNode => raw == null || raw === '' ? null :
    <div key={label}><dt className="font-medium">{label}</dt><dd className="break-words">{Array.isArray(raw) ? raw.join(', ') : String(raw)}</dd></div>;

  const readPdf = async (source: {id:string; page?:number}) => {
    setLoading(true); setPdf(undefined); setError('');
    try {
      const blob = await ApiClient.getPdf(endpoint(row.release_id) + '/sources/' + encodeURIComponent(source.id) + '/pdf');
      if (mounted.current) setPdf({...source, url:URL.createObjectURL(blob)});
    } catch (error) {
      if (mounted.current) {
        setError(researchError(error));
        if (isCorpusFailure(error)) onSelection(null);
      }
    } finally { if (mounted.current) setLoading(false); }
  };
  const related = row.relationships.map(edge => {
    const outgoing = edge.from_kind === row.kind && edge.from_id === row.record_id;
    return {kind: outgoing ? edge.to_kind : edge.from_kind, id: outgoing ? edge.to_id : edge.from_id, relation: edge.relation};
  });
  const affectedIds = row.kind === 'quarantine' || row.kind === 'overlay'
    ? [...new Set(JSON.stringify(original.original ?? {}).match(/\b(?:SRC|PROV|OBL|AMD|EXM|UQ)-\d+\b/g) ?? [])]
    : [];
  return <article aria-label={`Record ${row.record_id}`} className="space-y-2 rounded border border-slate-300 p-3">
    <h5 ref={heading} tabIndex={-1} className="font-semibold focus-visible:outline-2 focus-visible:outline-blue-600">
      {row.record_id} · {kinds[row.kind]}
    </h5>
    <p className="break-all text-sm text-slate-600">Research release {row.release_id}</p>
    {row.record_id === 'UQ-006' && <p>Hindi–English Rule 31(2) discrepancy · Pending bilingual legal review.</p>}
    {row.kind === 'question' && <p className="max-w-full overflow-auto whitespace-pre-wrap [overflow-wrap:anywhere]">{String(original.section ?? '')}</p>}
    {row.kind === 'provision' && <p className="max-w-full overflow-auto whitespace-pre-wrap [overflow-wrap:anywhere]">{String(original.exact_extracted_legal_wording ?? '')}</p>}
    {row.kind === 'hindi' && <>
      <p lang="hi" className="whitespace-pre-wrap">{String(original.hindi_excerpt ?? '')}</p>
      <p lang="en" className="whitespace-pre-wrap">{String(original.english_excerpt ?? '')}</p>
    </>}
    <dl className="grid gap-2 sm:grid-cols-2">
      {value('Clause', original.exact_provision_identifier)}
      {value('Parent provision', original.parent_provision)}
      {value('Source document', sid)}
      {value('Physical PDF pages', normalized.pdf_page_indices ?? normalized.pdf_page_index ?? original.page_index)}
      {value('Language', original.original_language ?? normalized.language ?? original.language)}
      {value('Extraction status', original.extraction_status ?? original.text_extracted)}
      {value('OCR status or confidence', original.ocr_status ?? original.ocr_confidence_assessed)}
      {value('OCR method', original.ocr_method ?? normalized.ocr_method)}
      {value('Visual verification', original.visual_verification_status ?? original.visual_inspection_status)}
      {value('Inspected page coverage', normalized.visual_page_coverage)}
      {value('Effective date status', normalized.effective_date_status ?? original.effective_date_reconciled)}
      {value('Amendment status', original.amendment_status)}
      {value('Legal review', original.legal_interpretation_status ?? original.legal_approval_status ?? original.bilingual_review_status ?? original.review_status ?? normalized.status)}
      {value('Reason for quarantine', original.reason)}
      {value('Affected record IDs in original data', affectedIds.length ? affectedIds : null)}
      {value('Required reviewer', original.reviewer)}
      {value('Blocks execution', original.blocks_execution)}
      {normalized.applied === false && value('Overlay status', 'Unapplied')}
      {row.kind === 'provision' && value('Quarantine links', related.filter(link => link.kind === 'quarantine').map(link => link.id))}
    </dl>
    {row.kind === 'question' && row.release_id === accepted.id &&
      <button className={button} onClick={() => open({kind:'quarantine', id:'open-question:' + row.record_id})}>
        Review question citations and quarantine
      </button>}
    {citations.length > 0 && <ul>{citations.map((ref, index) => <li key={index} className="break-words">
      {ref.source_id} · physical pages {ref.pdf_pages?.join(', ')}{ref.sha256 && <span className="break-all"> · SHA-256 {ref.sha256}</span>}
    </li>)}</ul>}
    <div className="flex flex-wrap gap-2">{[...pdfLinks.values()].map(source => <button key={source.id} className={button}
      disabled={loading} onClick={() => void readPdf(source)}>Load source PDF {source.id}</button>)}</div>
    {loading && <p role="status">Verifying source PDF…</p>}
    {error && <p role="alert">{error}</p>}
    {pdf && <a href={pdf.url + (pdf.page ? '#page=' + pdf.page : '')} target="_blank" rel="noopener noreferrer">
      Open verified PDF {pdf.id} in a new tab
    </a>}
    {related.length > 0 && <details open={row.kind === 'question'}><summary>Related records and citations ({related.length})</summary>
      <ul className="mt-2 flex flex-wrap gap-2">{related.map((link, index) => <li key={index}>
        <button className={button} onClick={() => open(link)}>{link.id} · {link.relation.replaceAll('_', ' ')}</button>
      </li>)}</ul>
    </details>}
    {row.artifacts.length > 0 && <details><summary>Artifact SHA-256 digests</summary><ul>{row.artifacts.map((item, index) =>
      <li className="break-all" key={index}>{item.role} · {item.sha256}</li>)}</ul></details>}
    {original.proposal != null && <details><summary>Proposed correction</summary>
      <pre className="max-w-full overflow-auto whitespace-pre-wrap [overflow-wrap:anywhere]">{JSON.stringify(original.proposal, null, 2)}</pre></details>}
    <details><summary>Original source data</summary><pre className="max-w-full overflow-auto whitespace-pre-wrap [overflow-wrap:anywhere]">{JSON.stringify(original, null, 2)}</pre></details>
    {Object.keys(normalized).length > 0 && <details><summary>Normalized research data</summary>
      <pre className="max-w-full overflow-auto whitespace-pre-wrap [overflow-wrap:anywhere]">{JSON.stringify(normalized, null, 2)}</pre></details>}
  </article>;
}
