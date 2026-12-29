// Official-SDK CDP credential probe. Uses @coinbase/cdp-sdk CdpClient to call
// evm.listAccounts() with each candidate (keyId, secret) pair, and also tries
// the trailing UUID of the key id as `apiKeyId`. Prints only status/message.
import { CdpClient } from "@coinbase/cdp-sdk";

const kids = { A: process.env.CDP_KID_A || "", B: process.env.CDP_KID_B || "" };
const secs = { 1: process.env.CDP_SEC_1 || "", 2: process.env.CDP_SEC_2 || "" };

for (const [kn, kidFull] of Object.entries(kids)) {
  if (!kidFull) continue;
  const variants = { full: kidFull, tail: kidFull.split("/").pop() };
  for (const [sn, sec] of Object.entries(secs)) {
    if (!sec) continue;
    for (const [vn, kid] of Object.entries(variants)) {
      try {
        const cdp = new CdpClient({ apiKeyId: kid, apiKeySecret: sec });
        const res = await cdp.evm.listAccounts({ pageSize: 1 });
        console.log(`SDK ${kn}(${vn})+${sn} OK accounts=${(res.accounts || []).length} next=${res.nextPageToken || ""}`);
      } catch (e) {
        console.log(`SDK ${kn}(${vn})+${sn} ERR status=${e?.statusCode ?? e?.response?.status ?? ""} name=${e?.name} msg=${String(e?.message || e).slice(0, 160).replace(/\s+/g, " ")}`);
      }
    }
  }
}
