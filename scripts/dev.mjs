#!/usr/bin/env node
/**
 * Native (Windows/macOS/Linux) local development launcher. No Docker required.
 *
 *   node scripts/dev.mjs            migrate, then run Django (8000) + Vite (5173) + ML (8001)
 *   node scripts/dev.mjs api|web|ml  run one service
 *   node scripts/dev.mjs migrate     apply Django migrations
 *   node scripts/dev.mjs seed        load synthetic demo banks/users/issues
 *   node scripts/dev.mjs test        Django + FastAPI + web checks
 *   node scripts/dev.mjs lint        ruff check, ruff format --check, mypy
 *   node scripts/dev.mjs purge-attachments [--dry-run]  delete files of attachments past retention
 *   node scripts/dev.mjs alerts      queue SLA-breach alerts and send due Discord/Slack/email outbox rows
 *   node scripts/dev.mjs manage ...  any manage.py command
 *   node scripts/dev.mjs pytest ...  Django pytest with dev env (default: services/api/tests)
 *
 * The defaults below are SYNTHETIC LOCAL-ONLY values that match scripts/dev-db-setup.sql.
 * Any variable already present in the environment wins. Never put real credentials here.
 */
import { spawn } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';

const root = resolve(import.meta.dirname, '..');
const envFile = resolve(root, '.env');
const fileEnv = {};
if (existsSync(envFile)) {
  for (const raw of readFileSync(envFile, 'utf8').split(/\r?\n/)) {
    const line = raw.trim();
    if (!line || line.startsWith('#')) continue;
    const m = line.match(/^([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$/);
    if (!m) continue;
    let value = m[2].trim();
    if ((value.startsWith('"') && value.endsWith('"')) || (value.startsWith("'") && value.endsWith("'"))) value = value.slice(1, -1);
    fileEnv[m[1]] = value;
  }
  console.log(`Loaded .env variables: ${Object.keys(fileEnv).join(', ') || '(none)'}`);
}
const tesseractExe = 'C:/Program Files/Tesseract-OCR/tesseract.exe';
const devDefaults = {
  DJANGO_DEBUG: '1',
  DJANGO_SECRET_KEY: 'local-dev-only-not-a-secret',
  DJANGO_ALLOWED_HOSTS: 'localhost,127.0.0.1',
  DJANGO_CSRF_TRUSTED_ORIGINS: 'http://localhost:5173,http://127.0.0.1:5173',
  POSTGRES_DB: 'datasoft',
  POSTGRES_USER: 'datasoft',
  POSTGRES_PASSWORD: 'datasoft-local-dev',
  DATABASE_HOST: 'localhost',
  DATABASE_PORT: '5432',
  // Wire the API to the local ML service (E-xx dense duplicates and label suggestions).
  // The model is enabled only when its local checkpoint exists; otherwise the API falls
  // back to lexical suggestions, as the core app must when ML is offline.
  ML_MODEL_ENABLED: existsSync(resolve(root, 'models', 'multilingual-e5-small')) ? '1' : '0',
  ML_SERVICE_URL: 'http://127.0.0.1:8001',
  ML_SHARED_TOKEN: 'local-dev-ml-token-not-a-secret',
  PYTHONUTF8: '1',
  // Local OCR for attachment masking (docs/attachment-masking.md). Without Tesseract the
  // app still runs and tells users to cover sensitive details themselves.
  ...(existsSync(tesseractExe) ? { TESSERACT_CMD: tesseractExe } : {}),
  ...(existsSync(resolve(root, 'models', 'tessdata')) ? { TESSDATA_PREFIX: resolve(root, 'models', 'tessdata') } : {}),
};
const env = { ...devDefaults, ...fileEnv, ...process.env };
const hermeticEnv = Object.fromEntries(Object.entries(env).filter(([key]) =>
  key !== 'RESEND_API_KEY' && !key.startsWith('EMAIL_DELIVERY_') && key !== 'ML_SERVICE_URL' && key !== 'ML_SHARED_TOKEN'));
hermeticEnv.ML_MODEL_ENABLED = '0';
// Tests use a fake OCR backend; never call the real engine from a test run.
hermeticEnv.OCR_ENABLED = '0';
delete hermeticEnv.TESSERACT_CMD;
delete hermeticEnv.TESSDATA_PREFIX;

const api = ['uv', 'run', '--locked', '--package', 'datasoft-api'];
const manage = (...a) => [...api, 'python', 'services/api/manage.py', ...a];
const commands = {
  migrate: [manage('migrate', '--noinput')],
  seed: [manage('seed_demo')],
  api: [manage('runserver', '127.0.0.1:8000')],
  web: [['npm', 'run', '--prefix', 'apps/web', 'dev']],
  ml: [['uv', 'run', '--locked', '--package', 'datasoft-ml', '--directory', 'services/ml',
    'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8001']],
  test: [
    [...api, 'pytest', '-q', 'services/api/tests'],
    ['uv', 'run', '--locked', '--package', 'datasoft-ml', 'pytest', '-q', 'services/ml/tests'],
    ['npm', 'run', '--prefix', 'apps/web', 'check'],
  ],
  lint: [
    ['uv', 'run', '--locked', 'ruff', 'check', 'services'],
    ['uv', 'run', '--locked', 'ruff', 'format', '--check', 'services'],
    ['uv', 'run', '--locked', 'mypy', 'services/api', '--config-file', 'pyproject.toml'],
  ],
};

function quote(arg) {
  return /^[\w@%+=:,./\\-]+$/.test(arg) ? arg : `"${arg.replaceAll('"', '\\"')}"`;
}
function start(argv, label, childEnv = env) {
  // shell:true is needed to resolve npm.cmd on Windows; arguments are fixed above, not user input.
  const child = spawn(argv.map(quote).join(' '), { cwd: root, env: childEnv, shell: true, stdio: label ? 'pipe' : 'inherit' });
  if (label) {
    const prefix = chunk => chunk.toString().split(/\r?\n/).filter(Boolean).map(l => `[${label}] ${l}`).join('\n') + '\n';
    child.stdout.on('data', c => process.stdout.write(prefix(c)));
    child.stderr.on('data', c => process.stderr.write(prefix(c)));
  }
  return child;
}
const runOnce = (argv, childEnv = env) => new Promise(res => start(argv, null, childEnv).on('exit', code => res(code ?? 1)));

async function sequence(list, childEnv = env) {
  for (const argv of list) {
    const code = await runOnce(argv, childEnv);
    if (code !== 0) { console.error(`FAILED (exit ${code}): ${argv.join(' ')}`); process.exit(code); }
  }
}

/**
 * Background jobs while the dev app runs: team chat alerts (SLA check + outbox) every
 * ALERTS_INTERVAL_MINUTES (default 15) and the attachment retention purge every 24 hours.
 * Production should schedule the same commands (docs/alerts.md, docs/attachment-retention.md).
 */
function scheduleJobs() {
  const running = new Set();
  const job = (name, steps) => async () => {
    if (running.has(name)) return;
    running.add(name);
    try {
      for (const argv of steps) {
        const code = await new Promise(res => start(argv, name).on('exit', c => res(c ?? 1)));
        if (code !== 0) { console.error(`[${name}] exited with ${code}`); break; }
      }
    } finally {
      running.delete(name);
    }
  };
  const minutes = Math.max(1, Number(env.ALERTS_INTERVAL_MINUTES ?? 15) || 15);
  const alerts = job('alerts', [manage('check_sla_alerts'), manage('process_outbox')]);
  const purge = job('purge', [manage('purge_expired_attachments')]);
  setTimeout(alerts, 60_000);
  setTimeout(purge, 120_000);
  return [setInterval(alerts, minutes * 60_000), setInterval(purge, 24 * 60 * 60_000)];
}

const [cmd = 'all', ...rest] = process.argv.slice(2);
if (cmd === 'manage') await sequence([manage(...rest)]);
else if (cmd === 'alerts') await sequence([manage('check_sla_alerts'), manage('process_outbox')]);
else if (cmd === 'purge-attachments') await sequence([manage('purge_expired_attachments', ...rest)]);
else if (cmd === 'pytest') await sequence([[...api, 'pytest', ...(rest.length ? rest : ['-q', 'services/api/tests'])]], hermeticEnv);
else if (cmd === 'all') {
  await sequence(commands.migrate);
  const children = [start(commands.api[0], 'api'), start(commands.web[0], 'web'), start(commands.ml[0], 'ml')];
  console.log('API http://127.0.0.1:8000/api/health/  |  Web http://localhost:5173  |  ML http://127.0.0.1:8001/health  (Ctrl+C to stop)');
  console.log(`Jobs: alerts every ${Math.max(1, Number(env.ALERTS_INTERVAL_MINUTES ?? 15) || 15)} min, attachment purge daily.`);
  const timers = scheduleJobs();
  const stop = () => { for (const t of timers) clearInterval(t); for (const c of children) c.kill(); process.exit(0); };
  process.on('SIGINT', stop);
  for (const c of children) c.on('exit', code => { if (code) console.error(`a service exited with ${code}`); });
} else if (commands[cmd]) await sequence(commands[cmd], ['test', 'lint'].includes(cmd) ? hermeticEnv : env);
else { console.error(`Unknown command ${cmd}. Use: all|api|web|ml|migrate|seed|test|lint|manage|purge-attachments|alerts`); process.exit(2); }
