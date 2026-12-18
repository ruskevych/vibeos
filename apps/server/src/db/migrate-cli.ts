import { DatabaseSync } from 'node:sqlite';
import { mkdirSync } from 'node:fs';
import { dirname } from 'node:path';
import { loadConfig, loadDotEnv } from '../config.ts';
import { migrate } from './migrate.ts';

loadDotEnv();
const { dbPath } = loadConfig();
if (dbPath !== ':memory:') mkdirSync(dirname(dbPath), { recursive: true });
const db = new DatabaseSync(dbPath);
const applied = migrate(db);
db.close();
console.log(applied.length ? `applied: ${applied.join(', ')}` : 'database is up to date');
