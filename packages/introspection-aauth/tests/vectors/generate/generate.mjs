// Regenerates ../hellocoop.json: RFC 9421 requests under the AAuth profile,
// signed by @hellocoop/httpsig (signed_by_hellocoop) and by this package and
// verified by httpsig (signed_here_verified_by_hellocoop), once with an
// Ed25519 key and once with an ML-DSA-65 key. Needs Node.js 24.7 or later
// and uv: `npm ci && npm run generate`.
import { spawnSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import { fetch, verify } from "@hellocoop/httpsig";

const HERE = dirname(fileURLToPath(import.meta.url));
const PACKAGE = join(HERE, "..", "..", "..");
const OUT = join(HERE, "..", "hellocoop.json");
const VERSION = JSON.parse(
  readFileSync(
    join(HERE, "node_modules", "@hellocoop", "httpsig", "package.json"),
  ),
).version;

const CREATED = 1791000000;
// httpsig takes `created`, and checks it, against the clock.
Date.now = () => CREATED * 1000;

const ISSUER = "https://agents.example";
const AUTHORITY = "ps.example";
const REQUESTS = [
  {
    method: "POST",
    url: `https://${AUTHORITY}/mission`,
    body: '{"description":"Sydney"}',
  },
  { method: "GET", url: `https://${AUTHORITY}/pending/1`, body: null },
];

const b64url = (bytes) => Buffer.from(bytes).toString("base64url");
const seedOf = (first) =>
  b64url(Uint8Array.from({ length: 32 }, (_, i) => first + i));

// PKCS#8 for an Ed25519 private key, RFC 8410: this prefix, then the seed.
const ED25519_PKCS8 = Buffer.from("302e020100300506032b657004220420", "hex");

/** A private JWK from a 32-byte seed: Ed25519, or the FIPS 204 seed ξ. */
async function privateJwk(alg, seed) {
  const raw = Buffer.from(seed, "base64url");
  const key =
    alg === "Ed25519"
      ? await crypto.subtle.importKey(
          "pkcs8",
          Buffer.concat([ED25519_PKCS8, raw]),
          { name: "Ed25519" },
          true,
          ["sign"],
        )
      : await crypto.subtle.importKey("raw-seed", raw, { name: alg }, true, [
          "sign",
        ]);
  return { ...(await crypto.subtle.exportKey("jwk", key)), alg };
}

/** The public members of a JWK, sorted, as a cnf.jwk carries them. */
function publicJwk({ alg, crv, kty, x, pub }) {
  const members = { alg, crv, kty, pub, x };
  return Object.fromEntries(
    Object.entries(members).filter(([, value]) => value !== undefined),
  );
}

/** An agent token binding `jwk`. Its signature is never checked here. */
const agentToken = (jwk) =>
  [
    { alg: "EdDSA", typ: "aa-agent+jwt" },
    { cnf: { jwk }, exp: CREATED + 3600, iss: ISSUER },
  ]
    .map((part) => b64url(JSON.stringify(part)))
    .concat("sig")
    .join(".");

async function signedByHellocoop(jwk, jwt) {
  const cases = [];
  for (const { method, url, body } of REQUESTS) {
    const { headers } = await fetch(url, {
      method,
      ...(body
        ? { body, headers: { "content-type": "application/json" } }
        : {}),
      signingKey: jwk,
      signatureKey: { type: "jwt", jwt },
      dryRun: true,
    });
    cases.push({
      method,
      url,
      body,
      headers: Object.fromEntries([...headers.entries()].sort()),
    });
  }
  return cases;
}

async function verifiedByHellocoop(cases) {
  for (const { method, url, body, headers } of cases) {
    const result = await verify({
      method,
      authority: AUTHORITY,
      path: new URL(url).pathname,
      headers,
      ...(body ? { body } : {}),
    });
    if (!result.verified)
      throw new Error(`httpsig refused ${method} ${url}: ${result.error}`);
  }
  return cases;
}

const KEYS = {
  ed25519: { alg: "Ed25519", seed: seedOf(0) },
  ml_dsa_65: { alg: "ML-DSA-65", seed: seedOf(32) },
};
for (const key of Object.values(KEYS)) {
  key.privateJwk = await privateJwk(key.alg, key.seed);
  key.jwt = agentToken(publicJwk(key.privateJwk));
}

const here = spawnSync(
  "uv",
  ["run", "python", join(HERE, "sign_here.py")],
  {
    cwd: PACKAGE,
    encoding: "utf8",
    input: JSON.stringify({
      created: CREATED,
      keys: Object.fromEntries(
        Object.entries(KEYS).map(([name, { alg, seed, jwt }]) => [
          name,
          { alg, seed, jwt },
        ]),
      ),
      requests: REQUESTS,
    }),
  },
);
if (here.status !== 0) throw new Error(`sign_here.py failed:\n${here.stderr}`);
const signedHere = JSON.parse(here.stdout);

const vectors = async (name) => ({
  seed: KEYS[name].seed,
  jwt: KEYS[name].jwt,
  signed_by_hellocoop: await verifiedByHellocoop(
    await signedByHellocoop(KEYS[name].privateJwk, KEYS[name].jwt),
  ),
  signed_here_verified_by_hellocoop: await verifiedByHellocoop(
    signedHere[name],
  ),
});

const ed25519 = await vectors("ed25519");
const output = {
  about:
    "RFC 9421 requests under the AAuth profile, for tests/test_protocol.py and tests/hellocoop.rs. signed_by_hellocoop was signed by the generated_with library; signed_here_verified_by_hellocoop was signed by this package and verified by that library. The top-level cases use an Ed25519 key, which signs deterministically, so they are exact. ml_dsa_65 repeats them with an ML-DSA-65 key (RFC 9964), whose signatures are randomized: only its signatures differ from run to run. Regenerate them with tests/vectors/generate when the signer changes on purpose or the library is upgraded.",
  generated_with: `@hellocoop/httpsig ${VERSION}`,
  seed: ed25519.seed,
  jwt: ed25519.jwt,
  created: CREATED,
  signed_by_hellocoop: ed25519.signed_by_hellocoop,
  signed_here_verified_by_hellocoop: ed25519.signed_here_verified_by_hellocoop,
  ml_dsa_65: await vectors("ml_dsa_65"),
};
writeFileSync(OUT, `${JSON.stringify(output, null, 2)}\n`);
console.log(`wrote ${OUT} with @hellocoop/httpsig ${VERSION}`);
