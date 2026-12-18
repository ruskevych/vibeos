import { readFile } from 'node:fs/promises';
import { join } from 'node:path';
import type { FastifyInstance } from 'fastify';
import { REPO_ROOT } from './config.ts';

const PUBLIC = 'apps/dashboard/public';
const JS = 'text/javascript; charset=utf-8';

/**
 * Fixed allowlist: no path parameters, so no traversal surface. Files are re-read per request.
 * `file` is relative to the repo root. The robot art (ADR-022) is served from `assets/robot/` at
 * the same path, so the dashboard's JSON imports resolve in the browser and in TypeScript alike.
 */
const FILES: Record<string, { file: string; type: string }> = {
  '/': { file: `${PUBLIC}/index.html`, type: 'text/html; charset=utf-8' },
  '/app.js': { file: `${PUBLIC}/app.js`, type: JS },
  '/dom.js': { file: `${PUBLIC}/dom.js`, type: JS },
  '/panels.js': { file: `${PUBLIC}/panels.js`, type: JS },
  '/question.js': { file: `${PUBLIC}/question.js`, type: JS },
  '/robot.js': { file: `${PUBLIC}/robot.js`, type: JS },
  '/styles.css': { file: `${PUBLIC}/styles.css`, type: 'text/css; charset=utf-8' },
  '/assets/robot/faces.json': { file: 'assets/robot/faces.json', type: 'application/json' },
  '/assets/robot/head.json': { file: 'assets/robot/head.json', type: 'application/json' },
  '/assets/robot/head.webp': { file: 'assets/robot/head.webp', type: 'image/webp' },
};

export function registerDashboard(app: FastifyInstance): void {
  for (const [route, { file, type }] of Object.entries(FILES)) {
    app.get(route, async (_req, reply) => {
      const body = await readFile(join(REPO_ROOT, file));
      return reply
        .type(type)
        .header('cache-control', 'no-store')
        .header('content-security-policy', "default-src 'self'; connect-src 'self' ws: wss:")
        .send(body);
    });
  }
}
