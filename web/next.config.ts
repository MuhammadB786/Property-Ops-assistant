import type { NextConfig } from "next";

// The web app reads its settings from the repo's main .env file (one level
// up), so there is only one settings file to fill in. Only the two values
// that are safe in a browser are passed through: the Supabase address and
// the publishable key. The secret key never reaches the web app.
try {
  process.loadEnvFile("../.env");
} catch {
  // No ../.env (for example inside Docker): use the real environment.
}

const nextConfig: NextConfig = {
  // A static site: `npm run build` writes plain HTML/JS files to out/,
  // which Vercel serves as plain files. No Node server needed in production.
  output: "export",
  trailingSlash: true,
  env: {
    NEXT_PUBLIC_SUPABASE_URL: process.env.SUPABASE_URL ?? "",
    NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY: process.env.SUPABASE_PUBLISHABLE_KEY ?? "",
    // Where the FastAPI backend runs. Empty = same address as the web app
    // (only when the API is served from the same domain).
    NEXT_PUBLIC_API_URL: process.env.WEB_API_URL ?? "http://localhost:8000",
    // Optional: the shared password of the demo logins. When set, the login
    // page shows one-click "Enter as Admin / Manager / Staff" buttons and
    // /?demo=admin signs in straight away. It ends up in the public site, so
    // only set it for a demo deployment with demo data.
    NEXT_PUBLIC_DEMO_PASSWORD: process.env.WEB_DEMO_PASSWORD ?? "",
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
