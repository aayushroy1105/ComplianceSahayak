import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { after, before, test } from 'node:test';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { preview } from 'vite';

const playwright = process.env.PLAYWRIGHT_MODULE;
const { chromium } = await import(playwright ? pathToFileURL(playwright).href : 'playwright');
let browser;
let server;
let origin;
const liveBackend = process.env.PHASE3_BROWSER_BACKEND;

before(async () => {
  server = await preview({
    build: { outDir: process.env.FRONTEND_TEST_BUILD || 'dist' },
    preview: {
      host: '127.0.0.1', port: 4173, strictPort: Boolean(liveBackend),
      proxy: liveBackend ? { '/api/v1': liveBackend } : undefined,
    },
  });
  origin = `http://127.0.0.1:${server.httpServer.address().port}`;
  browser = await chromium.launch({ headless: true, channel: process.env.PLAYWRIGHT_CHANNEL });
});

after(async () => {
  await browser?.close();
  if (server) await new Promise(resolve => server.httpServer.close(resolve));
});

const catalogue = {
  MANUFACTURER: 'Manufacturer', IMPORTER: 'Importer', PRODUCT_NAME: 'Product name',
  NET_QUANTITY: 'Net quantity', MRP: 'Maximum retail price', MANUFACTURING_DATE: 'Manufacturing date',
  EXPIRY_DATE: 'Expiry date', COUNTRY_OF_ORIGIN: 'Country of origin', CONSUMER_CARE: 'Consumer care details',
};
const at = '2026-11-27T11:00:00Z';
const id = 'fixture-dossier';

async function openPortal(t, role = 'OFFICER', locked = false, extraRoute, fixture = {}) {
  const { fields, ...workflow } = fixture;
  const page = await browser.newPage();
  t.after(() => page.close());
  await page.addInitScript(() => sessionStorage.setItem('officer-session-binding', 'fixture-binding'));
  const requests = [];
  const state = {
    officer_id: 'officer-profile', active_legal_version: 'test-v2', revision: 0, evidence_revision: 0, locked, imported: 'UNKNOWN', catalogue,
    lock_requirement: "ASSESSMENT_MISSING", current_assessment_id: null, current_decision_id: null, revisions: [], attempts: [],
    fields: Object.fromEntries([...Object.keys(catalogue)].map(field => [
      field, { value: null, applicability: ['IMPORTER', 'COUNTRY_OF_ORIGIN',
        'MANUFACTURING_DATE', 'EXPIRY_DATE'].includes(field) ? 'UNRESOLVED' : 'APPLICABLE',
      source: null, uncertain: false, ...fields?.[field] },
    ])),
    reasons: { OTHER: 'Other' }, assessments: [], decisions: [],
    audit: locked ? [{ order: 1, actor: 'officer-account', event: 'LOCKED', at, details: { new: 'LOCKED' } }] : [],
    ...workflow,
  };
  await page.route('**/api/v1/**', async route => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace('/api/v1', '');
    const method = request.method();
    const body = request.postDataJSON();
    if (method !== 'GET') requests.push({ path, method, body });
    const respond = json => route.fulfill({ status: 200, json });
    if (extraRoute && await extraRoute(route, path, respond)) return;
    if (path === '/users/me') return respond({ id: 'account', name: 'Officer Fixture', role, email: 'fixture@example.test',
      officer_profile: role === 'OFFICER' ? { id: 'officer-profile' } : null });
    if (path === `/inspections/${id}`) return respond({
      id, officer_id: 'officer-profile', inspection_code: id, processing_status: 'COMPLETED',
      review_status: state.locked ? 'LOCKED' : 'PENDING', created_at: at,
      images: [], declarations: [], evidence: [], violations: [],
    });
    if (path.endsWith('/workflow')) return respond(state);
    if (path.endsWith('/notices')) return respond([]);
    if (path === '/inspections') return respond({ items: [], pagination: { total_items: 0 } });
    if (path === '/inspections/summary') return respond({
      total: 0, states: {}, assessments: {}, decisions: {}, dossiers_with_history: 0,
    });
    if (path.endsWith('/declarations')) {
      state.revision += 1;
      state.current_assessment_id = state.current_decision_id = null;
      state.lock_requirement = state.assessments.length ? "ASSESSMENT_STALE" : "ASSESSMENT_MISSING";
      state.revisions.unshift({ number: state.revision, at });
      if (body.imported) state.imported = body.imported;
      for (const [field, change] of Object.entries(body.fields || { [body.field]: { value: body.value } })) {
        state.fields[field] = { ...state.fields[field], ...change, source: 'OFFICER' };
      }
      state.audit.push({ order: state.audit.length + 1, actor: 'account', event: 'DECLARATION_ENTERED', at, details: { field: body.field } });
    } else if (path.endsWith('/assess') || path.endsWith('/reassess')) {
      state.current_assessment_id = `assessment-${state.revision}`;
      state.lock_requirement = "DECISION_MISSING";
      state.assessments.unshift({ id: state.current_assessment_id, state: 'CURRENT',
        evidence_revision: state.evidence_revision, revision: state.revision, at,
        result: { status: 'INCONCLUSIVE', findings: [], coverage: 'Partial coverage' } });
    } else if (path.endsWith('/decisions')) {
      state.current_decision_id = 'decision';
      state.lock_requirement = 'ACKNOWLEDGMENT_REQUIRED';
      state.decisions.forEach(decision => { decision.current = false; });
      state.decisions.unshift({ id: 'decision', sequence: body.expected_sequence + 1, current: true, at, ...body });
      state.audit.push({ order: state.audit.length + 2, actor: 'account', at,
        event: body.reason ? 'DECISION_OVERRIDE' : 'FINAL_DECISION', details: body });
    } else if (path.endsWith('/lock')) {
      assert.equal(body.acknowledge_inconclusive, true);
      assert.equal(body.decision_id, state.current_decision_id);
      state.locked = true;
      state.audit.push({ order: state.audit.length + 1, actor: 'account', event: 'LOCKED', at, details: { new: 'LOCKED' } });
    } else if (!path.endsWith('/unlock')) {
      return route.fulfill({ status: 404 });
    }
    return route.fulfill({ status: 204 });
  });
  return { page, requests };
}

test('switching dossiers clears prior notices even if the next notices request fails', async t => {
  const { page } = await openPortal(t, 'OFFICER', false, async (route, path, respond) => {
    if (path === `/inspections/${id}/notices`) {
      await respond([{ id: 'notice', created_at: at, remarks: 'Previous dossier notice' }]);
    } else if (path === '/inspections/second') {
      await respond({ id: 'second', inspection_code: 'SECOND', officer_id: 'officer-profile',
        processing_status: 'COMPLETED', review_status: 'PENDING', created_at: at,
        images: [], declarations: [], evidence: [], violations: [] });
    } else if (path === '/inspections/second/notices') {
      await route.fulfill({ status: 500 });
    } else return false;
    return true;
  });
  await page.goto(`${origin}/app/inspection/${id}`);
  const notice = page.getByText('Previous dossier notice');
  await notice.waitFor();
  await page.evaluate(() => {
    history.pushState({}, '', '/app/inspection/second');
    window.dispatchEvent(new PopStateEvent('popstate'));
  });
  await page.getByText('SECOND', { exact: true }).first().waitFor();
  assert.equal(await notice.count(), 0);
});

test('completed extraction still allows an assigned officer to correct all nine declarations', async t => {
  const { page, requests } = await openPortal(t);
  await page.goto(`${origin}/app/inspection/${id}`);
  await page.getByText('Extraction: Complete').waitFor();
  const edit = page.getByRole('button', { name: 'Edit Declarations', exact: true });
  const assess = page.getByRole('button', { name: 'Assess Compliance', exact: true });
  await edit.click();
  assert.equal(await assess.isDisabled(), true);
  await page.getByLabel('Imported product').selectOption('NO');
  assert.equal(await page.getByLabel('Importer', { exact: true }).count(), 0);
  await page.getByLabel('Imported product').selectOption('YES');
  for (const [key, label] of Object.entries(catalogue)) {
    await page.getByLabel(label, { exact: true }).fill('Manual ' + key);
  }
  await page.getByRole('button', { name: 'Save Declarations', exact: true }).click();
  await page.getByText('Manual IMPORTER', { exact: false }).waitFor();
  assert.equal(requests.length, 1);
  assert.equal(requests[0].body.imported, 'YES');
  assert.deepEqual(requests[0].body.fields, Object.fromEntries(Object.keys(catalogue).map(key =>
    [key, { value: 'Manual ' + key }])));
  await assess.click();
  const finalDecision = page.getByLabel('Final decision', { exact: true });
  await finalDecision.waitFor();
  const choices = await finalDecision.locator('option').allTextContents();
  assert.deepEqual(choices, ['Choose decision', 'COMPLIANT', 'NON-COMPLIANT', 'INCONCLUSIVE']);
  assert.ok(requests[1].path.endsWith('/assess'));
  assert.equal(requests[1].body.revision, 1);
});

test('dossier delete requires confirmation and refreshes the list', async t => {
  let deleted = false;
  const { page, requests } = await openPortal(t, 'OFFICER', false, async (route, path, respond) => {
    if (path === '/inspections') {
      await respond({ items: deleted ? [] : [{ id, inspection_code: 'INS-DELETE', can_delete: true }],
        pagination: { total_pages: deleted ? 0 : 1 } });
      return true;
    }
    if (path === `/inspections/${id}` && route.request().method() === 'DELETE') {
      deleted = true;
      await route.fulfill({ status: 204 });
      return true;
    }
    return false;
  });
  await page.goto(`${origin}/app/history`);
  const action = page.getByRole('button', { name: 'Delete dossier INS-DELETE' });
  const dialog = page.getByRole('dialog', { name: 'Delete dossier?' });
  await action.click();
  await dialog.getByRole('button', { name: 'Cancel' }).click();
  assert.equal(requests.length, 0);
  await action.click();
  await dialog.getByRole('button', { name: 'Delete dossier', exact: true }).click();
  await page.getByText('Dossier INS-DELETE deleted.').waitFor();
  assert.equal(await action.count(), 0);
  assert.deepEqual(requests.map(({ method, path }) => [method, path]), [['DELETE', `/inspections/${id}`]]);
});

test('map groups overlapping positions, retains missing coordinates and survives tile failure', async t => {
  const { page } = await openPortal(t);
  const points = [
    { id, inspection_code: 'Recorded location', latitude: 28.612345678, longitude: 77.234567891,
      location_text: 'Fixture market', assessment_state: 'PENDING' },
    { id: 'nearby', inspection_code: 'Nearby location', latitude: 28.612355678, longitude: 77.234567891,
      assessment_state: 'PENDING' },
    { id: 'missing', inspection_code: 'Missing location', latitude: null, longitude: null,
      location_text: 'Address only', assessment_state: 'STALE' },
  ];
  await page.route('https://tile.openstreetmap.org/**', route => route.abort());
  await page.route(/\/api\/v1\/inspections\?/, route => route.fulfill({ json: {
    pagination: { total_pages: 1 }, items: points,
  } }));
  await page.goto(`${origin}/app/map`);
  await page.getByText('Some map tiles could not load.', { exact: false }).waitFor();
  const list = page.getByRole('region', { name: 'Recorded inspection locations' });
  assert.equal(await list.getByRole('listitem').count(), 3);
  await list.getByText('Location coordinates unavailable').waitFor();
  await list.getByText('28.612345678, 77.234567891').waitFor();
  await page.getByRole('link', { name: 'OpenStreetMap contributors' }).waitFor();
  await page.locator('.leaflet-marker-icon[title="Zoom to 2 inspections"]').click();
  await page.locator('.leaflet-marker-icon[title="Show 2 inspections"]').click();
  const popup = page.locator('.leaflet-popup');
  await popup.getByText('Nearby location').waitFor();
  assert.equal(await popup.getByRole('link', { name: 'Open dossier' }).first().getAttribute('href'),
    '/app/inspection/' + id);
  await page.getByLabel('System assessment').selectOption('STALE');
  await page.getByText('No matching inspections have valid coordinates.').waitFor();
  assert.equal(await list.getByRole('listitem').count(), 1);
  await list.getByRole('link', { name: 'Open dossier' }).click();
  assert.ok(page.url().endsWith('/app/inspection/missing'));
});

test('records missing declarations, assesses explicitly, requires a reason and shows stale history', async t => {
  const { page, requests } = await openPortal(t);
  await page.goto(`${origin}/app/inspection/${id}`);
  await page.getByRole('button', { name: 'Edit Product name' }).waitFor();
  assert.equal(await page.getByRole('button', { name: /^Edit (?!Declarations$)/ }).count(), 9);
  await page.getByRole('button', { name: 'Edit Product name' }).click();
  await page.getByLabel('Product name', { exact: true }).fill('Package label text');
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await page.getByText('Package label text').waitFor();
  assert.equal(requests.length, 1);
  assert.deepEqual(requests[0].body, { revision: 0, evidence_revision: 0, field: 'PRODUCT_NAME', value: 'Package label text' });

  await page.getByRole('button', { name: 'Assess Compliance', exact: true }).click();
  await page.getByLabel('Final decision', { exact: true }).selectOption('COMPLIANT');
  assert.equal(await page.getByRole('button', { name: 'Record decision' }).isDisabled(), true);
  await page.getByLabel('Disagreement reason').selectOption('OTHER');
  assert.equal(await page.getByRole('button', { name: 'Record decision' }).isDisabled(), true);
  await page.getByLabel('Explain disagreement').fill('Full package reviewed');
  await page.getByRole('button', { name: 'Record decision' }).click();
  await page.getByText('Officer decision recorded.', { exact: true }).waitFor();
  assert.equal(requests.at(-1).body.explanation, 'Full package reviewed');

  await page.getByRole('button', { name: 'Edit Manufacturer' }).click();
  await page.getByLabel('Manufacturer', { exact: true }).fill('Verified label party');
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await page.getByText(/Stale assessment/).waitFor();
  assert.equal(await page.getByLabel('Final decision', { exact: true }).count(), 0);
  await page.getByText('Assessment and decision history').click();
  await page.getByText(/Current decision.*Full package reviewed/).waitFor();
  await page.getByRole('button', { name: 'Reassess Compliance', exact: true }).click();
  await page.getByLabel('Final decision', { exact: true }).waitFor();
  assert.equal(requests.at(-1).path, `/inspections/${id}/reassess`);
  await page.getByRole('heading', { name: 'Audit timeline' }).click();
  await page.getByText('DECLARATION ENTERED').first().waitFor();

  assert.equal(await page.getByRole('button', { name: 'Lock Docket' }).isDisabled(), true);
  await page.getByLabel('Final decision', { exact: true }).selectOption('INCONCLUSIVE');
  await page.getByRole('button', { name: 'Record decision' }).click();
  assert.equal(await page.getByRole('button', { name: 'Lock Docket' }).isDisabled(), true);
  await page.getByLabel('I acknowledge that the system assessment is inconclusive.').check();
  await page.getByRole('button', { name: 'Lock Docket' }).click();
  await page.getByText('Docket locked', {exact:true}).waitFor();
  await page.getByRole('heading', { name: 'Audit timeline' }).waitFor();
  assert.equal(await page.getByRole('button', { name: /^Edit / }).count(), 0);
});

const decisionCases = {
  COMPLIANT: { NON_COMPLIANT: ['EXTRACTION', 'Missed declaration check or incorrect extracted value'],
    INCONCLUSIVE: ['EVIDENCE', 'Evidence insufficient to confirm compliance'] },
  NON_COMPLIANT: { COMPLIANT: ['EXEMPTION', 'Applicable exception or exemption'],
    INCONCLUSIVE: ['EVIDENCE', 'Evidence insufficient to sustain the finding'] },
  INCONCLUSIVE: { COMPLIANT: ['EVIDENCE', 'Evidence supports compliance'],
    NON_COMPLIANT: ['APPLICABILITY', 'Confirmed requirement unmet'] },
};
const reasonCatalogue = {
  EXTRACTION: 'Incorrect OCR or extraction', EVIDENCE: 'Insufficient or contradictory evidence',
  CLASSIFICATION: 'Incorrect product classification', APPLICABILITY: 'Incorrect legal applicability',
  EXEMPTION: 'Applicable exception or exemption', OTHER: 'Other',
};
const findings = Object.keys(catalogue).slice(0, 7).map((field, index) => ({
  field, finding: index < 5 ? 'APPLICABILITY_UNRESOLVED' : 'VALUE_RECORDED',
  evidence_state: index === 0 ? 'MISSING_EVIDENCE' : 'VALUE_RECORDED',
  description: 'Fixture finding explanation', reference: 'Fixture provision ' + (index + 1),
  source: 'https://example.test/fixture-source',
  ...(index === 0 ? { source_document: 'Fixture source document', pdf_page: 12, source_sha256: 'a'.repeat(64),
    requirement: 'Fixture requirement', applicability: 'UNRESOLVED', observed: { MANUFACTURER: { value: null } } } : {}),
}));
function assessedFixture(status) {
  return { current_assessment_id: 'assessment-1', lock_requirement: 'DECISION_MISSING',
    reasons: reasonCatalogue, assessments: [{ id: 'assessment-1', revision: 0, evidence_revision: 0, at,
      result: { status, legal_version: 'test-v2', coverage: 'Fixture coverage details',
        outcome_reason: 'Fixture assessment summary', ocr_evidence_revision: 0, findings } }] };
}

for (const [system, choices] of Object.entries(decisionCases)) {
  for (const officer of Object.keys(decisionCases)) {
    test(`decision matrix ${system} / ${officer}`, async t => {
      const { page, requests } = await openPortal(t, 'OFFICER', false, undefined, assessedFixture(system));
      await page.goto(`${origin}/app/inspection/${id}`);
      const decision = page.getByLabel('Final decision', { exact: true });
      const reason = page.getByLabel('Disagreement reason');
      const submit = page.getByRole('button', { name: 'Record decision' });
      await decision.selectOption(officer);
      const choice = choices[officer];
      if (choice) {
        assert.equal(await submit.isDisabled(), true);
        await reason.selectOption('OTHER');
        assert.equal(await submit.isDisabled(), true);
        await page.getByLabel('Explain disagreement').fill('   ');
        assert.equal(await submit.isDisabled(), true);
        await page.getByLabel('Explain disagreement').fill('Reviewed package evidence');
        assert.equal(await submit.isEnabled(), true);
        await decision.selectOption(system);
        assert.equal(await reason.count(), 0);
        await decision.selectOption(officer);
        assert.equal(await reason.inputValue(), '');
        assert.equal(await reason.locator('option[value="' + choice[0] + '"]').textContent(), choice[1]);
        const allowed = await reason.locator('option').evaluateAll(items => items.slice(1).map(item => item.value));
        assert.ok(allowed.every(code => Object.hasOwn(reasonCatalogue, code)));
        await reason.selectOption(choice[0]);
        await page.locator('#decision-reason-help').waitFor();
      } else {
        assert.equal(await reason.count(), 0);
      }
      await submit.click();
      await page.getByText('Officer decision recorded.').waitFor();
      assert.equal(requests.at(-1).body.outcome, officer);
      assert.equal(requests.at(-1).body.reason, choice?.[0]);
      await page.getByText('Assessment and decision history').click();
      const history = page.getByText(new RegExp('Current decision 1 · ' + officer));
      await history.waitFor();
      if (choice) assert.match(await history.textContent(), new RegExp(reasonCatalogue[choice[0]]));
    });
  }
}

test('assessment findings and paginated audit stay available at desktop, tablet and mobile widths', async t => {
  for (const width of [1440, 768, 320]) {
    const { page } = await openPortal(t, 'OFFICER', false, (route, path, respond) => {
      if (path.endsWith('/workflow/audit')) return respond({ before: null, items: [
        { order: 1, actor: 'earlier-actor', event: 'INSPECTION_CREATED', at, details: { fixture: 'original' } },
      ] }).then(() => true);
      return false;
    }, { ...assessedFixture('INCONCLUSIVE'), audit_before: 2,
      fields: { MRP: { value: '395', ocr: { raw_value: 'Rs.395.00', source_image_id: 'fixture-image', bounding_box: [1, 2, 3, 4] } } },
      audit: [{ order: 2, actor: 'fixture-officer', event: 'ASSESSED', at, details: { fixture: 'latest' } }] });
    await page.setViewportSize({ width, height: 900 });
    await page.goto(`${origin}/app/inspection/${id}`);
    const assessment = page.getByRole('region', { name: 'System assessment' });
    await assessment.getByText('Fixture assessment summary').waitFor();
    assert.equal(await assessment.getByRole('listitem').count(), findings.length);
    assert.equal(await assessment.getByRole('link', { name: /^Fixture provision/ }).count(), findings.length);
    await assessment.getByText('Evidence: missing evidence').waitFor();
    await assessment.getByText('Legal requirement and source details').click();
    await assessment.getByText('Fixture source document · PDF page 12').waitFor();
    assert.equal(await assessment.getByText('Source SHA-256', { exact: false }).count(), 0);
    await page.getByText('OCR provenance', { exact: true }).click();
    await page.getByText('Original recognized value', { exact: true }).waitFor();
    assert.equal(await page.getByText('Source image', { exact: true }).count(), 0);
    assert.equal(await page.getByText('Source region (pixels)', { exact: true }).count(), 0);
    await assessment.getByText('Assessment details and provenance').click();
    await assessment.getByText('Fixture coverage details').waitFor();
    await page.getByLabel('Final decision', { exact: true }).selectOption('NON_COMPLIANT');
    await page.getByLabel('Disagreement reason').selectOption('APPLICABILITY');
    const heading = page.getByRole('heading', { name: 'Audit timeline' });
    const timeline = page.locator('details').filter({ has: heading }).last();
    await heading.waitFor();
    assert.equal(await timeline.getAttribute('open'), null);
    await timeline.locator('summary').first().focus();
    await page.keyboard.press('Enter');
    await timeline.getByText('ASSESSED', { exact: true }).waitFor();
    await timeline.getByRole('button', { name: 'Load earlier events' }).click();
    await timeline.getByText('INSPECTION CREATED', { exact: true }).waitFor();
    assert.deepEqual(await timeline.locator('li strong').allTextContents(), ['INSPECTION CREATED', 'ASSESSED']);
    await timeline.getByText('Event details').first().click();
    await timeline.getByText(/"fixture": "original"/).waitFor();
    for (const target of [assessment, page.getByLabel('Disagreement reason'), timeline]) {
      assert.ok(await target.evaluate(el => el.getBoundingClientRect().right <= window.innerWidth + 1));
    }
    const shots = process.env.CORRECTION_SCREENSHOTS;
    if (shots) {
      await page.setViewportSize({ width, height: 1600 });
      await assessment.evaluate(el => el.scrollIntoView({ block: 'center' }));
      await assessment.screenshot({ path: `${shots}/assessment-${width}.png` });
      await page.getByLabel('Final decision', { exact: true }).locator('xpath=ancestor::form').screenshot({ path: `${shots}/decision-${width}.png` });
      await timeline.screenshot({ path: `${shots}/audit-open-${width}.png` });
    }
    await timeline.locator('summary').first().click();
    assert.equal(await timeline.getByText('ASSESSED', { exact: true }).isVisible(), false);
    if (shots) await timeline.screenshot({ path: `${shots}/audit-closed-${width}.png` });
    await timeline.locator('summary').first().click();
    assert.equal(await timeline.getByRole('listitem').count(), 2);
  }
});

test('coverage and adjudication stay distinct across dossier, dashboard, analytics and exports', async t => {
  const row = { id, inspection_code: 'COVERAGE-1', product_name_ai: 'Fixture package', assessment_state: 'CURRENT',
    compliance_status: 'INCONCLUSIVE', current_officer_decision: 'COMPLIANT', historical_officer_decisions: 1 };
  const fixture = assessedFixture('INCONCLUSIVE');
  fixture.assessments[0].result.assessment_coverage = { approved_scope_complete: false,
    counts: { PASS: 0, FAIL: 0, INCONCLUSIVE: 5, NOT_ASSESSED: 2, NOT_APPLICABLE: 0 } };
  fixture.assessments[0].result.findings = findings.map((finding, index) => ({
    ...finding, requirement_outcome: index < 5 ? 'INCONCLUSIVE' : 'NOT_ASSESSED',
  }));
  fixture.current_decision_id = 'final-1';
  fixture.decisions = [{ id: 'final-1', assessment_id: 'assessment-1', outcome: 'COMPLIANT',
    current: true, sequence: 1, at, reason: 'EVIDENCE' }];
  const { page } = await openPortal(t, 'OFFICER', false, async (_route, path, respond) => {
    if (path === '/inspections') await respond({ items: [row], pagination: { total_pages: 1, total_items: 1 } });
    else if (path === '/inspections/summary') await respond({ total: 1, states: { CURRENT: 1 },
      assessments: { INCONCLUSIVE: 1 }, decisions: { COMPLIANT: 1 }, dossiers_with_history: 1 });
    else return false;
    return true;
  }, fixture);
  await page.goto(`${origin}/app/inspection/${id}`);
  await page.getByText('Unresolved checks:', { exact: true }).locator('..').filter({hasText: '5'}).waitFor();
  await page.getByText('Full legal assessment coverage has not yet been approved.').waitFor();
  const coverage = page.getByText('Assessment coverage', { exact: true }).locator('..');
  await coverage.getByText('What these counts mean').click();
  await coverage.getByText('Unresolved: evidence or applicability was insufficient to decide.').waitFor();
  if (process.env.METRICS_SCREENSHOTS) {
    await coverage.screenshot({ path: `${process.env.METRICS_SCREENSHOTS}/screenshots/assessment-coverage.png` });
  }
  for (const [path, exportButton] of [['/app', 'Export Summary'], ['/app/history', 'Export History (CSV)'],
    ['/app/analytics', 'Export Analytics (CSV)']]) {
    await page.goto(origin + path);
    const result = page.getByText('System assessment: INCONCLUSIVE', { exact: true }).filter({ visible: true });
    await result.waitFor();
    const outcome = result.locator('..');
    await outcome.getByText('Officer decision', { exact: true }).waitFor();
    await outcome.getByText('COMPLIANT', { exact: true }).waitFor();
    const download = page.waitForEvent('download');
    await page.getByRole('button', { name: exportButton }).click();
    const csv = await readFile(await (await download).path(), 'utf8');
    if (path === '/app') {
      assert.match(csv, /System assessments: inconclusive","1"/);
      assert.match(csv, /Current officer decisions: compliant","1"/);
      continue;
    }
    assert.match(csv, /"System assessment","Current officer decision","Historical officer decisions"/);
    assert.match(csv, /"INCONCLUSIVE","COMPLIANT","1"/);
  }
});

test('full cohorts drive independent distributions, filters and CSV across pages', async t => {
  const rows = [
    ['INCONCLUSIVE', 'COMPLIANT', 'CURRENT', 0],
    ['NON_COMPLIANT', 'COMPLIANT', 'CURRENT', 1],
    ['COMPLIANT', 'NON_COMPLIANT', 'CURRENT', 0],
    ['INCONCLUSIVE', null, 'CURRENT', 0],
    [null, 'COMPLIANT', 'STALE', 1],
    ['INCONCLUSIVE', 'INCONCLUSIVE', 'CURRENT', 1],
    ...Array.from({ length: 6 }, () => [null, null, 'PENDING', 0]),
  ].map(([compliance_status, current_officer_decision, assessment_state, historical_officer_decisions], index) => ({
    id: `cohort-${index}`, inspection_code: `COHORT-${index}`, compliance_status, current_officer_decision,
    assessment_state, historical_officer_decisions, inspection_date: '2026-11-27T10:00:00Z',
    product_category_ai: index < 4 ? 'FOOD' : 'OTHER',
  }));
  const {page} = await openPortal(t, 'OFFICER', false, async (route, path, respond) => {
    if (path !== '/inspections') return false;
    const pageNumber = new URL(route.request().url()).searchParams.get('page');
    await respond({ items: pageNumber === '2' ? rows.slice(6) : rows.slice(0, 6),
      pagination: { total_pages: 2, total_items: rows.length } });
    return true;
  });
  const officers = page.getByRole('region', { name: 'Officer decision distribution' });
  const system = page.getByRole('region', { name: 'System assessment distribution' });
  const metric = (region, label) => region.getByText(label, { exact: true }).locator('../..');
  const check = async (region, label, count, percent) => {
    const card = metric(region, label);
    await card.getByText(String(count), { exact: true }).waitFor();
    assert.ok((await card.textContent()).includes(percent));
  };
  await page.goto(origin + '/app/history');
  await page.getByText('COHORT-0', { exact: true }).filter({ visible: true }).waitFor();
  assert.equal(await officers.count(), 0);
  assert.equal(await system.count(), 0);
  await page.getByRole('button', { name: 'Next' }).click();
  await page.getByText('COHORT-11', { exact: true }).filter({ visible: true }).waitFor();
  await page.getByLabel('Filter by system assessment').selectOption('INCONCLUSIVE');
  await page.getByLabel('Filter by officer decision').selectOption('COMPLIANT');
  const historyExport = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Export History (CSV)' }).click();
  const historyCsv = await readFile(await (await historyExport).path(), 'utf8');
  assert.equal(historyCsv.trim().split('\r\n').length, 2);
  assert.match(historyCsv, /"INCONCLUSIVE","COMPLIANT","0"/);
  await page.getByRole('button', { name: 'Reset Filters' }).click();
  await page.getByLabel('Search inspection dossiers').fill('COHORT-11');
  await page.getByText('COHORT-11', { exact: true }).filter({ visible: true }).waitFor();
  assert.equal(await page.getByText('COHORT-0', { exact: true }).filter({ visible: true }).count(), 0);
  await page.goto(origin + '/app/analytics');
  await check(officers, 'Officer non-compliant', 1, '8.3%');
  await check(system, 'System inconclusive', 3, '25.0%');
  for (const region of [officers, system]) {
    const ratios = await region.locator('[data-segment]').evaluateAll(segments => segments.map(segment => {
      const marker = segment.closest('section').querySelector('[data-marker="' + segment.dataset.segment + '"]');
      return {
        matches: getComputedStyle(segment).backgroundColor === getComputedStyle(marker).backgroundColor,
        actual: segment.getBoundingClientRect().width / segment.parentElement.getBoundingClientRect().width,
        expected: Number(segment.style.flexGrow) / 12,
      };
    }));
    assert.ok(ratios.every(ratio => ratio.matches && Math.abs(ratio.actual - ratio.expected) < 0.002));
  }
  const analyticsExport = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Export Analytics (CSV)' }).click();
  const analyticsCsv = await readFile(await (await analyticsExport).path(), 'utf8');
  assert.equal(analyticsCsv.trim().split('\r\n').length, 13);
  assert.match(analyticsCsv, /"STALE","PENDING","1"/);
  await page.getByLabel(/category/i).selectOption('FOOD');
  await check(officers, 'Officer compliant', 2, '50.0%');
  await check(system, 'System non-compliant', 1, '25.0%');
  await page.getByLabel('Filter by inspection date').fill('2026-11-28');
  await check(officers, 'Officer pending', 0, '0.0%');
  for (const distribution of [officers, system]) {
    await distribution.getByText('No dossiers in scope').waitFor();
    assert.equal(await distribution.locator('[data-segment]').count(), 0);
    assert.equal(await distribution.getByText('0.0%', { exact: true }).count(), await distribution.locator('[data-marker]').count());
  }
});

test('two-dossier fixture verifies distribution legends, history layout and map filter at three widths', async t => {
  const destination = process.env.REFINEMENT_SCREENSHOTS;
  const rows = [1, 2].map(index => ({
    id: `sample-${index}`, inspection_code: `INS-FIXTURE-${index}`, product_name_ai: `Fixture package ${index}`,
    assessment_state: 'CURRENT', compliance_status: 'INCONCLUSIVE', current_officer_decision: 'COMPLIANT',
    location_text: 'Fixture address', latitude: 28.61 + index / 10000, longitude: 77.21,
  }));
  for (const width of [1440, 768, 390]) {
    const fixture = assessedFixture('INCONCLUSIVE');
    fixture.current_decision_id = 'saved';
    fixture.decisions = [{ id: 'saved', assessment_id: 'assessment-1', sequence: 1,
      current: true, outcome: 'COMPLIANT', reason: 'EVIDENCE', explanation: 'Package evidence reviewed', at }];
    const { page } = await openPortal(t, 'OFFICER', false, async (_route, path, respond) => {
      if (path === '/inspections') await respond({ items: rows, pagination: { total_items: 2, total_pages: 1 } });
      else if (path === '/inspections/summary') await respond({ total: 2, decisions: { COMPLIANT: 2 },
        assessments: { INCONCLUSIVE: 2 }, states: { CURRENT: 2 }, dossiers_with_history: 0 });
      else return false;
      return true;
    }, fixture);
    await page.setViewportSize({ width, height: 950 });
    for (const [route, filename] of [['/app', 'dashboard'], ['/app/history', 'dossiers'], ['/app/analytics', 'analytics']]) {
      await page.goto(origin + route);
      const officer = page.getByRole('region', { name: 'Officer decision distribution' });
      const system = page.getByRole('region', { name: 'System assessment distribution' });
      if (filename === 'dossiers') {
        const outcome = page.getByText('System assessment: INCONCLUSIVE', { exact: true }).filter({ visible: true }).first();
        await outcome.waitFor();
        await outcome.locator('..').getByText('COMPLIANT', { exact: true }).waitFor();
        assert.equal(await officer.count(), 0);
        assert.equal(await system.count(), 0);
      } else {
        for (const [region, key, label, zeros] of [[officer, 'COMPLIANT', 'Officer compliant', 3],
          [system, 'INCONCLUSIVE', 'System inconclusive', 5]]) {
          await region.getByText(label, { exact: true }).locator('../..').getByText('100.0%').waitFor();
          assert.equal(await region.getByText('0.0%', { exact: true }).count(), zeros);
          const fill = region.locator(`[data-segment="${key}"]`);
          const marker = region.locator(`[data-marker="${key}"]`);
          const color = node => getComputedStyle(node).backgroundColor;
          assert.equal(await fill.evaluate(color), await marker.evaluate(color));
          assert.ok(Math.abs(await fill.evaluate(el => el.getBoundingClientRect().width - el.parentElement.getBoundingClientRect().width)) < 1);
        }
      }
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      if (destination) await page.screenshot({ path: `${destination}/${filename}-${width}.png`, fullPage: true });
    }
    await page.goto(origin + '/app/map');
    const filter = page.getByLabel('System assessment', { exact: true });
    const locations = page.getByRole('region', { name: 'Recorded inspection locations' });
    await locations.getByText('INS-FIXTURE-1').waitFor();
    await page.keyboard.press('Tab');
    await filter.focus();
    assert.ok(await filter.evaluate(el => el.matches(':focus-visible') && getComputedStyle(el).boxShadow !== 'none'));
    if (destination) {
      await page.locator('.leaflet-tile-loaded').first().waitFor({ timeout: 3500 }).catch(() => {});
      await page.screenshot({ path: `${destination}/map-filter-${width}.png`, fullPage: true });
    }
    await filter.selectOption('COMPLIANT');
    assert.equal(await locations.getByRole('listitem').count(), 0);
    await filter.selectOption('INCONCLUSIVE');
    await locations.getByText('INS-FIXTURE-2').waitFor();
    await page.goto(`${origin}/app/inspection/${id}#officer-decision`);
    const decision = page.getByRole('region', { name: 'Officer final decision' });
    await decision.getByText('COMPLIANT', { exact: true }).filter({ visible: true }).first().waitFor();
    await page.getByText('Assessment and decision history', { exact: true }).click();
    await page.getByText(/Package evidence reviewed/).waitFor();
    if (destination) await decision.screenshot({ path: `${destination}/officer-decision-${width}.png` });
  }
});

test('brand title and existing logo survive a cache-bypassing reload', async t => {
  const { page } = await openPortal(t);
  await page.goto(origin + '/app');
  const browserSession = await page.context().newCDPSession(page);
  await browserSession.send('Network.enable');
  await browserSession.send('Network.setCacheDisabled', { cacheDisabled: true });
  await page.reload();
  assert.equal(await page.title(), 'ComplianceSahayak');
  const favicon = await page.locator('link[rel="icon"]').evaluate(el => el.href);
  assert.equal(favicon, origin + '/brand/compliancesahayak-logo.png');
  const response = await page.request.get(favicon);
  assert.equal(response.status(), 200);
  assert.match(response.headers()['content-type'], /image\/png/);
  await page.locator('img[src$="compliancesahayak-logo.png"]').first().evaluate(img => img.decode());
});

test('requires an unlock reason and sends only an identifier and reason', async t => {
  const { page, requests } = await openPortal(t, 'OFFICER', false, async (route, path) => {
    if (path !== '/inspections/unlock' || route.request().postDataJSON().reason.trim()) return false;
    await route.fulfill({ status: 422, json: { detail: 'Reason required' } });
    return true;
  });
  await page.goto(`${origin}/app`);
  await page.getByText('Unlock a dossier', { exact: true }).click();
  await page.getByLabel('Inspection identifier').fill(id);
  await page.getByRole('button', { name: 'Unlock dossier' }).click();
  assert.equal(requests.length, 0);
  await page.getByLabel('Reason').fill('Correct the declaration');
  await page.getByRole('button', { name: 'Unlock dossier' }).click();
  await page.getByText('Unlock action processed. Check your dossier for its current lock status.').waitFor();
  assert.deepEqual(requests, [{ path: '/inspections/unlock', method: 'POST',
    body: { identifier: id, reason: 'Correct the declaration' } }]);
  await page.getByLabel('Reason').fill('   ');
  await page.getByRole('button', { name: 'Unlock dossier' }).click();
  await page.getByRole('alert').getByText('Reason required', { exact: true }).waitFor();
  assert.equal(requests.length, 1);
});

test('shows audit history on locked dossiers and withholds officer-only controls from admins', async t => {
  const { page } = await openPortal(t, 'ADMIN', true);
  await page.goto(`${origin}/app/inspection/${id}`);
  await page.getByRole('heading', { name: 'Audit timeline' }).waitFor();
  assert.equal(await page.getByRole('button', { name: /^Edit / }).count(), 0);
  assert.equal(await page.getByRole('button', { name: 'Assess Compliance' }).count(), 0);
  assert.equal(await page.getByLabel('Imported product').isDisabled(), true);
  await page.goto(`${origin}/app`);
  await page.getByRole('heading', { level: 1 }).waitFor();
  assert.equal(await page.getByText('Unlock a dossier', { exact: true }).count(), 0);
});

test('uses real officer sessions and locks a dossier at tablet width', { skip: !liveBackend }, async t => {
  const context = await browser.newContext({ viewport: { width: 1024, height: 768 } });
  const other = await browser.newContext();
  t.after(async () => { await context.close(); await other.close(); });
  const page = await context.newPage();
  await page.goto(`${origin}/login`);
  await page.getByLabel('Email / Username').fill(process.env.PHASE3_BROWSER_OFFICER);
  await page.getByLabel('Password', { exact: true }).fill(process.env.PHASE3_BROWSER_PASSWORD);
  const loginResponse = page.waitForResponse(response => response.url().endsWith('/auth/login'));
  await page.getByRole('button', { name: 'Sign In' }).click();
  const officerLogin = await (await loginResponse).json();
  assert.ok(officerLogin.user.officer_profile.id);
  await page.waitForURL('**/app', { timeout: 10000 });

  const csrf = (await context.cookies()).find(cookie => cookie.name === 'officer_csrf').value;
  const create = await context.request.post(`${origin}/api/v1/inspections`, {
    data: {}, headers: { 'X-Officer-Session': officerLogin.session_id, 'X-CSRF-Token': csrf },
  });
  assert.equal(create.status(), 201);
  const { id: dossier, inspection_code: code } = await create.json();
  if (process.env.PHASE4_BROWSER_ADMIN) {
    const admin = await browser.newContext();
    t.after(() => admin.close());
    const adminLogin = await admin.request.post(`${origin}/api/v1/auth/login`, {
      form: { username: process.env.PHASE4_BROWSER_ADMIN, password: process.env.PHASE3_BROWSER_PASSWORD },
    });
    assert.equal(adminLogin.status(), 200);
    const adminBinding = (await adminLogin.json()).session_id;
    const adminPage = await admin.newPage();
    await adminPage.addInitScript(binding => sessionStorage.setItem('officer-session-binding', binding), adminBinding);
    await adminPage.goto(`${origin}/app/inspection/${dossier}`);
    await adminPage.getByRole('heading', { name: 'Audit timeline' }).waitFor();
    for (const name of ['Extract declarations', 'Upload evidence', 'Assess Compliance', 'Lock Docket', 'Issue Notice']) {
      assert.equal(await adminPage.getByRole('button', { name, exact: true }).count(), 0);
    }
    const adminCsrf = (await admin.cookies()).find(cookie => cookie.name === 'officer_csrf').value;
    assert.equal((await admin.request.post(`${origin}/api/v1/inspections/unlock`, {
      data: { identifier: dossier, reason: 'Verify admin policy' }, headers: { 'X-Officer-Session': adminBinding, 'X-CSRF-Token': adminCsrf },
    })).status(), 403);
    assert.equal((await admin.request.patch(`${origin}/api/v1/inspections/${dossier}/review-status`, {
      data: { status: 'LOCKED' }, headers: { 'X-Officer-Session': adminBinding, 'X-CSRF-Token': adminCsrf },
    })).status(), 403);
  }
  await page.goto(`${origin}/app/inspection/${dossier}`);
  const lock = page.getByRole('button', { name: 'Lock Docket' });
  await lock.waitFor();
  assert.equal(await lock.isDisabled(), true);
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await page.getByRole('button', { name: 'Upload evidence' }).click();
  await page.getByLabel('Choose image upload', { exact: true }).setInputFiles(
    process.env.PHASE3_PHOTO || fileURLToPath(new URL('../../../tests/fixtures/sample_package.jpg', import.meta.url)),
  );
  await page.getByRole('button', { name: 'Save evidence change' }).click();
  await page.getByRole('button', { name: 'Archive selected image' }).waitFor();
  await page.getByRole('button', { name: 'Assess Compliance', exact: true }).click();
  await page.getByLabel('Final decision', { exact: true }).selectOption('INCONCLUSIVE');
  await page.getByRole('button', { name: 'Record decision' }).click();
  await page.getByLabel('I acknowledge that the system assessment is inconclusive.').check();
  await lock.click();
  await page.getByText('Docket locked', { exact: true }).waitFor();

  const login = await other.request.post(`${origin}/api/v1/auth/login`, {
    form: { username: process.env.PHASE3_BROWSER_OTHER, password: process.env.PHASE3_BROWSER_PASSWORD },
  });
  assert.equal(login.status(), 200);
  const otherBinding = (await login.json()).session_id;
  const otherHeaders = { 'X-Officer-Session': otherBinding };
  const hidden = () => other.request.get(`${origin}/api/v1/inspections/${dossier}`, { headers: otherHeaders });
  assert.equal((await hidden()).status(), 404);
  const otherPage = await other.newPage();
  await otherPage.addInitScript(binding => sessionStorage.setItem('officer-session-binding', binding), otherBinding);
  await otherPage.goto(`${origin}/app/inspection/${dossier}`);
  await otherPage.getByRole('heading', { name: 'Error', exact: true }).waitFor();
  assert.equal(await otherPage.getByRole('button', { name: 'Extract declarations' }).count(), 0);
  const otherCsrf = (await other.cookies()).find(cookie => cookie.name === 'officer_csrf').value;
  const unlock = await other.request.post(`${origin}/api/v1/inspections/unlock`, {
    data: { identifier: dossier, reason: 'Verify restricted unlock' }, headers: { ...otherHeaders, 'X-CSRF-Token': otherCsrf },
  });
  assert.equal(unlock.status(), 204);
  assert.equal(await unlock.text(), '');
  assert.equal((await hidden()).status(), 404);
  await page.reload();
  await page.getByText('Docket locked', { exact: true }).waitFor();
  async function unlockInPortal(identifier) {
    await page.goto(origin + '/app');
    await page.getByText('Unlock a dossier', { exact: true }).click();
    await page.getByLabel('Inspection identifier').fill(identifier);
    await page.getByLabel('Reason', { exact: true }).fill('Owner correction');
    await page.getByRole('button', { name: 'Unlock dossier' }).click();
    await page.getByText('Unlock action processed. Check your dossier for its current lock status.').waitFor();
    await page.goto(`${origin}/app/inspection/${dossier}`);
    await page.getByRole('heading', { name: 'Audit timeline' }).click();
    await page.getByText('UNLOCKED', { exact: true }).last().waitFor();
    assert.equal(await page.getByText('Docket locked', { exact: true }).count(), 0);
  }
  assert.ok(code);
  await unlockInPortal(code);
  await page.getByLabel('I acknowledge that the system assessment is inconclusive.').check();
  await lock.click();
  await page.getByText('Docket locked', { exact: true }).waitFor();
  await unlockInPortal(dossier);
  assert.equal(await page.getByText('UNLOCKED', { exact: true }).count(), 2);
  await page.getByRole('button', { name: 'Archive selected image' }).click();
  await page.getByLabel('Reason (required)', { exact: true }).fill('Verify evidence history');
  await page.getByRole('button', { name: 'Save evidence change' }).click();
  await page.getByText(/Archived at evidence revision/).waitFor();
  await page.getByText('Reassess the current declarations and evidence before locking.').waitFor();
});

const featureEnabled = process.env.FRONTEND_TEST_RESEARCH === 'true';
const releaseId = '900b1047-c3e9-5292-bc96-d59589f7eaa1';
const digest = 'c1c297405f1b6455a26093cc6b02ebd95cd8a3c7b40a3bd748dd505f5a727900';
const releaseRoot = '/inspections/remediation/releases';
const dossierRoot = '/inspections/' + id + '/remediation';
const pin = {release_id: releaseId, sha256: digest};
const newer = {release_id: '0a8bad48-b6c5-426b-b551-81456a4cc143', sha256: 'a'.repeat(64)};
const imageHash = 'b'.repeat(64);
const questionIds = Array.from({length: 6}, (_, i) => 'UQ-00' + (i + 1));
const researchRelease = {
  ...pin, classification: 'RESEARCH_CANDIDATE', validation_status: 'VALIDATED_WITH_QUARANTINE',
  counts: {sources: 41, pages: 196, provisions: 181, obligations: 23, amendments: 19, exemptions: 11,
    evidence: 23, hindi: 36, questions: 6},
  record_counts: {source: 41, page: 196, provision: 181, obligation: 23, amendment: 19, exemption: 11,
    evidence: 23, hindi: 36, question: 6, quarantine: 79, overlay: 79, applicability: 1},
  activation_supported: false, executable_predicates: 0, qualified_legal_approval: 'PENDING', qualified_legal_approvals: 0,
};
const candidateBinding = {dossier_id: id, product_id: id, package_id: id, layer: 'ROOT',
  rulebook_version: 'fixture-candidate', evidence_revision: 2, declaration_revision: 3};

async function openResearch(t, options = {}) {
  const state = {stale: false, calls: [], ...options};
  const record = (kind, record_id, original = {}, normalized = {}, relationships = []) =>
    ({release_id: releaseId, kind, record_id, original, normalized, relationships, artifacts: []});
  const provisions = Array.from({length: 22}, (_, i) => record('provision',
    'PROV-' + String(i + 1).padStart(4, '0'),
    {exact_provision_identifier: 'Rule ' + (i + 1), exact_extracted_legal_wording: 'Exact fixture wording ' + (i + 1)},
    {source_id: 'SRC-029', pdf_page_indices: [70], visual_page_coverage: 'partial'}));
  const records = {
    source: [record('source', 'SRC-029', {instrument_title: 'Fixture Gazette'})],
    provision: provisions,
    question: questionIds.map(key => record('question', key,
      {section: key === 'UQ-006' ? 'Hindi page 24 and English page 70 diverge.' : 'Pending source review.'},
      {status: 'OPEN'}, key === 'UQ-006' ? [{from_kind: 'question', from_id: key,
        relation: 'QUESTION_ABOUT', to_kind: 'provision', to_id: 'PROV-0022'}] : [])),
    quarantine: Array.from({length: 78}, (_, i) => record('quarantine', 'issue-' + (i + 1), {
      reason: 'Predecessor text pending', blocks_execution: true, reviewer: 'Qualified reviewer',
      review_status: 'PROPOSED_PENDING_REVIEW', original: {amendment_id: 'AMD-002'},
      proposal: {status: 'needs_review'}, references: [{source_id: 'SRC-029', pdf_pages: [70]}],
    }, {applied: false})).concat(record('quarantine', 'open-question:UQ-006', {
      reason: 'Pending bilingual review', references: [{source_id: 'SRC-029', pdf_pages: [24, 70]}],
    }, {applied: false})),
  };
  const context = {binding: candidateBinding, dossier_generation: 7, locked: false,
    sources: [{id: 'image-fixture', sha256: imageHash, type: 'LABEL', uploaded_at: at}],
    assessments: [{id: 'historic', event_date: '2026-11-26', jurisdiction: 'IN-DL', corpus_release: pin}]};
  const result = {
    id: 'historic', outcome: 'INCONCLUSIVE', reason: 'Qualified legal review is incomplete.',
    actor_id: 'account-fixture', binding: {...candidateBinding, image_ids: ['image-fixture'], dossier_generation: 7,
      event_date: '2026-11-26', event_basis: 'label_event', jurisdiction: 'IN-DL'}, sources: context.sources,
    corpus_release: {...pin, classification: 'RESEARCH_CANDIDATE', qualification_status: 'PENDING',
      imported_predicates_executed: 0, open_question_ids: questionIds, quarantine_ids: ['issue-1'],
      referenced_provisions: [{provision_id: 'PROV-0022', source_id: 'SRC-029', source_sha256: imageHash,
        pdf_pages: [70], clause: 'Rule 22'}]},
    findings: [{
      id: 'fixture-rule', state: 'LEGAL_INTERPRETATION_UNRESOLVED', technical_state: 'EVIDENCE_MISSING',
      finding_origin: 'EXISTING_BOUNDED_CANDIDATE', checks: {}, facts: {},
      citation: {source_id: 'SRC-029', clause: 'Rule 22', pdf_page: 70},
      research_mapping: {status: 'QUARANTINED', provision_id: 'PROV-0022',
        open_question_ids: ['UQ-006'], quarantine_ids: ['issue-1'], qualified_legal_approval: 'PENDING'},
    }],
  };
  const fixture = await openPortal(t, 'OFFICER', false, async (route, path, respond) => {
    if (!path.includes('/remediation')) return false;
    const request = route.request();
    const url = new URL(request.url());
    state.calls.push({path, offset: url.searchParams.get('offset')});
    if (path === dossierRoot) await respond(context);
    else if (path.endsWith('/rulebooks/fixture-candidate')) await respond({rules: [{
      id: 'fixture-rule', requirement: 'Check fixture label', event_basis: 'label_event',
      facts: {label_event: {kind: 'date', role: 'PACKAGE', condition: 'Reviewed label', source_types: ['LABEL']}},
    }]});
    else if (path === dossierRoot + '/assessments') await respond({
      id: request.postDataJSON().corpus_release ? 'saved' : 'bundled', outcome: 'INCONCLUSIVE',
    });
    else if (path.startsWith(dossierRoot + '/assessments/')) await respond({...result,
      id: path.split('/').at(-1), corpus_release: path.endsWith('/bundled') ? null : result.corpus_release, stale: state.stale, stale_reasons: state.stale ? ['dossier_generation', 'evidence_revision'] : []});
    else if (path === releaseRoot) {
      const onNextPage = url.searchParams.get('offset') === '5';
      await respond(onNextPage ? {
        items: [{...researchRelease, ...newer, availability: 'VERIFIED'}], next_offset: null,
      } : {items: [
        {...researchRelease, availability: 'VERIFIED'},
        {release_id: 'unavailable-release', availability: 'UNAVAILABLE', error: 'CORPUS_RELEASE_INCOMPLETE'},
      ], next_offset: 5});
    }
    else if (path === releaseRoot + '/' + releaseId && state.detailError) {
      if (state.detailError === 'network') await route.abort();
      else await route.fulfill({status: state.detailError, json: {detail: 'Fixture release error'}});
    } else if (path === releaseRoot + '/' + releaseId) await respond({...researchRelease, ...state.detail});
    else if (path === releaseRoot + '/' + newer.release_id) await respond({...researchRelease, ...newer});
    else if (path.endsWith('/sources/SRC-029/pdf')) {
      assert.equal(request.headers().accept, 'application/pdf');
      assert.match((await request.allHeaders()).cookie, /session_fixture=/);
      if (state.pdfError) await route.fulfill({status: state.pdfError, json: {detail: 'CORPUS_INTEGRITY_FAILURE'}});
      else await route.fulfill({contentType: 'application/pdf', body: '%PDF-1.4\n%%EOF'});
    } else if (path.includes('/records/')) {
      const [kind, ident] = path.split('/records/')[1].split('/').map(decodeURIComponent);
      const recordReleaseId = path.split('/')[4];
      const entries = (records[kind] ?? []).map(row => ({...row, release_id: recordReleaseId}));
      const offset = Number(url.searchParams.get('offset'));
      const limit = Number(url.searchParams.get('limit'));
      if (ident) {
        const item = entries.find(row => row.record_id === ident);
        if (item) await respond(item);
        else await route.fulfill({status: 404, json: {detail: 'CORPUS_RECORD_NOT_FOUND'}});
      }
      else await respond({release_id: recordReleaseId, items: entries.slice(offset, offset + limit),
        total: entries.length, next_offset: offset + limit < entries.length ? offset + limit : null});
    } else await route.fulfill({status: 404});
    return true;
  });
  const {page} = fixture;
  page.setDefaultTimeout(8000);
  await page.context().addCookies([{name: 'session_fixture', value: 'test', url: origin}]);
  await page.goto(origin + '/app/inspection/' + id);
  await page.getByText('Candidate legal review', {exact: true}).click();
  return {...fixture, state};
}

async function enterCandidateEvidence(page) {
  await page.getByLabel('Rule', {exact: true}).selectOption('fixture-rule');
  await page.getByLabel('Fact to record').selectOption('label_event');
  await page.getByLabel('Evidence source').selectOption('image-fixture');
  await page.getByLabel('Capture or document date').fill('2026-11-26');
  await page.getByLabel('Observed value').fill('2026-11-26');
  await page.getByLabel('Evidence locator and observation note').fill('Fixture label');
  await page.getByLabel('I verified this observation', {exact: false}).check();
  await page.getByRole('button', {name: 'Add observation'}).click();
  await page.getByLabel('Legal event date').fill('2026-11-26');
  await page.locator('select[name=jurisdiction]').selectOption('IN-DL');
}

test('bundled and corpus modes submit separately and preserve historical pin and freshness', {skip: !featureEnabled}, async t => {
  const {page, requests, state} = await openResearch(t);
  assert.equal(await page.getByLabel('Candidate mode').inputValue(), 'bundled');
  assert.equal(state.calls.some(call => call.path === releaseRoot), false);
  await enterCandidateEvidence(page);
  await page.getByRole('button', {name: 'Save candidate assessment', exact: true}).click();
  await page.getByRole('heading', {name: 'INCONCLUSIVE', exact: true}).waitFor();
  assert.equal('corpus_release' in requests[0].body, false);
  assert.equal('dossier_generation' in requests[0].body, false);

  await page.getByLabel('Candidate mode').selectOption('research');
  await page.getByText('Choose a verified release', {exact: false}).waitFor();
  assert.equal(await page.getByRole('button', {name: 'Save corpus-pinned candidate assessment'}).count(), 0);
  await page.getByRole('button', {name: 'Select release ' + releaseId, exact: true}).click();
  await page.getByRole('heading', {name: 'Selected research release'}).waitFor();
  await enterCandidateEvidence(page);
  await page.getByRole('button', {name: 'Save corpus-pinned candidate assessment'}).click();
  await page.getByRole('heading', {name: 'Pinned research snapshot'}).waitFor();
  assert.deepEqual(requests[1].body.corpus_release, pin);
  assert.equal(requests[1].body.dossier_generation, 7);
  assert.equal(requests[1].body.binding.declaration_revision, 3);
  assert.equal(requests[1].body.binding.evidence_revision, 2);
  await page.getByRole('button', {name: 'Next releases'}).click();
  await page.getByRole('button', {name: 'Select release ' + newer.release_id, exact: true}).click();
  await page.locator('button[aria-pressed=true]').filter({hasText: newer.release_id}).waitFor();
  await page.getByRole('button', {name: /Review .*Corpus-pinned/}).click();
  await page.getByRole('heading', {name: 'Pinned research snapshot'}).waitFor();
  state.stale = true;
  await page.evaluate(() => window.dispatchEvent(new Event('focus')));
  const snapshot = page.getByRole('region', {name: 'Assessment provenance'});
  await snapshot.getByText(digest, {exact: true}).waitFor();
  await page.getByText('Stale assessment. dossier generation, evidence revision').waitFor();
  await page.getByText('Referenced provisions and source digests (1)').click();
  await snapshot.getByText(/PROV-0022.*physical pages 70/).waitFor();
  assert.deepEqual(requests.map(request => request.path), [dossierRoot + '/assessments', dossierRoot + '/assessments']);
  assert.equal(await page.getByRole('button', {name: 'Lock Docket'}).isDisabled(), true);
  assert.equal(await page.getByLabel('Final decision', { exact: true }).count(), 0);
});

test('research explorer pages, searches, shows provenance and fails closed on PDF corruption', {skip: !featureEnabled}, async t => {
  const {page, state} = await openResearch(t);
  await page.setViewportSize({width: 390, height: 844});
  await page.getByLabel('Candidate mode').selectOption('research');
  await page.getByRole('button', {name: 'Select release ' + releaseId, exact: true}).click();
  const explorer = page.getByRole('region', {name: 'Research record explorer'});
  await explorer.getByLabel('Record type').selectOption('provision');
  await explorer.getByRole('button', {name: 'Next records'}).click();
  await explorer.getByRole('button', {name: /PROV-0022/}).click();
  const provision = explorer.getByRole('article', {name: 'Record PROV-0022'});
  await provision.getByText('Exact fixture wording 22', {exact: true}).waitFor();
  await provision.getByText('Physical PDF pages').waitFor();
  await provision.getByText('70', {exact: true}).waitFor();
  await provision.getByText('partial', {exact: true}).waitFor();
  await provision.getByRole('button', {name: 'Load source PDF SRC-029'}).click();
  const link = provision.getByRole('link', {name: /Open verified PDF SRC-029/});
  await link.waitFor();
  assert.match(await link.getAttribute('href'), /^blob:.*#page=70$/);
  assert.equal(await link.getAttribute('target'), '_blank');
  await explorer.getByLabel('Search records').fill('exact fixture wording 1');
  await explorer.getByRole('button', {name: 'Search', exact: true}).click();
  await explorer.getByText('11 records matched.').waitFor();
  await explorer.getByRole('button', {name: 'View quarantine inventory'}).click();
  await explorer.getByText('79 records.').waitFor();
  await explorer.getByRole('button', {name: /^issue-1 ·/}).click();
  const quarantine = explorer.getByRole('article', {name: 'Record issue-1'});
  await quarantine.getByText('PROPOSED_PENDING_REVIEW', {exact: true}).waitFor();
  await quarantine.getByText('Qualified reviewer', {exact: true}).waitFor();
  await quarantine.getByText('Unapplied', {exact: true}).waitFor();
  await quarantine.getByText('AMD-002', {exact: true}).waitFor();
  await explorer.getByRole('button', {name: 'View open legal questions'}).click();
  for (const question of questionIds) await explorer.getByRole('button', {name: question, exact: true}).waitFor();
  await explorer.getByRole('button', {name: 'UQ-006', exact: true}).click();
  await explorer.getByText('Hindi–English Rule 31(2) discrepancy · Pending bilingual legal review.').waitFor();
  await explorer.getByText('Hindi page 24 and English page 70 diverge.', {exact: true}).waitFor();
  await explorer.getByRole('button', {name: 'Review question citations and quarantine'}).click();
  await explorer.getByText('SRC-029 · physical pages 24, 70', {exact: true}).waitFor();
  await explorer.getByRole('button', {name: 'UQ-003', exact: true}).click();
  await explorer.getByRole('button', {name: 'Review question citations and quarantine'}).click();
  await explorer.getByRole('alert').filter({hasText: /404.*CORPUS_RECORD_NOT_FOUND/}).waitFor();
  await explorer.getByRole('button', {name: 'UQ-006', exact: true}).click();
  await explorer.getByRole('button', {name: /PROV-0022.*QUESTION ABOUT/}).click();
  state.pdfError = 410;
  await provision.getByRole('button', {name: 'Load source PDF SRC-029'}).click();
  await provision.getByRole('alert').filter({hasText: /410.*CORPUS_INTEGRITY_FAILURE/}).waitFor();
  await page.getByText(/Release needs re-verification/).waitFor();
  assert.equal(await page.getByRole('button', {name: 'Save corpus-pinned candidate assessment'}).count(), 0);
});

test('release errors and inventory discrepancies block research selection', {skip: !featureEnabled}, async t => {
  const {page, state} = await openResearch(t);
  await page.getByLabel('Candidate mode').selectOption('research');
  const select = page.getByRole('button', {name: 'Select release ' + releaseId, exact: true});
  await page.getByText('CORPUS_RELEASE_INCOMPLETE', {exact: true}).waitFor();
  assert.equal(await page.getByRole('button', {name: /Select release unavailable-release/}).count(), 0);
  for (const status of [403, 404, 409, 'network']) {
    state.detailError = status;
    await select.click();
    await page.getByRole('alert').filter({hasText: status === 'network' ? 'Failed to fetch' : 'HTTP ' + status}).waitFor();
    assert.equal(await page.getByRole('heading', {name: 'Selected research release'}).count(), 0);
  }
  state.detailError = undefined;
  state.detail = {sha256: newer.sha256};
  await select.click();
  await page.getByRole('alert').filter({hasText: 'SHA-256 digest mismatch'}).waitFor();
  state.detail = {record_counts: {...researchRelease.record_counts, provision: 180}};
  await select.click();
  await page.getByRole('alert').filter({hasText: 'Provisions expected 181, received 180'}).waitFor();
  assert.equal(await page.getByRole('button', {name: 'Save corpus-pinned candidate assessment'}).count(), 0);
  state.detailError = 401;
  await select.click();
  await page.waitForURL('**/login');
  await page.getByRole('alert').filter({hasText: 'Your session changed or expired'}).waitFor();
});

test('switching record type cancels the in-flight corpus search', {skip: !featureEnabled}, async t => {
  const {page} = await openResearch(t);
  let unblock;
  const held = new Promise(resolve => { unblock = resolve; });
  const searchPage = url => url.pathname.endsWith('/records/provision') && url.searchParams.get('limit') === '50';
  await page.route(searchPage, async route => {
    await held;
    await route.fallback();
  });
  await page.getByLabel('Candidate mode').selectOption('research');
  await page.getByRole('button', {name: 'Select release ' + releaseId, exact: true}).click();
  const explorer = page.getByRole('region', {name: 'Research record explorer'});
  await explorer.getByLabel('Record type').selectOption('provision');
  await explorer.getByLabel('Search records').fill('wording');
  const started = page.waitForRequest(request => searchPage(new URL(request.url())));
  await explorer.getByRole('button', {name: 'Search', exact: true}).click();
  const pending = await started;
  try {
    const cancelled = page.waitForEvent('requestfailed', {predicate: request => request === pending, timeout: 3000});
    await explorer.getByLabel('Record type').selectOption('source');
    assert.match((await cancelled).failure().errorText, /ERR_ABORTED/);
    await explorer.getByRole('button', {name: /SRC-029/}).waitFor();
  } finally {
    unblock();
  }
});
