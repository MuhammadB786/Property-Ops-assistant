import { supabase } from "./supabase";

// One-click demo logins. Only shown when WEB_DEMO_PASSWORD was set at build
// time (see next.config.ts). They are ordinary accounts, so row-level
// security still decides what each one can see and do.
const password = process.env.NEXT_PUBLIC_DEMO_PASSWORD ?? "";

export const DEMO_LOGINS = [
  { key: "admin", email: "admin@example.com", label: "Admin", note: "Every property, every document" },
  { key: "manager", email: "manager.maple@example.com", label: "Manager", note: "Maple Court Apartments" },
  { key: "staff", email: "staff.maple@example.com", label: "Staff", note: "Read-only, Maple Court" },
] as const;

export type DemoKey = (typeof DEMO_LOGINS)[number]["key"];

export const demoEnabled = password.length > 0;

/** "?demo=admin" in the address, if it names a demo login. */
export function demoFromUrl(): DemoKey | null {
  if (!demoEnabled || typeof window === "undefined") return null;
  const v = new URLSearchParams(window.location.search).get("demo");
  return DEMO_LOGINS.find((d) => d.key === v)?.key ?? null;
}

/** Signs in as a demo login. Returns an error message, or null when it worked. */
export async function signInDemo(key: DemoKey): Promise<string | null> {
  const login = DEMO_LOGINS.find((d) => d.key === key)!;
  await supabase.auth.signOut({ scope: "local" });
  const { error } = await supabase.auth.signInWithPassword({ email: login.email, password });
  return error ? "The demo login didn't work. Try again, or log in with your email below." : null;
}
