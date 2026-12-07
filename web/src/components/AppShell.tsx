"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useContext, useEffect, useState } from "react";
import { api, ApiError, type Me } from "@/lib/api";
import { supabase } from "@/lib/supabase";

const MeContext = createContext<Me | null>(null);

/** The logged-in person (role, properties, what they may do). */
export function useMe(): Me {
  const me = useContext(MeContext);
  if (!me) throw new Error("useMe outside AppShell");
  return me;
}

const NAV = [
  { href: "/search/", label: "Search", icon: "M21 21l-4.3-4.3M10.5 18a7.5 7.5 0 1 1 0-15 7.5 7.5 0 0 1 0 15Z" },
  { href: "/library/", label: "Document library", icon: "M4 5a2 2 0 0 1 2-2h9l5 5v11a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5Zm10-2v5h5" },
  { href: "/upload/", label: "Upload", icon: "M12 16V4m0 0-4 4m4-4 4 4M4 16v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2" },
  { href: "/approvals/", label: "Approval queue", icon: "M9 12l2 2 4-4M5 4h14a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1Z" },
];

export function Icon({ d, className = "h-5 w-5" }: { d: string; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" className={className} aria-hidden>
      <path d={d} />
    </svg>
  );
}

const ROLE_LABEL = { staff: "Staff", manager: "Manager", admin: "Admin" } as const;

export default function AppShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [me, setMe] = useState<Me | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      const { data } = await supabase.auth.getSession();
      if (!data.session) {
        router.replace("/login/");
        return;
      }
      try {
        const who = await api<Me>("/api/me");
        if (!cancelled) setMe(who);
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) {
          await supabase.auth.signOut();
          router.replace("/login/");
        } else if (!cancelled) {
          setError(e instanceof Error ? e.message : String(e));
        }
      }
    })();
    const { data: sub } = supabase.auth.onAuthStateChange((event) => {
      if (event === "SIGNED_OUT") router.replace("/login/");
    });
    return () => {
      cancelled = true;
      sub.subscription.unsubscribe();
    };
  }, [router]);

  if (error) {
    return (
      <div className="mx-auto mt-24 max-w-md rounded-xl border border-rose-200 bg-white p-6 text-sm shadow-sm">
        <p className="font-semibold text-rose-700">Can&apos;t load your account</p>
        <p className="mt-2 text-slate-600">{error}</p>
        <button onClick={() => supabase.auth.signOut()} className="mt-4 text-sm font-medium text-slate-700 underline">
          Log out
        </button>
      </div>
    );
  }
  if (!me) {
    return <div className="mt-32 text-center text-sm text-slate-400">Loading…</div>;
  }

  const scope =
    me.role === "admin" ? "All properties" : me.properties.map((p) => p.name).join(", ") || "No properties yet";

  return (
    <MeContext.Provider value={me}>
      <div className="flex min-h-screen">
        <aside className="hidden w-64 shrink-0 flex-col bg-slate-900 text-slate-300 md:flex">
          <div className="px-6 pb-6 pt-7">
            <div className="flex items-center gap-2.5">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-teal-500 text-sm font-bold text-white">N</div>
              <div>
                <p className="text-sm font-semibold leading-tight text-white">Northstar</p>
                <p className="text-xs leading-tight text-slate-400">Property operations</p>
              </div>
            </div>
          </div>
          <nav className="flex-1 space-y-1 px-3">
            {NAV.map((item) => {
              const active = pathname.startsWith(item.href.replace(/\/$/, ""));
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition ${
                    active ? "bg-slate-800 font-medium text-white" : "hover:bg-slate-800/60 hover:text-white"
                  }`}
                >
                  <Icon d={item.icon} />
                  {item.label}
                </Link>
              );
            })}
          </nav>
          <div className="border-t border-slate-800 px-6 py-5 text-xs">
            <p className="truncate font-medium text-white">{me.full_name ?? me.email}</p>
            <p className="mt-0.5 truncate text-slate-400">{me.email}</p>
            <p className="mt-2 inline-block rounded bg-slate-800 px-2 py-0.5 text-[11px] font-medium text-teal-300">
              {ROLE_LABEL[me.role]}
            </p>
            <p className="mt-2 text-slate-400">{scope}</p>
            <button onClick={() => supabase.auth.signOut()} className="mt-4 font-medium text-slate-300 hover:text-white">
              Log out
            </button>
          </div>
        </aside>
        <div className="flex min-w-0 flex-1 flex-col">
          {/* Small screens: a top bar instead of the sidebar */}
          <header className="flex items-center gap-4 overflow-x-auto border-b border-slate-200 bg-white px-4 py-3 text-sm md:hidden">
            <span className="font-semibold">Northstar</span>
            {NAV.map((item) => (
              <Link key={item.href} href={item.href} className="whitespace-nowrap text-slate-600">
                {item.label}
              </Link>
            ))}
            <button onClick={() => supabase.auth.signOut()} className="ml-auto whitespace-nowrap text-slate-500">
              Log out
            </button>
          </header>
          <main className="mx-auto w-full max-w-5xl flex-1 px-5 py-8 md:px-10 md:py-10">{children}</main>
        </div>
      </div>
    </MeContext.Provider>
  );
}

export function PageTitle({ title, subtitle, children }: { title: string; subtitle?: string; children?: React.ReactNode }) {
  return (
    <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-slate-500">{subtitle}</p>}
      </div>
      {children}
    </div>
  );
}
