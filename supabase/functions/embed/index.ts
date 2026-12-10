// Phase 7: turn text into gte-small embeddings inside Supabase, for free.
//
// Supabase Edge Functions have gte-small built in (Supabase.ai), the same
// model the Python code used through sentence-transformers. So the web API on
// Vercel and the MCP server no longer need PyTorch (several GB): they send
// text here and get back the same 384 numbers per text.
//
//   POST /functions/v1/embed
//   apikey: <publishable key>            (or the secret key)
//   Authorization: Bearer <a login's access token>   (or the secret key)
//   {"texts": ["pipe burst in unit 4", "..."]}
//   -> {"embeddings": [[0.01, ...], ...], "model": "gte-small", "dimensions": 384}
//
// Only signed-in people (any active or inactive login) and holders of the
// secret key may call it, so strangers can't use up the free quota.
// Settings: supabase/config.jsonc ("functions" > "embed", verify_jwt off
// because the new sb_ keys aren't JWTs; this file checks the caller itself).

import "jsr:@supabase/functions-js/edge-runtime.d.ts";

const MODEL = "gte-small";
const DIMENSIONS = 384;
// The free plan allows 2 s of CPU per request. One text of up to 512 tokens
// takes roughly 50-250 ms, so callers send a few at a time.
const MAX_TEXTS = 16;
const MAX_CHARS = 8000; // gte-small reads at most 512 tokens anyway

const session = new Supabase.ai.Session(MODEL);
const SUPABASE_URL = Deno.env.get("SUPABASE_URL") ?? "";
const knownSecrets = new Set<string>();

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });

// Is this a real login's access token? Asks Supabase Auth, like the API does.
async function isLogin(token: string, apikey: string): Promise<boolean> {
  if (token.split(".").length !== 3 || !apikey) return false;
  const res = await fetch(`${SUPABASE_URL}/auth/v1/user`, {
    headers: { apikey, Authorization: `Bearer ${token}` },
  });
  await res.body?.cancel();
  return res.ok;
}

// Is this the project's secret key? Only the secret key may list users.
async function isSecretKey(key: string): Promise<boolean> {
  if (knownSecrets.has(key)) return true;
  const headers: Record<string, string> = { apikey: key };
  if (key.split(".").length === 3) headers.Authorization = `Bearer ${key}`; // legacy service_role
  const res = await fetch(`${SUPABASE_URL}/auth/v1/admin/users?page=1&per_page=1`, { headers });
  await res.body?.cancel();
  if (res.ok) knownSecrets.add(key);
  return res.ok;
}

async function allowed(req: Request): Promise<boolean> {
  const auth = req.headers.get("authorization") ?? "";
  const token = auth.replace(/^Bearer\s+/i, "").trim();
  const apikey = (req.headers.get("apikey") ?? "").trim();
  if (!token) return false;
  if (await isLogin(token, apikey)) return true;
  return await isSecretKey(token);
}

Deno.serve(async (req) => {
  if (req.method !== "POST") return json({ error: "Use POST with {\"texts\": [...]}" }, 405);
  if (!(await allowed(req))) return json({ error: "Log in first." }, 401);

  let texts: unknown;
  try {
    texts = (await req.json())?.texts;
  } catch {
    return json({ error: "Send JSON: {\"texts\": [...]}" }, 400);
  }
  if (!Array.isArray(texts) || texts.length === 0 || texts.some((t) => typeof t !== "string")) {
    return json({ error: "texts must be a non-empty list of strings" }, 400);
  }
  if (texts.length > MAX_TEXTS) return json({ error: `At most ${MAX_TEXTS} texts per call` }, 413);

  const embeddings: number[][] = [];
  for (const text of texts as string[]) {
    // mean_pool + normalize = what sentence-transformers does for gte-small
    // (mean of the token vectors, scaled to length 1).
    const output = (await session.run(text.slice(0, MAX_CHARS), {
      mean_pool: true,
      normalize: true,
    })) as number[];
    if (output.length !== DIMENSIONS) {
      return json({ error: `expected ${DIMENSIONS} numbers, got ${output.length}` }, 500);
    }
    embeddings.push(Array.from(output, (x) => Math.round(x * 1e6) / 1e6));
  }
  return json({ embeddings, model: MODEL, dimensions: DIMENSIONS });
});
