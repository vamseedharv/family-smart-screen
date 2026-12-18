// Starts the real backend (FC_ENV=dev, mock profile) on 127.0.0.1:8000 serving the BUILT SPA (frontend/dist).
// Used by the worker-scoped fixture in fixtures.ts. Needs: `npm --prefix frontend run build`, uv or python on PATH.
import { spawn, spawnSync } from 'node:child_process';
import { existsSync, mkdtempSync, cpSync } from 'node:fs';
import { randomBytes } from 'node:crypto';
import { tmpdir } from 'node:os';
import { join, resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..', '..');
const PORT = Number(process.env.FC_E2E_PORT ?? 8000);
const py = (process.env.FC_E2E_PY ?? 'uv run --frozen python').split(' ');

export class Backend {
  constructor(extraEnv = {}) {
    this.extraEnv = extraEnv;
    this.proc = null;
    this.work = mkdtempSync(join(tmpdir(), 'fce2e-'));
    this.base = `http://127.0.0.1:${PORT}`;
  }

  env() {
    const e = { ...process.env, PYTHONUNBUFFERED: '1', PYTHONIOENCODING: 'utf-8' };
    for (const k of Object.keys(e)) if (k.startsWith('FC_') && k !== 'FC_E2E_PY' && k !== 'FC_E2E_PORT') delete e[k];
    cpSync(join(root, 'config'), join(this.work, 'config'), { recursive: true });
    return {
      ...e,
      FC_ENV: 'dev',
      FC_BIND_HOST: '127.0.0.1',
      FC_PORT: String(PORT),
      FC_DATA_DIR: join(this.work, 'data'),
      FC_CONFIG_DIR: join(this.work, 'config'),
      FC_SECRET_KEY: randomBytes(32).toString('base64url') + '=',
      FC_INTERNAL_TOKEN: randomBytes(48).toString('base64url'),
      FC_OLLAMA_URL: 'http://127.0.0.1:9',
      ...this.extraEnv,
    };
  }

  migrate() {
    if (!existsSync(join(root, 'frontend', 'dist', 'index.html'))) {
      throw new Error('frontend/dist missing: run `npm --prefix frontend run build` first');
    }
    const env = this.env();
    for (const args of [
      ['-m', 'alembic', '-c', 'backend/db/alembic.ini', 'upgrade', 'head'],
      ['-m', 'backend.db.seed'],
    ]) {
      const r = spawnSync(py[0], [...py.slice(1), ...args], { cwd: root, env, encoding: 'utf-8' });
      if (r.status !== 0) throw new Error(`${args.join(' ')} failed:\n${r.stdout}\n${r.stderr}`);
    }
    this.runEnv = env;
  }

  async start(timeoutMs = 180_000) {
    if (!this.runEnv) this.migrate();
    this.proc = spawn(
      py[0],
      [...py.slice(1), '-m', 'uvicorn', 'backend.app.main:app', '--host', '127.0.0.1', '--port', String(PORT), '--no-proxy-headers'],
      { cwd: root, env: this.runEnv, stdio: 'ignore' },
    );
    const until = Date.now() + timeoutMs;
    while (Date.now() < until) {
      try {
        const r = await fetch(`${this.base}/api/v1/health`);
        if (r.status === 200) return;
      } catch {
        /* not up yet */
      }
      await new Promise((r) => setTimeout(r, 300));
    }
    throw new Error('backend did not become healthy');
  }

  async stop() {
    if (!this.proc) return;
    const p = this.proc;
    this.proc = null;
    if (process.platform === 'win32') spawnSync('taskkill', ['/pid', String(p.pid), '/t', '/f']);
    else p.kill('SIGTERM');
    await new Promise((r) => setTimeout(r, 500));
  }

  async restart() {
    await this.stop();
    await this.start();
  }

  /** Kiosk REST call (loopback + X-FC-Client + allowed Origin), as the SPA itself would make it. */
  async kiosk(method, path, body) {
    const headers = { 'X-FC-Client': 'kiosk', Origin: this.base };
    if (body !== undefined) headers['Content-Type'] = 'application/json';
    const r = await fetch(`${this.base}${path}`, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
    const text = await r.text();
    return { status: r.status, json: text ? JSON.parse(text) : null };
  }
}
