import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtemp, readFile, readdir, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { test } from 'node:test';

test('generates application utilities when built outside the frontend directory', async () => {
  const frontend = fileURLToPath(new URL('../', import.meta.url));
  const work = await mkdtemp(join(tmpdir(), 'compliance-css-build-'));
  try {
    execFileSync(process.execPath, [
      join(frontend, 'node_modules/vite/bin/vite.js'),
      'build', frontend,
      '--config', join(frontend, 'vite.config.ts'),
      '--outDir', join(work, 'output'),
    ], {
      cwd: work,
      env: { ...process.env, VITE_API_BASE_URL: '/api/v1' },
      stdio: 'pipe',
    });
    const assets = join(work, 'output/assets');
    const files = await readdir(assets);
    const stylesheet = files.find(name => name.startsWith('index-') && name.endsWith('.css'));
    assert.ok(stylesheet, 'Production build must contain a stylesheet');
    const css = await readFile(join(assets, stylesheet), 'utf8');
    for (const utility of ['.min-h-screen{', '.object-contain{', '.max-w-xl{']) {
      assert.ok(css.includes(utility), 'Missing application utility ' + utility);
    }
  } finally {
    await rm(work, { recursive: true, force: true });
  }
});
