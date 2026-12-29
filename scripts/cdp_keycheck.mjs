// One-off CDP credential probe: signs a Coinbase CDP JWT for each
// (key id, secret) pair supplied via env and calls an authenticated CDP API.
// Mirrors @coinbase/cdp-sdk generateJwt:
//   - REST JWTs include the `uris` claim: ["<METHOD> <host><path+query>"]
//   - secret is either a base64 Ed25519 key (64 bytes: seed||pub, EdDSA)
//     or a PEM / base64 PKCS8 DER EC P-256 key (ES256)
// Prints only HTTP status and a short non-secret body excerpt.
import crypto from "node:crypto";

const b64u = (b) => Buffer.from(b).toString("base64url");

function makeJwt(kid, secretRaw, method, host, pathq) {
  const now = Math.floor(Date.now() / 1000);
  const nonce = crypto.randomBytes(16).toString("hex");
  const urisPath = pathq.split("?")[0];
  const claims = { sub: kid, iss: "cdp", aud: ["cdp_service"], uris: [`${method} ${host}${urisPath}`], iat: now, nbf: now, exp: now + 120 };
  const raw = Buffer.from(secretRaw.trim(), "base64");
  let header;
  let key;
  let alg;
  if (secretRaw.includes("BEGIN")) {
    key = crypto.createPrivateKey(secretRaw);
    alg = "ES256";
    header = { alg, kid, typ: "JWT", nonce };
  } else if (raw.length === 64) {
    // Ed25519: 32-byte seed + 32-byte public key
    const jwk = { kty: "OKP", crv: "Ed25519", d: raw.subarray(0, 32).toString("base64url"), x: raw.subarray(32).toString("base64url") };
    key = crypto.createPrivateKey({ key: jwk, format: "jwk" });
    alg = "EdDSA";
    header = { alg, kid, typ: "JWT", nonce };
  } else {
    // PKCS8 DER (base64) EC key
    key = crypto.createPrivateKey({ key: raw, format: "der", type: "pkcs8" });
    alg = "ES256";
    header = { alg, kid, typ: "JWT", nonce };
  }
  const msg = `${b64u(JSON.stringify(header))}.${b64u(JSON.stringify(claims))}`;
  const sig = alg === "EdDSA"
    ? crypto.sign(null, Buffer.from(msg), key)
    : crypto.sign("sha256", Buffer.from(msg), { key, dsaEncoding: "ieee-p1363" });
  return `${msg}.${sig.toString("base64url")}`;
}

const kids = { A: process.env.CDP_KID_A || "", B: process.env.CDP_KID_B || "" };
const secs = { 1: process.env.CDP_SEC_1 || "", 2: process.env.CDP_SEC_2 || "" };
const targets = [
  ["GET", "api.cdp.coinbase.com", "/platform/v2/evm/accounts?pageSize=1"],
  ["GET", "api.cdp.coinbase.com", "/platform/v2/x402/discovery/resources?limit=1"],
];

for (const [kn, kid] of Object.entries(kids)) {
  for (const [sn, sec] of Object.entries(secs)) {
    if (!kid || !sec) { console.log(`PAIR ${kn}+${sn}: missing`); continue; }
    for (const [method, host, pathq] of targets) {
      try {
        const jwt = makeJwt(kid, sec, method, host, pathq);
        const res = await fetch(`https://${host}${pathq}`, { method, headers: { Authorization: `Bearer ${jwt}`, "User-Agent": "raen-keycheck/1.0", Accept: "application/json" } });
        const body = await res.text();
        console.log(`PAIR ${kn}+${sn} ${pathq.split("?")[0]} -> http=${res.status} ${body.slice(0, 160).replace(/\s+/g, " ")}`);
      } catch (e) {
        console.log(`PAIR ${kn}+${sn} error ${e?.message || e}`);
      }
    }
  }
}
