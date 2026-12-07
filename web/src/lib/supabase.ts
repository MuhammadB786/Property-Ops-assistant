import { createClient } from "@supabase/supabase-js";

const url = process.env.NEXT_PUBLIC_SUPABASE_URL ?? "";
const key = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY ?? "";

export const configMissing = !url || !key;

// Logs people in with Supabase Auth. The session is kept in the browser and
// refreshed automatically. The publishable key is safe here: it can only do
// what row-level security allows for the logged-in person.
export const supabase = createClient(url || "http://missing.invalid", key || "missing", {
  auth: { persistSession: true, autoRefreshToken: true },
});
