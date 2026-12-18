import { existsSync, readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import type { SkillInfo } from '@vibeos/orchestration';

/** Read `name` and `description` from a SKILL.md YAML frontmatter (simple `key: value` lines). */
export function parseSkillFrontmatter(text: string): { name?: string; description?: string } {
  const m = /^---\r?\n([\s\S]*?)\r?\n---/.exec(text);
  if (!m) return {};
  const out: Record<string, string> = {};
  for (const line of m[1]!.split(/\r?\n/)) {
    const kv = /^(name|description):\s*(.*)$/.exec(line);
    if (kv) out[kv[1]!] = kv[2]!.trim().replace(/^["']|["']$/g, '');
  }
  return out;
}

/**
 * Discover Claude Code skills from `<dir>/skills/<name>/SKILL.md` for the user dir
 * (`~/.claude`) and each project's `.claude`. Plugin skills are not listed (they live in the
 * plugin cache and are enabled per settings); this is a best-effort, read-only view.
 */
export function discoverClaudeSkills(dirs: { dir: string; scope: string }[]): SkillInfo[] {
  const out: SkillInfo[] = [];
  for (const { dir, scope } of dirs) {
    const root = join(dir, 'skills');
    if (!existsSync(root)) continue;
    for (const entry of readdirSync(root)) {
      const file = join(root, entry, 'SKILL.md');
      try {
        if (!statSync(file).isFile()) continue;
        const fm = parseSkillFrontmatter(readFileSync(file, 'utf8').slice(0, 4000));
        out.push({
          name: fm.name || entry,
          description: (fm.description ?? '').slice(0, 300),
          scope,
          path: file,
        });
      } catch {
        // Unreadable or missing SKILL.md: skip.
      }
    }
  }
  return out;
}
