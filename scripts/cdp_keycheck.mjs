// One-off CDP credential probe: signs a COINBASE CDP JWT (ES256) for each
// (key id, secret) pair supplied via env and calls an authenticated CDP API.
// Prints only HTTP status and a short non-secret body excerpt.
import crypto from "node:crypto";

const b64u = (b) => Buffer.from(b).toString("base64url");

function makeJwt(kid, secretB64) {
  const raw = Buffer.from(secretB64, "base64");
  if (raw.length < 32) throw new Error(`secret too short: ${raw.length} bytes`);
  const d = raw.subarray(0, 32);
  const ecdh = crypto.createECDH("prime256v1");
  ecdh.setPrivateKey(d);
  const pub = ecdh.getPublicKey(); // 65 bytes: 04 || X || Y
  const key = crypto.createPrivateKey({
    key: {
      kty: "EC",
      crv: "P-256",
      x: pub.subarray(1, 33).toString("base64url"),
      y: pub.subarray(33, 65).toString("base64url"),
      d: d.toString("base64url"),
    },
    format: "jwk",
  });
  const now = Math.floor(Date.now() / 1000);
  const header = { alg: "ES256", typ: "JWT", kid, nonce: crypto.randomBytes(16).toString("hex") };
  const claims = { sub: kid, iss: "cdp", aud: ["cdp_service"], nbf: now, exp: now + 120 };
  const msg = `${b64u(JSON.stringify(header))}.${b64u(JSON.stringify(claims))}`;
  const sig = crypto.sign("sha256", Buffer.from(msg), { key, dsaEncoding: "ieee-p1363" });
  return `${msg}.${sig.toString("base64url")}`;
}

const kids = { A: process.env.CDP_KID_A || "", B: process.env.CDP_KID_B || "" };
const secs = { 1: process.env.CDP_SEC_1 || "", 2: process.env.CDP_SEC_2 || "" };
const targets = [
  ["GET", "https://api.cdp.coinbase.com/platform/v2/evm/accounts?pageSize=1"],
  ["GET", "https://api.cdp.coinbase.com/platform/v2/evm/token-balances/base/0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913?address=0xfbc0eb7811d477e55261d956df39f0046e192240"],
];

for (const [kn, kid] of Object.entries(kids)) {
  for (const [sn, sec] of Object.entries(secs)) {
    if (!kid || !sec) { console.log(`PAIR ${kn}+${sn}: missing`); continue; }
    try {
      const jwt = makeJwt(kid, sec);
      for (const [method, url] of targets) {
        try {
          const res = await fetch(url, { method, headers: { Authorization: `Bearer ${jwt}`, "User-Agent": "raen-keycheck/1.0", Accept: "application/json" } });
          const body = await res.text();
          console.log(`PAIR ${kn}+${sn} ${method} ${url.split("?")[0].split("/").slice(-3).join("/")} -> http=${res.status} ${body.slice(0, 200).replace(/\s+/g, " ")}`);
        } catch (e) {
          console.log(`PAIR ${kn}+${sn} fetch error ${e?.message || e}`);
        }
      }
    } catch (e) {
      console.log(`PAIR ${kn}+${sn} jwt error ${e?.message || e}`);
    }
  }
}
