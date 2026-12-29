#!/usr/bin/env node
// RAEN Autopilot - OpenSea watch (read-only; requires only OPENSEA_API_KEY + GITHUB_TOKEN).
// Checks RAEN's OpenSea-held NFTs for new offers and active listings, and opens a
// GitHub issue when something needs a human decision (an offer, or a listing missing).
// State: state/opensea.json (committed by the workflow), never holds secrets.
import { OpenSeaAPI, Chain } from '@opensea/sdk';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const STATE = path.join(ROOT, 'state');
const STATE_FILE = path.join(STATE, 'opensea.json');
const WALLET = (process.env.OPENSEA_WALLET || '0xfbc0eb7811d477e55261d956df39f0046e192240').toLowerCase();
const REPO = process.env.GITHUB_REPOSITORY || 'bshelby88/raen-agent-autopilot';
const GH_TOKEN = process.env.GITHUB_TOKEN || process.env.GH_TOKEN || '';

const ASSETS = [
  { contract: '0xc771263915cbe17d0f2835319347de279532e253', label: 'Diamond Genesis', ids: ['1', '2', '3', '4', '5', '6', '7', '8', '9', '10'] },
  { contract: '0xf582ac875d3e19e3adec7eb7548fe89b3b77cb6b', label: 'Ruby Wisdom', ids: ['1', '2', '3', '4', '5', '6', '7', '8', '9', '10'] },
  { contract: '0x8004a169fb4a3325136eb29fa0ceb6d2e539a432', slug: 'agentidentity-base', label: 'RAEN MCP Gateway identity', ids: ['1178050'] },
];

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const now = () => new Date().toISOString().replace(/\.\d+Z$/, 'Z');

function readApiKey() {
  if (process.env.OPENSEA_API_KEY) return process.env.OPENSEA_API_KEY.trim();
  const p = path.join(os.homedir(), '.opensea', 'api_key');
  return fs.existsSync(p) ? fs.readFileSync(p, 'utf8').trim() : '';
}

function readState() {
  try { return JSON.parse(fs.readFileSync(STATE_FILE, 'utf8')); } catch { return { seen_offers: {}, last_run: null, assets: [] }; }
}
function writeState(s) {
  fs.mkdirSync(STATE, { recursive: true });
  fs.writeFileSync(STATE_FILE, JSON.stringify(s, null, 2) + '\n');
}

async function retry(fn, label) {
  let last = null;
  for (let i = 0; i < 5; i++) {
    try { return await fn(); } catch (e) {
      last = e;
      const code = e?.statusCode || e?.status || '';
      console.log(`retry ${label} ${code || e?.message}`);
      await sleep(3000 * (i + 1));
    }
  }
  throw last;
}

async function gh(method, apiPath, body) {
  if (!GH_TOKEN) return null;
  const r = await fetch(`https://api.github.com${apiPath}`, {
    method,
    headers: {
      authorization: `Bearer ${GH_TOKEN}`,
      accept: 'application/vnd.github+json',
      'x-github-api-version': '2022-11-28',
      ...(body ? { 'content-type': 'application/json' } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  const text = await r.text();
  let json = null;
  try { json = JSON.parse(text); } catch { /* not json */ }
  return { status: r.status, json, text };
}

async function ensureIssue(title, body) {
  const open = await gh('GET', `/repos/${REPO}/issues?state=open&per_page=100`);
  const existing = open?.json?.find?.((it) => it.title === title);
  if (existing) return { action: 'exists', number: existing.number };
  const created = await gh('POST', `/repos/${REPO}/issues`, { title, body });
  return { action: 'created', status: created?.status, number: created?.json?.number };
}

function priceOf(o) {
  const p = o?.price?.current;
  if (p == null) return null;
  if (typeof p === 'object') return { value: String(p.value ?? ''), currency: p.currency ?? null, decimals: p.decimals ?? null };
  return p;
}

const apiKey = readApiKey();
if (!apiKey) {
  console.log('no OPENSEA_API_KEY - skipping OpenSea watch');
  process.exit(0);
}

const api = new OpenSeaAPI({ apiKey, chain: Chain.Base });
const state = readState();
const assets = [];
const newOffers = [];
const unlisted = [];

for (const asset of ASSETS) {
  // listings made by our wallet for this collection (one call per collection)
  let listingsRes = null;
  try {
    listingsRes = await retry(() => api.listings.getAllListings(asset.contract, 50, undefined, true, WALLET), `listings ${asset.label}`);
  } catch (e) {
    console.log(`listings failed ${asset.label}: ${e?.statusCode || ''} ${String(e?.message || e).slice(0, 120)}`);
  }
  const listings = listingsRes?.listings || [];
  const listed = new Set();
  let soonestEnd = null;
  for (const l of listings) {
    const params = l?.protocolData?.parameters || l?.protocol_data?.parameters || {};
    const item = (params.offer || [])[0] || {};
    if (item.identifierOrCriteria != null) listed.add(String(item.identifierOrCriteria));
    const end = Number(params.endTime || 0);
    if (end > 0 && (soonestEnd == null || end < soonestEnd)) soonestEnd = end;
  }

  for (const id of asset.ids) {
    let offers = [];
    try {
      const res = await retry(() => api.offers.getOffersByNFT(asset.slug || asset.contract, id, 3, undefined, asset.contract), `offers ${asset.label}#${id}`);
      offers = res?.offers || [];
    } catch (e) {
      console.log(`offers failed ${asset.label}#${id}: ${e?.statusCode || ''} ${String(e?.message || e).slice(0, 120)}`);
    }
    const offersOut = offers.map((o) => ({
      orderHash: o.orderHash || o.order_hash,
      price: priceOf(o),
      maker: o?.protocolData?.parameters?.offerer || o?.protocol_data?.parameters?.offerer || o?.maker || null,
      expiration: o?.protocolData?.parameters?.endTime || o?.protocol_data?.parameters?.endTime || null,
    }));
    for (const o of offersOut) {
      if (!state.seen_offers[o.orderHash]) {
        state.seen_offers[o.orderHash] = { first_seen: now(), asset: asset.label, tokenId: id, price: o.price, maker: o.maker };
        newOffers.push({ asset: asset.label, contract: asset.contract, tokenId: id, ...o });
      }
    }
    const isListed = listed.has(String(id));
    if (!isListed) unlisted.push(`${asset.label}#${id}`);
    assets.push({
      asset: asset.label, contract: asset.contract, tokenId: id, listed: isListed,
      offers: offersOut.length, best_offer: offersOut[0]?.price ?? null,
    });
    await sleep(700);
  }
  await sleep(700);
}

// prune seen_offers to the most recent 5000
const keys = Object.keys(state.seen_offers);
if (keys.length > 5000) {
  keys.sort((a, b) => String(state.seen_offers[a].first_seen).localeCompare(String(state.seen_offers[b].first_seen)));
  for (const k of keys.slice(0, keys.length - 5000)) delete state.seen_offers[k];
}

state.assets = assets;
state.wallet = WALLET;
state.last_run = {
  at: now(),
  assets_checked: assets.length,
  listed: assets.filter((a) => a.listed).length,
  unlisted: unlisted.length,
  new_offers: newOffers.length,
  total_offers_now: assets.reduce((n, a) => n + (a.offers || 0), 0),
};
writeState(state);

if (newOffers.length) {
  const body = `RAEN Autopilot found **${newOffers.length} new offer(s)** on RAEN NFTs at ${now()}.\n\n` +
    newOffers.map((o) => `- **${o.asset} #${o.tokenId}** - price ${JSON.stringify(o.price)} - maker \`${o.maker}\` - order \`${o.orderHash}\``).join('\n') +
    `\n\nAccepting an offer moves an NFT for ETH: the owner must decide. To accept:\n` +
    '`cd ~/raen/tools/opensea && node accept-offer.mjs <contract> <tokenId> <orderHash>` (see README).';
  console.log('NEW OFFERS', JSON.stringify(newOffers));
  console.log('issue', JSON.stringify(await ensureIssue('[autopilot] OpenSea offer received', body)));
}

if (unlisted.length) {
  console.log(`unlisted assets: ${unlisted.join(', ')}`);
}

console.log(JSON.stringify({ ok: true, ...state.last_run }));
