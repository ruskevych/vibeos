import { buildApp } from './app.ts';
import { loadConfig, loadDotEnv } from './config.ts';
import { Store } from './db/store.ts';

loadDotEnv();
const config = loadConfig();
const store = new Store(config.dbPath);
const app = await buildApp({ store, config, logger: true });

const shutdown = async () => {
  await app.close();
  store.close();
  process.exit(0);
};
process.on('SIGINT', shutdown);
process.on('SIGTERM', shutdown);

await app.listen({ host: config.host, port: config.port });
app.log.info(`VibeOS dashboard: http://localhost:${config.port}/`);
