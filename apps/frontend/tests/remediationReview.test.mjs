import assert from 'node:assert/strict';
import { test } from 'node:test';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { preview } from 'vite';

const backend = process.env.PHASE3_BROWSER_BACKEND;

test('records typed candidate evidence through the officer portal', { skip: !backend }, async t => {
  const playwright = process.env.PLAYWRIGHT_MODULE;
  const { chromium } = await import(playwright ? pathToFileURL(playwright).href : 'playwright');
  const server = await preview({
    build: { outDir: process.env.FRONTEND_TEST_BUILD || 'dist' },
    preview: { host: '127.0.0.1', port: 55697, strictPort: true, proxy: { '/api/v1': backend } },
  });
  t.after(() => new Promise(resolve => server.httpServer.close(resolve)));
  const browser = await chromium.launch({ headless: true, channel: process.env.PLAYWRIGHT_CHANNEL });
  t.after(() => browser.close());
  const context = await browser.newContext();
  const base = 'http://127.0.0.1:55697';
  const login = await context.request.post(base + '/api/v1/auth/login', {
    form: { username: process.env.PHASE3_BROWSER_OFFICER, password: process.env.PHASE3_BROWSER_PASSWORD },
  });
  assert.equal(login.status(), 200);
  const binding = (await login.json()).session_id;
  const csrf = (await context.cookies()).find(cookie => cookie.name === 'officer_csrf').value;
  const created = await context.request.post(base + '/api/v1/inspections', {
    data: {}, headers: { 'X-Officer-Session': binding, 'X-CSRF-Token': csrf },
  });
  assert.equal(created.status(), 201);
  const { id } = await created.json();
  const page = await context.newPage();
  await page.addInitScript(id => sessionStorage.setItem('officer-session-binding', id), binding);
  await page.goto(base + '/app/inspection/' + id);
  await page.getByText('Candidate legal review', { exact: true }).click();
  const panel = page.locator('details').filter({ has: page.getByText('Candidate legal review', { exact: true }) });
  await panel.getByLabel('Attach evidence image').setInputFiles(
    process.env.PHASE3_PHOTO || fileURLToPath(new URL('../../../tests/fixtures/sample_package.jpg', import.meta.url)));
  const upload = page.waitForResponse(response => response.url().endsWith('/images') && response.request().method() === 'POST');
  await panel.getByRole('button', { name: 'Upload evidence' }).click();
  assert.equal((await upload).status(), 201);
  const rule = panel.getByRole('combobox', { name: 'Rule', exact: true });
  if (!(await panel.evaluate(element => element.open))) {
    await page.getByText('Candidate legal review', { exact: true }).click();
  }
  await rule.selectOption('retail-origin');
  await panel.getByLabel('Fact to record').selectOption('pcr_retail_event');
  await panel.getByLabel('Evidence source').selectOption({ index: 1 });
  await panel.getByLabel('Capture or document date').fill('2026-11-01');
  await panel.getByLabel('Observed value').fill('2026-11-01');
  await panel.getByLabel('Evidence locator and observation note').fill('Synthetic supporting capture');
  await panel.getByLabel('I verified this observation against the selected source').check();
  await panel.getByRole('button', { name: 'Add observation' }).click();
  await panel.getByLabel('Legal event date').fill('2026-11-01');
  await panel.getByLabel('Jurisdiction').selectOption('IN-MH');
  const assessment = page.waitForResponse(response => response.url().endsWith('/remediation/assessments'));
  await panel.getByRole('button', { name: 'Save candidate assessment' }).click();
  assert.equal((await assessment).status(), 201);
  await panel.getByRole('heading', { name: 'INCONCLUSIVE', exact: true }).waitFor();
  await panel.getByText(/retail origin · SCOPE UNKNOWN/).waitFor();
  const download = page.waitForEvent('download');
  await panel.getByRole('link', { name: 'Download candidate findings' }).click();
  const file = await download;
  const { readFile } = await import('node:fs/promises');
  assert.equal(JSON.parse(await readFile(await file.path(), 'utf8')).findings.length, 77);
});
