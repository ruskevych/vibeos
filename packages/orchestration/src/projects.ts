import { basename, isAbsolute, join, relative, resolve } from 'node:path';

export interface Project {
  name: string;
  cwd: string;
}

/** True when `path` is `root` or inside it (after resolving `..`). */
export function isWithin(root: string, path: string): boolean {
  const rel = relative(resolve(root), resolve(path));
  return rel === '' || (!rel.startsWith('..') && !isAbsolute(rel));
}

/**
 * Resolve where an agent may run. Agents only ever start inside `VIBEOS_PROJECT_ROOTS`
 * (ADR-016): a voice misrecognition must never start an agent in the home directory.
 *
 * @param roots allowed root directories (absolute)
 * @param known projects already seen (from sessions) or listed from the roots
 */
export function resolveProjectCwd(
  roots: readonly string[],
  known: readonly Project[],
  request: { cwd?: string; project?: string },
): { cwd: string } | { error: string } {
  if (roots.length === 0) return { error: 'no project roots configured (VIBEOS_PROJECT_ROOTS)' };
  let cwd: string | undefined;
  if (request.cwd) {
    if (!isAbsolute(request.cwd)) return { error: 'cwd must be an absolute path' };
    cwd = resolve(request.cwd);
  } else if (request.project) {
    const q = request.project.toLowerCase();
    const match =
      known.find((p) => p.name.toLowerCase() === q) ??
      known.find((p) => p.name.toLowerCase().includes(q));
    if (!match) return { error: `unknown project ${request.project}` };
    cwd = match.cwd;
  }
  if (!cwd) return { error: 'cwd or project is required' };
  if (!roots.some((r) => isWithin(r, cwd))) return { error: 'cwd is outside the project roots' };
  return { cwd };
}

/** Projects = direct child directories of each root, given a directory lister (I/O injected). */
export function listProjects(
  roots: readonly string[],
  listDirs: (root: string) => string[],
): Project[] {
  const out: Project[] = [];
  for (const root of roots) {
    for (const dir of listDirs(root)) {
      if (dir.startsWith('.')) continue;
      out.push({ name: basename(dir), cwd: join(root, dir) });
    }
  }
  return out;
}
