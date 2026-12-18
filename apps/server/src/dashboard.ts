import { readFile } from 'node:fs/promises';
import { join } from 'node:path';
import type { FastifyInstance } from 'fastify';
import { REPO_ROOT } from './config.ts';

const PUBLIC_DIR = join(REPO_ROOT, 'apps/dashboard/public');

/** Fixed allowlist: no path parameters, so no traversal surface. Files are re-read per request. */
const FILES: Record<string, { file: string; type: string }> = {
  '/': { file: 'index.html', type: 'text/html; charset=utf-8' },
  '/app.js': { file: 'app.js', type: 'text/javascript; charset=utf-8' },
  '/dom.js': { file: 'dom.js', type: 'text/javascript; charset=utf-8' },
  '/panels.js': { file: 'panels.js', type: 'text/javascript; charset=utf-8' },
  '/question.js': { file: 'question.js', type: 'text/javascript; charset=utf-8' },
  '/styles.css': { file: 'styles.css', type: 'text/css; charset=utf-8' },
};

export function registerDashboard(app: FastifyInstance): void {
  for (const [route, { file, type }] of Object.entries(FILES)) {
    app.get(route, async (_req, reply) => {
      const body = await readFile(join(PUBLIC_DIR, file));
      return reply
        .type(type)
        .header('cache-control', 'no-store')
        .header('content-security-policy', "default-src 'self'; connect-src 'self' ws: wss:")
        .send(body);
    });
  }
}
