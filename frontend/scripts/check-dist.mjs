// test:dist (ARCHITECTURE section 9.4, ADR-028 D2): the production bundle must be CSP-compatible
// and must not ship dev-only surfaces (SEC-20, SEC-21). Run after `npm run build`.
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';

const dist = fileURLToPath(new URL('../dist/', import.meta.url));
const failures = [];

function walk(dir) {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    return statSync(path).isDirectory() ? walk(path) : [path];
  });
}

let files;
try {
  files = walk(dist);
} catch {
  console.error('frontend/dist not found: run `npm run build` first.');
  process.exit(1);
}

for (const file of files) {
  const rel = relative(dist, file).replaceAll('\\', '/');
  if (rel.endsWith('.html')) {
    const html = readFileSync(file, 'utf8');
    for (const match of html.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi)) {
      const attrs = match[1] ?? '';
      const body = (match[2] ?? '').trim();
      if (!/\bsrc\s*=/.test(attrs) || body.length > 0) failures.push(`${rel}: inline <script>`);
    }
    if (/<style\b/i.test(html)) failures.push(`${rel}: inline <style> element`);
    if (/\sstyle\s*=/i.test(html)) failures.push(`${rel}: inline style= attribute`);
    if (/\son[a-z]+\s*=/i.test(html)) failures.push(`${rel}: inline event handler attribute`);
  }
  if (/\.(js|css|html)$/.test(rel)) {
    const text = readFileSync(file, 'utf8');
    if (text.includes('/dev/sim')) failures.push(`${rel}: references the dev-only /dev/sim API`);
    if (/data:(font|application\/(x-)?font)/i.test(text)) failures.push(`${rel}: data: font URI`);
  }
}

if (!files.some((f) => f.endsWith('index.html'))) failures.push('index.html missing from dist');

if (failures.length > 0) {
  console.error(`test:dist failed (${failures.length}):\n - ${failures.join('\n - ')}`);
  process.exit(1);
}
console.log(`test:dist ok: ${files.length} files checked, CSP-compatible, no dev surfaces.`);
