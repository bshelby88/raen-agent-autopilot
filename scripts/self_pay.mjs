// Internal self-pay to trigger/refresh Coinbase Bazaar indexing.
//
// Per Coinbase docs (x402/seller/get-discovered): "The first payment the CDP
// Facilitator settles for a route triggers indexing automatically." and a
// route with no settlement for 30 days is removed from the index.
//
// This script pays each due RAEN route from the RAEN AgentCash machine wallet
// to the RAEN canonical treasury (own wallet -> own wallet; receipts are
// flagged internal and are NEVER revenue). It refuses to run unless
// X402_PAYER_KEY derives the AgentCash address, and only pays routes whose
// last settlement is older than REPAY_AFTER_DAYS (default 25).

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { x402Client, x402HTTPClient } from "@x402/core/client";
import { ExactEvmScheme } from "@x402/evm/exact/client";
import { privateKeyToAccount } from "viem/accounts";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..");
const STATE_FILE = path.join(ROOT, "state", "bazaar.json");
const AGENTCASH = "0xfbc0eb7811d477e55261d956df39f0046e192240";
const NETWORK = "eip155:8453";
const REPAY_AFTER_DAYS = Number(process.env.REPAY_AFTER_DAYS || "25");
const FORCE = process.argv.includes("--force");

function now() {
  return new Date().toISOString().replace(/\.\d+Z$/, "Z");
}

function readState() {
  try { return JSON.parse(fs.readFileSync(STATE_FILE, "utf8")); }
  catch { return { routes: {} }; }
}

function writeState(st) {
  fs.mkdirSync(path.dirname(STATE_FILE), { recursive: true });
  fs.writeFileSync(STATE_FILE, JSON.stringify(st, null, 2, ) + "\n");
}

const st = readState();
st.routes = st.routes || {};
const due = [];
for (const [url, e] of Object.entries(st.routes)) {
  const last = e.last_paid_at ? Date.parse(e.last_paid_at) : NaN;
  const ageDays = Number.isFinite(last) ? (Date.now() - last) / 86400000 : Infinity;
  if (FORCE || ageDays >= REPAY_AFTER_DAYS) due.push({ url, entry: e, ageDays });
  else console.log(`SKIP ${url} last_paid_at=${e.last_paid_at} age_days=${ageDays.toFixed(1)}`);
}

if (due.length === 0) {
  console.log("No due routes; nothing to pay.");
  process.exit(0);
}

const pk = (process.env.X402_PAYER_KEY || "").trim();
if (!pk) {
  console.log(`PAY_SKIPPED: X402_PAYER_KEY not set; ${due.length} route(s) due`);
  process.exit(0);
}

const account = privateKeyToAccount(pk.startsWith("0x") ? pk : "0x" + pk);
if (account.address.toLowerCase() !== AGENTCASH) {
  console.error("X402_PAYER_KEY does not derive the RAEN AgentCash wallet; refusing to spend");
  process.exit(1);
}

const client = new x402Client();
const scheme = new ExactEvmScheme(account);
client.register(NETWORK, scheme);
try { client.register("base", scheme); } catch { /* v1 spelling, best effort */ }
const httpClient = new x402HTTPClient(client);

let failures = 0;
for (const { url, entry, ageDays } of due) {
  const method = entry.method || "GET";
  const body = entry.body ?? null;
  console.log(`== ${method} ${url} (age_days=${ageDays === Infinity ? "never" : ageDays.toFixed(1)})`);
  try {
    const init = {
      method,
      headers: body ? { "content-type": "application/json" } : {},
      ...(body ? { body: JSON.stringify(body) } : {}),
    };
    const first = await fetch(url, init);
    console.log("challenge_status", first.status);
    const firstText = await first.text();
    if (first.status !== 402) {
      console.log("unexpected_response", firstText.slice(0, 300));
      failures++;
      continue;
    }
    let firstBody = null;
    try { firstBody = JSON.parse(firstText); } catch { /* header-only */ }
    const paymentRequired = httpClient.getPaymentRequiredResponse((name) => first.headers.get(name), firstBody);
    const bz = paymentRequired.extensions && paymentRequired.extensions.bazaar;
    console.log("challenge_has_bazaar", Boolean(bz), "amount_atoms", (paymentRequired.accepts || [{}])[0].amount);
    const paymentPayload = await client.createPaymentPayload(paymentRequired);
    const paymentHeaders = httpClient.encodePaymentSignatureHeader(paymentPayload);
    const paid = await fetch(url, { ...init, headers: { ...(init.headers || {}), ...paymentHeaders } });
    const paidText = await paid.text();
    console.log("paid_status", paid.status);
    console.log("paid_body", paidText.slice(0, 300));
    let tx = null;
    const respHeader = paid.headers.get("payment-response") || paid.headers.get("x-payment-response");
    if (respHeader) {
      try {
        const decoded = JSON.parse(Buffer.from(respHeader, "base64").toString("utf8"));
        tx = decoded.transaction || decoded.txHash || null;
        console.log("payment_response", JSON.stringify(decoded).slice(0, 500));
        entry.last_payment_response = decoded;
      } catch { console.log("payment_response", "<undecodable>"); }
    }
    // CDP Facilitator reports Bazaar cataloging outcome in EXTENSION-RESPONSES:
    //   {"bazaar":{"status":"success"|"processing"|"rejected","rejectedReason":...}}
    const extHeader = paid.headers.get("extension-responses") || paid.headers.get("x-extension-responses");
    if (extHeader) {
      try {
        const decoded = JSON.parse(Buffer.from(extHeader, "base64").toString("utf8"));
        console.log("extension_responses", JSON.stringify(decoded).slice(0, 500));
        entry.last_extension_responses = decoded;
      } catch { console.log("extension_responses", "<undecodable>"); }
    } else {
      console.log("extension_responses", "<absent>");
      entry.last_extension_responses = null;
    }
    entry.last_paid_at = now();
    entry.last_paid_status = paid.status;
    entry.last_tx = tx;
    writeState(st);
    if (paid.status !== 200) failures++;
  } catch (e) {
    console.error("SELF_PAY_ERROR", url, e && e.message ? e.message : String(e));
    failures++;
  }
}

writeState(st);
console.log(failures ? `DONE with ${failures} failure(s)` : "DONE");
process.exit(failures ? 1 : 0);
