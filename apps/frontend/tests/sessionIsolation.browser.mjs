import assert from 'node:assert/strict';
import { pathToFileURL } from 'node:url';
import { test } from 'node:test';

const hosts = [process.env.PASS6_PORTAL_A, process.env.PASS6_PORTAL_B];
const key = 'officer-session-binding';
const sessionHeader = 'X-Officer-Session';

test('separate HTTPS hosts isolate accounts and a shared host rejects stale tabs', async () => {
  assert.ok(hosts.every(host => host?.startsWith('https://')));
  const { chromium } = await import(pathToFileURL(process.env.PLAYWRIGHT_MODULE).href);
  const resolver = hosts.map(host => `MAP ${new URL(host).hostname} 127.0.0.1`).join(', ');
  const browser = await chromium.launch({
    channel: process.env.PLAYWRIGHT_CHANNEL || 'chrome',
    args: [`--host-resolver-rules=${resolver}`, '--no-proxy-server'],
  });
  try {
    const context = await browser.newContext({ ignoreHTTPSErrors: true });
    const independent = await browser.newContext({ ignoreHTTPSErrors: true });
    const a = await context.newPage();
    const b = await context.newPage();
    const isolated = await independent.newPage();
    async function login(page, host, account) {
      await page.goto(host + '/login');
      await page.getByLabel('Email / Username').fill(`pass6-${account}@example.com`);
      await page.getByLabel('Password', { exact: true }).fill(process.env.PASS6_TEST_PASSWORD);
      const response = page.waitForResponse(r => r.url() === host + '/api/v1/auth/login');
      await page.getByRole('button', { name: 'Sign In' }).click();
      const r = await response;
      assert.equal(r.status(), 200);
      const loginData = await r.json();
      await page.waitForURL(host + '/app');
      await page.locator('header [title="Pass 6 Officer ' + account.toUpperCase() + '"]').waitFor();
      return loginData;
    }
    async function call(page, path, options = {}) {
      return page.evaluate(async ({ path, options, key, sessionHeader }) => {
        const headers = new Headers(options.headers);
        const binding = options.binding === undefined ? sessionStorage.getItem(key) : options.binding;
        const csrf = document.cookie.match(/(?:^|;\s*)__Host-officer_csrf=([^;]+)/)?.[1];
        if (binding) headers.set(sessionHeader, binding);
        if (csrf && options.method && !options.omitCsrf) headers.set('X-CSRF-Token', csrf);
        if (options.body) headers.set('Content-Type', 'application/json');
        const r = await fetch('/api/v1' + path, {
          method: options.method || 'GET', headers, credentials: 'include',
          body: options.body ? JSON.stringify(options.body) : undefined,
        });
        return { status: r.status, json: r.status === 204 ? null : await r.json() };
      }, { path, options, key, sessionHeader });
    }
    const [accountA, accountB, otherA] = await Promise.all([
      login(a, hosts[0], 'a'), login(b, hosts[1], 'b'), login(isolated, hosts[0], 'a'),
    ]);
    assert.notEqual(accountA.session_id, otherA.session_id);
    for (const host of hosts) {
      const jar = await context.cookies(host);
      const cookie = jar.find(item => item.name === '__Host-officer_session');
      assert.equal(cookie.domain, new URL(host).hostname);
      assert.ok(cookie.secure && cookie.httpOnly && cookie.path === '/' && cookie.sameSite === 'Lax');
    }
    const [dossierA, dossierB] = await Promise.all([a, b].map(page =>
      call(page, '/inspections', { method: 'POST', body: {} })));
    assert.equal(dossierA.status, 201);
    assert.equal(dossierB.status, 201);
    for (const [page, identity, own, other] of [[a, accountA, dossierA, dossierB], [b, accountB, dossierB, dossierA]]) {
      const ownPath = '/inspections/' + own.json.id;
      const otherPath = '/inspections/' + other.json.id;
      assert.equal((await call(page, '/users/me')).json.id, identity.user.id);
      assert.equal((await call(page, ownPath)).json.officer_id, identity.user.officer_profile.id);
      assert.equal((await call(page, otherPath)).status, 404);
      assert.equal((await call(page, otherPath + '/images/217a6e7e-d639-47d9-a7ce-220c2e955e35/archive',
        { method: 'POST', body: { reason: 'Disposable security test' } })).status, 404);
      assert.equal((await call(page, ownPath + '/reassign',
        { method: 'POST', body: { officer_id: identity.user.officer_profile.id, reason: 'Disposable test' } })).status, 403);
      assert.equal((await call(page, '/inspections', { method: 'POST', body: {}, omitCsrf: true })).status, 403);
    }
    await a.reload();
    assert.equal((await call(a, '/users/me')).json.id, accountA.user.id);

    const fresh = await context.newPage();
    await fresh.goto(hosts[0] + '/app');
    await fresh.waitForURL(hosts[0] + '/login');
    assert.equal((await call(fresh, '/users/me')).status, 401);
    const popup = a.waitForEvent('popup');
    await a.evaluate(() => { window.open('/app', '_blank'); });
    const duplicate = await popup;
    await duplicate.waitForLoadState();
    assert.equal((await call(duplicate, '/users/me')).json.id, accountA.user.id);

    const priorCookie = (await context.cookies(hosts[0])).find(cookie => cookie.name === '__Host-officer_session');
    const replacement = await login(fresh, hosts[0], 'b');
    const stale = await call(a, '/inspections', { method: 'POST', body: {}, binding: accountA.session_id });
    assert.equal(stale.status, 401);
    assert.equal((await call(duplicate, '/users/me', { binding: accountA.session_id })).status, 401);
    await a.waitForURL(hosts[0] + '/login');
    await a.getByRole('alert').filter({ hasText: 'Your session changed or expired' }).waitFor();

    const quarantined = await browser.newContext({ ignoreHTTPSErrors: true });
    await quarantined.addCookies([priorCookie]);
    const old = await quarantined.newPage();
    await old.goto(hosts[0] + '/login');
    assert.equal((await call(old, '/users/me', { binding: accountA.session_id })).status, 401);
    assert.equal((await call(fresh, '/users/me')).json.id, replacement.user.id);
    assert.equal((await call(b, '/users/me')).json.id, accountB.user.id);
    assert.equal((await call(isolated, '/users/me')).json.id, otherA.user.id);

    const revoked = (await independent.cookies(hosts[0])).find(cookie => cookie.name === '__Host-officer_session');
    const logoutDone = isolated.waitForResponse(r => r.url().endsWith('/auth/logout'));
    await isolated.getByRole('button', { name: 'Sign Out' }).click();
    assert.equal((await logoutDone).status(), 204);
    await quarantined.addCookies([revoked]);
    assert.equal((await call(old, '/users/me', { binding: otherA.session_id })).status, 401);
    assert.equal((await call(b, '/users/me')).json.id, accountB.user.id);

    const concurrent = await Promise.all([
      call(fresh, '/auth/logout', { method: 'POST' }),
      call(fresh, '/auth/logout', { method: 'POST' }),
      call(b, '/users/me'),
    ]);
    assert.ok(concurrent.slice(0, 2).some(result => result.status === 204));
    assert.ok(concurrent.slice(0, 2).every(result => [204, 401].includes(result.status)));
    assert.equal(concurrent[2].json.id, accountB.user.id);
    assert.equal((await call(fresh, '/users/me')).status, 401);

    const response = await fresh.evaluate(async ({ host, sessionHeader }) => {
      try {
        const result = await fetch(host + '/api/v1/inspections', {
          method: 'POST', credentials: 'include',
          headers: { [sessionHeader]: sessionStorage.getItem('officer-session-binding') },
        });
        return result.status;
      } catch {
        return 'blocked';
      }
    }, { host: hosts[1], sessionHeader });
    assert.ok(response === 403 || response === 'blocked');
  } finally {
    await browser.close();
  }
});
