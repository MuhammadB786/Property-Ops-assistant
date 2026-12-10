// Takes screenshots of every screen of the static build (web/out) in light
// and dark mode, with made-up data from demo-fixtures.mjs instead of the real
// backend and Supabase. For PR pictures and the demo script.
//
//   npm run build   (any SUPABASE_URL works, e.g. https://demo.supabase.co)
//   node scripts/screenshots.mjs <output-folder> [desktop|phone|all]
//
// Needs Playwright (npx playwright, or a global install).

import { createServer } from "node:http";
import { readFile, mkdir } from "node:fs/promises";
import { existsSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";
import * as fx from "./demo-fixtures.mjs";

const require = createRequire(import.meta.url);
let chromium;
try {
  ({ chromium } = require("playwright"));
} catch {
  ({ chromium } = require(require.resolve("playwright", { paths: [process.env.PLAYWRIGHT_PATH ?? "/opt/node-tools/node_modules"] })));
}

const here = path.dirname(fileURLToPath(import.meta.url));
const OUT = process.env.OUT_DIR ?? path.join(here, "..", "out");
const dest = path.resolve(process.argv[2] ?? "screenshots");
const which = process.argv[3] ?? "all";

const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".woff2": "font/woff2", ".svg": "image/svg+xml", ".ico": "image/x-icon", ".txt": "text/plain", ".png": "image/png", ".json": "application/json" };
const server = createServer(async (req, res) => {
  let p = decodeURIComponent(new URL(req.url, "http://x").pathname);
  if (p.endsWith("/")) p += "index.html";
  let file = path.join(OUT, p);
  if (!existsSync(file)) file = path.join(OUT, "404.html");
  res.setHeader("Content-Type", TYPES[path.extname(file)] ?? "application/octet-stream");
  res.end(await readFile(file));
});
await new Promise((r) => server.listen(4173, r));
const BASE = "http://localhost:4173";

const session = {
  access_token: "demo-token",
  refresh_token: "demo-refresh",
  token_type: "bearer",
  expires_in: 3600 * 24 * 365,
  expires_at: Math.floor(Date.now() / 1000) + 3600 * 24 * 365,
  user: { id: fx.me.id, email: fx.me.email, aud: "authenticated", role: "authenticated", app_metadata: {}, user_metadata: {}, created_at: "2026-12-01T00:00:00Z" },
};

const json = (route, body, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body), headers: { "Access-Control-Allow-Origin": "*" } });

/** Scenario: name, path, signedIn, api overrides, and optional steps. */
const scenarios = [
  { name: "01-sign-in", path: "/login/", signedIn: false },
  { name: "02-ask-empty", path: "/search/" },
  {
    name: "03-ask-answer",
    path: "/search/",
    steps: async (page) => {
      await page.getByRole("textbox", { name: /question/i }).fill(fx.searchLateFee.question);
      await page.keyboard.press("Enter");
      await page.waitForTimeout(700);
    },
  },
  {
    name: "04-ask-no-match",
    path: "/search/",
    api: { search: fx.searchNoMatch },
    steps: async (page) => {
      await page.getByRole("textbox", { name: /question/i }).fill(fx.searchNoMatch.question);
      await page.keyboard.press("Enter");
      await page.waitForTimeout(700);
    },
  },
  { name: "05-documents", path: "/library/" },
  { name: "06-documents-loading", path: "/library/", api: { hang: "/api/documents" } },
  { name: "07-upload", path: "/upload/" },
  { name: "08-upload-staff-denied", path: "/upload/", api: { me: fx.staffMe } },
  { name: "09-work-orders", path: "/approvals/" },
  { name: "10-work-orders-empty", path: "/approvals/", api: { workOrders: fx.workOrdersEmpty } },
  { name: "11-backend-down", path: "/library/", api: { down: true } },
];

async function wire(page, api = {}) {
  await page.route(/supabase\.co/, (r) => json(r, {}));
  await page.route(/localhost:8000/, async (route) => {
    const url = new URL(route.request().url());
    const p = url.pathname;
    if (api.down) return route.abort("connectionrefused");
    if (api.hang && p.startsWith(api.hang)) return; // never answers: loading state
    if (p === "/api/me") return json(route, api.me ?? fx.me);
    if (p === "/api/options") return json(route, fx.options);
    if (p === "/api/documents" && route.request().method() === "GET") {
      const old = url.searchParams.get("include_old") === "true";
      return json(route, { documents: fx.documents.filter((d) => old || d.is_current) });
    }
    if (p === "/api/search") return json(route, api.search ?? fx.searchLateFee);
    if (p === "/api/work-orders") return json(route, api.workOrders ?? fx.workOrders);
    return json(route, { detail: "Not in the screenshot fixtures." }, 404);
  });
}

const sizes = { desktop: { width: 1440, height: 900 }, phone: { width: 390, height: 844 } };
const browser = await chromium.launch();
await mkdir(dest, { recursive: true });
for (const [sizeName, viewport] of Object.entries(sizes)) {
  if (which !== "all" && which !== sizeName) continue;
  for (const scheme of ["light", "dark"]) {
    for (const s of scenarios) {
      if (process.env.ONLY && !s.name.includes(process.env.ONLY)) continue;
      const ctx = await browser.newContext({ viewport, deviceScaleFactor: 2, colorScheme: scheme, reducedMotion: "reduce" });
      const page = await ctx.newPage();
      await wire(page, s.api);
      if (s.signedIn !== false) {
        await page.addInitScript((v) => localStorage.setItem("sb-demo-auth-token", v), JSON.stringify(session));
      }
      await page.goto(BASE + s.path);
      await page.waitForTimeout(900);
      if (s.steps) await s.steps(page);
      const file = path.join(dest, `${s.name}-${sizeName}-${scheme}.png`);
      await page.screenshot({ path: file, fullPage: false });
      console.log("saved", path.relative(process.cwd(), file));
      await ctx.close();
    }
  }
}
await browser.close();
server.close();
