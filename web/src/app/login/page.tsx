"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AlertTriangle, Loader2 } from "lucide-react";
import { configMissing, supabase } from "@/lib/supabase";
import { BRAND } from "@/lib/brand";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/field";
import { Notice } from "@/components/ui/states";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    supabase.auth.getSession().then(({ data }) => {
      if (data.session) router.replace("/search/");
    });
  }, [router]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const { error } = await supabase.auth.signInWithPassword({ email: email.trim(), password });
    setBusy(false);
    if (error) {
      setError(error.message === "Invalid login credentials" ? "Wrong email or password." : error.message);
      return;
    }
    router.replace("/search/");
  }

  return (
    <div className="flex min-h-screen flex-col lg:flex-row">
      <section className="relative flex flex-col justify-between overflow-hidden bg-side px-6 py-8 text-side-ink sm:px-10 lg:w-[46%] lg:p-14">
        {/* A faint plan-drawing grid: the one decorative touch, kept quiet. */}
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0 opacity-[0.07]"
          style={{
            backgroundImage:
              "linear-gradient(to right, #c9a764 1px, transparent 1px), linear-gradient(to bottom, #c9a764 1px, transparent 1px)",
            backgroundSize: "56px 56px",
            maskImage: "linear-gradient(to bottom, transparent, black 30%, black 70%, transparent)",
          }}
        />
        <div className="relative">
          <p className="font-serif text-[2rem] font-medium leading-none tracking-tight text-side-strong">{BRAND.short}</p>
          <p className="mt-2 text-sm text-side-muted">{BRAND.name.replace(`${BRAND.short} `, "")}</p>
        </div>
        <div className="relative mt-12 max-w-md lg:mt-0">
          <h2 className="font-serif text-[2.25rem] leading-[1.1] tracking-tight text-side-strong sm:text-[2.75rem]">{BRAND.tagline}</h2>
          <p className="mt-5 text-md leading-relaxed text-side-ink">
            Ask about any policy, procedure or lease and get the exact rule, quoted from the current document, with its section and page.
          </p>
        </div>
        <p className="relative mt-10 hidden text-xs text-side-muted lg:block">Demo data. Every company, tenant and document is fictional.</p>
      </section>

      <section className="flex flex-1 items-center justify-center bg-paper px-6 py-12">
        <form onSubmit={submit} className="w-full max-w-sm animate-rise" noValidate={false}>
          <h1 className="font-serif text-2xl leading-tight tracking-tight">Log in</h1>
          <p className="mt-2 text-base text-muted">Use your {BRAND.short} staff account.</p>
          {configMissing && (
            <Notice tone="urgent" icon={<AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />} className="mt-6">
              The web app can&apos;t find SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY in the .env file. See web/README.md.
            </Notice>
          )}
          <label className="mt-8 block">
            <Label>Email</Label>
            <Input type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </label>
          <label className="mt-5 block">
            <Label>Password</Label>
            <Input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
          </label>
          {error && (
            <p role="alert" className="mt-4 flex items-center gap-2 text-base text-emergency">
              <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden />
              {error}
            </p>
          )}
          <Button type="submit" disabled={busy} className="mt-7 w-full">
            {busy && <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" aria-hidden />}
            {busy ? "Logging in…" : "Log in"}
          </Button>
        </form>
      </section>
    </div>
  );
}
