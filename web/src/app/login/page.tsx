"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AlertTriangle, ArrowRight, Loader2 } from "lucide-react";
import { configMissing, supabase } from "@/lib/supabase";
import { BRAND } from "@/lib/brand";
import { Logo } from "@/components/Logo";
import { cn } from "@/lib/cn";
import { DEMO_LOGINS, demoEnabled, demoFromUrl, signInDemo, type DemoKey } from "@/lib/demo";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/field";
import { Notice } from "@/components/ui/states";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [demoBusy, setDemoBusy] = useState<DemoKey | null>(null);

  async function enterDemo(key: DemoKey) {
    setDemoBusy(key);
    setError(null);
    const problem = await signInDemo(key);
    if (problem) {
      setError(problem);
      setDemoBusy(null);
      return;
    }
    router.replace("/search/");
  }

  useEffect(() => {
    // A demo link (?demo=admin) signs in straight away, even over another login.
    const demo = demoFromUrl();
    if (demo) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      enterDemo(demo);
      return;
    }
    supabase.auth.getSession().then(({ data }) => {
      if (data.session) router.replace("/search/");
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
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
    <div className="grid min-h-screen bg-surface lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
      <section className="flex flex-col px-6 py-6 sm:px-10">
        <Logo />
        <div className="flex flex-1 items-center justify-center py-14">
          <form onSubmit={submit} className="w-full max-w-[22rem] animate-rise">
            <h1 className="text-xl font-medium tracking-[-0.015em]">{demoEnabled ? `Welcome to ${BRAND.name}` : `Log in to ${BRAND.name}`}</h1>
            <p className="mt-1.5 text-base text-muted">{demoEnabled ? "Pick a demo login to look around. No password needed." : "Use your company staff account."}</p>
            {demoEnabled && (
              <div className="mt-7 space-y-2">
                {DEMO_LOGINS.map((d, i) => (
                  <button
                    key={d.key}
                    type="button"
                    onClick={() => enterDemo(d.key)}
                    disabled={demoBusy !== null}
                    className={cn(
                      "flex w-full items-center gap-3 rounded-panel px-4 py-3 text-left disabled:opacity-60",
                      i === 0 ? "bg-primary text-primary-ink hover:bg-primary-hover" : "bg-raised text-ink shadow-raised hover:bg-sunken",
                    )}
                  >
                    <span className="min-w-0 flex-1">
                      <span className="block text-base font-medium">Enter as {d.label}</span>
                      <span className={cn("block text-sm", i === 0 ? "text-primary-ink/70" : "text-muted")}>{d.note}</span>
                    </span>
                    {demoBusy === d.key ? (
                      <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" aria-hidden />
                    ) : (
                      <ArrowRight className="h-4 w-4 opacity-70" aria-hidden />
                    )}
                  </button>
                ))}
              </div>
            )}
            {demoEnabled && (
              <div className="mt-8 flex items-center gap-3 text-xs text-muted">
                <span className="h-px flex-1 bg-line" />
                or log in with email
                <span className="h-px flex-1 bg-line" />
              </div>
            )}
            {configMissing && (
              <Notice tone="urgent" icon={<AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />} className="mt-6">
                The web app can&apos;t find SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY in the .env file. See web/README.md.
              </Notice>
            )}
            <label className={cn("block", demoEnabled ? "mt-5" : "mt-7")}>
              <Label>Email</Label>
              <Input type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
            </label>
            <label className="mt-4 block">
              <Label>Password</Label>
              <Input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
            </label>
            {error && (
              <p role="alert" className="mt-4 flex items-center gap-2 text-base text-emergency">
                <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden />
                {error}
              </p>
            )}
            <Button type="submit" variant={demoEnabled ? "secondary" : "primary"} disabled={busy} className="mt-6 w-full">
              {busy && <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" aria-hidden />}
              {busy ? "Logging in…" : "Log in"}
            </Button>
          </form>
        </div>
        <p className="text-xs text-muted">Demo data. Every company, tenant and document is fictional.</p>
      </section>

      <section className="relative hidden overflow-hidden border-l border-line bg-paper lg:flex lg:flex-col">
        <div className="px-14 pt-16 xl:px-20">
          <h2 className="max-w-md text-2xl font-medium leading-[1.15] tracking-[-0.025em] text-ink">{BRAND.tagline}</h2>
          <p className="mt-4 max-w-md text-md leading-relaxed text-muted">
            Ask about any policy, procedure or lease. {BRAND.name} answers with the exact rule from the current document, and shows you the page.
          </p>
        </div>
        <ProductPreview />
      </section>
    </div>
  );
}

/** A still of the Ask screen: the answer, and the page it was quoted from. Decorative. */
function ProductPreview() {
  const chip = "tnum mx-0.5 inline-grid h-[1.125rem] min-w-[1.125rem] place-items-center rounded-[5px] bg-brass-soft px-1 align-middle text-[0.6875rem] font-medium text-brass";
  return (
    <div aria-hidden className="relative mt-12 flex-1 select-none">
      <div className="absolute left-14 top-0 z-10 w-[28rem] rounded-panel bg-raised p-5 shadow-overlay xl:left-20">
        <p className="text-md font-medium text-ink">Rent came in on the 7th. What late fee do we charge on $1,450?</p>
        <p className="mt-3 flex items-center gap-2 text-sm font-medium text-ink">
          <span className="h-1.5 w-1.5 rounded-full bg-ok-edge" />
          Strong match
          <span className="font-normal text-muted">Quoted from 1 current document</span>
        </p>
        <p className="mt-3 text-base leading-6 text-ink">
          If rent is late, one late fee of 8% of the overdue rent is charged on the 6th day of the month. For example, if $1,450 of rent is overdue, the late fee is $116.
          <span className="tnum mx-0.5 inline-grid h-[1.125rem] min-w-[1.125rem] place-items-center rounded-[5px] bg-brass px-1 align-middle text-[0.6875rem] font-medium text-raised">1</span>{" "}
          Rent is late if it has not been received by 11:59 p.m. on the 5th day of the month.<span className={chip}>2</span>
        </p>
      </div>
      <div className="absolute right-10 top-[14.5rem] w-[27rem] rounded-[3px] bg-sheet px-8 pb-7 pt-4 shadow-sheet">
        <div className="flex justify-between border-b border-line pb-2.5 text-xs text-muted">
          <span>Rent and late fee policy</span>
          <span className="tnum">p. 1</span>
        </div>
        <p className="mt-5 font-serif text-lg font-medium">Late fees</p>
        <p className="mt-2.5 font-serif text-[0.96875rem] leading-[1.7] text-ink/90">
          <mark>If rent is late, one late fee of 8% of the overdue rent is charged on the 6th day of the month. For example, if $1,450 of rent is overdue, the late fee is $116.</mark>{" "}
          There are no daily late fees, and no more than one late fee is charged for any month.
        </p>
        <p className="mt-3 font-serif text-[0.96875rem] leading-[1.7] text-ink/90">Late fees are never charged on unpaid fees, utilities or charge-backs: only on overdue rent.</p>
        <div className="mt-6 flex justify-between border-t border-line pt-2.5 text-xs text-muted">
          <span>Version 2, effective Jan 1, 2026</span>
          <span className="tnum">Ref S26</span>
        </div>
      </div>
    </div>
  );
}
