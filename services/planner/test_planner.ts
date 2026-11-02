import { PlannerClient } from './plannerClient';
import * as fs from 'fs';
import * as path from 'path';

// Load .env manually without extra npm packages
const envPath = path.join(__dirname, '.env');
if (fs.existsSync(envPath)) {
  const envContent = fs.readFileSync(envPath, 'utf-8');
  for (const line of envContent.split(/\r?\n/)) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith('#')) continue;
    const [k, ...v] = trimmed.split('=');
    if (k && v.length) {
      process.env[k.trim()] = v.join('=').trim();
    }
  }
}

const baseUrl = (process.env.PLANNER_URL || '').trim().replace(/\/+$/, '');
const token = (process.env.PLANNER_TOKEN || '').trim();
const vaultKey = (process.env.PLANNER_VAULT_KEY || '').trim();

const planner = new PlannerClient({
  baseUrl,
  token,
  vaultKey,
});

async function verifyConnection() {
  try {
    console.log(`Connecting to: ${baseUrl} ...`);
    const me = await planner.me();
    console.log("\n==========================================");
    console.log("✅ CONNECTION SUCCESSFUL!");
    console.log(`Account Name: ${me.account.displayName}`);
    console.log(`Scope:        ${me.token.scope}`);
    console.log(`Expires At:   ${me.token.expiresAt}`);
    console.log("==========================================\n");

    console.log("Pulling vault state to test decryption...");
    const { state, version } = await planner.pull();
    console.log(`✅ Decryption successful! Current Vault Version: ${version}`);
    console.log(`Open Tasks: ${state.tasks ? state.tasks.filter((t: any) => !t.completed).length : 0}`);
  } catch (err) {
    console.error("\n❌ CONNECTION FAILED:", err);
  }
}

verifyConnection();