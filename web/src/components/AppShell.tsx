"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { ChevronsUpDown, ClipboardCheck, LibraryBig, LogOut, Menu, MessageSquareQuote, Monitor, Moon, Sun, Upload, X } from "lucide-react";
import { api, ApiError, type Me, type WorkOrderQueue } from "@/lib/api";
import { supabase } from "@/lib/supabase";
import { BRAND } from "@/lib/brand";
import { cn } from "@/lib/cn";
import { applyTheme, getTheme, setTheme, type ThemeChoice } from "@/lib/theme";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { ErrorState } from "@/components/ui/states";

const MeContext = createContext<Me | null>(null);

/** The logged-in person (role, properties, what they may do). */
export function useMe(): Me {
  const me = useContext(MeContext);
  if (!me) throw new Error("useMe outside AppShell");
  return me;
}

const ROLE_LABEL = { staff: "Staff", manager: "Manager", admin: "Admin" } as const;

function navFor(me: Me) {
  return [
    { href: "/search/", label: "Ask", icon: MessageSquareQuote },
    { href: "/library/", label: "Documents", icon: LibraryBig },
    ...(me.can_upload ? [{ href: "/upload/", label: "Upload", icon: Upload }] : []),
    { href: "/approvals/", label: "Work orders", icon: ClipboardCheck },
  ];
}

function initials(me: Me) {
  const name = me.full_name ?? me.email;
  return name
    .split(/[\s.@]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]!.toUpperCase())
    .join("");
}

function Wordmark() {
  return (
    <div>
      <p className="font-serif text-[1.75rem] font-medium leading-none tracking-tight text-side-strong">{BRAND.short}</p>
      <p className="mt-1.5 text-xs text-side-muted">
        {BRAND.name.replace(`${BRAND.short} `, "")}, {BRAND.product.toLowerCase()}
      </p>
    </div>
  );
}

function ThemeSwitch() {
  const [choice, setChoice] = useState<ThemeChoice>("system");
  useEffect(() => {
    // Read the saved choice after mount (localStorage isn't there during the build).
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setChoice(getTheme());
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const follow = () => getTheme() === "system" && applyTheme("system");
    mq.addEventListener("change", follow);
    return () => mq.removeEventListener("change", follow);
  }, []);
  const options: { value: ThemeChoice; label: string; icon: typeof Sun }[] = [
    { value: "light", label: "Light", icon: Sun },
    { value: "dark", label: "Dark", icon: Moon },
    { value: "system", label: "Auto", icon: Monitor },
  ];
  return (
    <div role="radiogroup" aria-label="Appearance" className="grid grid-cols-3 gap-1 rounded-control bg-black/20 p-1">
      {options.map((o) => (
        <button
          key={o.value}
          role="radio"
          aria-checked={choice === o.value}
          onClick={() => {
            setTheme(o.value);
            setChoice(o.value);
          }}
          className={cn(
            "flex items-center justify-center gap-1.5 rounded px-2 py-1.5 text-xs font-medium transition-colors duration-150",
            choice === o.value ? "bg-side-hover text-side-strong" : "text-side-ink hover:text-side-strong",
          )}
        >
          <o.icon className="h-3.5 w-3.5" aria-hidden />
          {o.label}
        </button>
      ))}
    </div>
  );
}

function UserMenu({ me }: { me: Me }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => !box.current?.contains(e.target as Node) && setOpen(false);
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);
  const scope = me.role === "admin" ? "All properties" : me.properties.map((p) => p.name).join(", ") || "No properties yet";
  return (
    <div ref={box} className="relative">
      {open && (
        <div id="user-menu" className="absolute inset-x-0 bottom-full mb-2 animate-rise rounded-panel border border-white/10 bg-side p-4 shadow-overlay">
          <p className="truncate text-sm text-side-ink">{me.email}</p>
          <p className="mt-3 text-xs text-side-muted">Can see</p>
          <p className="mt-0.5 text-sm text-side-strong">{scope}</p>
          <p className="mt-4 mb-1.5 text-xs text-side-muted">Appearance</p>
          <ThemeSwitch />
          <button
            onClick={() => supabase.auth.signOut()}
            className="mt-4 flex w-full items-center gap-2 rounded-control px-2 py-1.5 text-sm text-side-ink hover:bg-side-hover hover:text-side-strong"
          >
            <LogOut className="h-4 w-4" aria-hidden />
            Log out
          </button>
        </div>
      )}
      <button
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        aria-controls="user-menu"
        className="flex w-full items-center gap-3 rounded-control p-2 text-left hover:bg-side-hover"
      >
        <span className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-side-accent/20 text-xs font-semibold text-side-accent">{initials(me)}</span>
        <span className="min-w-0 flex-1">
          <span className="block truncate text-sm font-medium text-side-strong">{me.full_name ?? me.email}</span>
          <span className="block truncate text-xs text-side-muted">{ROLE_LABEL[me.role]}</span>
        </span>
        <ChevronsUpDown className="h-4 w-4 text-side-muted" aria-hidden />
      </button>
    </div>
  );
}

function SidebarContent({ me, pending, onNavigate }: { me: Me; pending: number | null; onNavigate?: () => void }) {
  const pathname = usePathname();
  return (
    <div className="flex h-full flex-col px-4 pb-4 pt-7">
      <div className="px-2 pb-9">
        <Wordmark />
      </div>
      <nav aria-label="Main" className="flex-1 space-y-0.5">
        {navFor(me).map((item) => {
          const active = pathname.startsWith(item.href.replace(/\/$/, ""));
          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={onNavigate}
              aria-current={active ? "page" : undefined}
              className={cn(
                "relative flex items-center gap-3 rounded-control px-3 py-2.5 text-base font-medium transition-colors duration-150",
                active ? "bg-side-hover text-side-strong" : "text-side-ink hover:bg-side-hover/60 hover:text-side-strong",
              )}
            >
              {active && <span aria-hidden className="absolute inset-y-2 left-0 w-0.5 rounded-full bg-side-accent" />}
              <item.icon className="h-[18px] w-[18px]" strokeWidth={1.7} aria-hidden />
              {item.label}
              {item.href === "/approvals/" && pending ? (
                <span className="ml-auto rounded-full bg-side-accent/20 px-2 py-0.5 text-xs font-semibold text-side-accent">
                  {pending}
                  <span className="sr-only"> waiting for review</span>
                </span>
              ) : null}
            </Link>
          );
        })}
      </nav>
      <div className="border-t border-white/10 pt-3">
        <UserMenu me={me} />
      </div>
    </div>
  );
}

function MobileSheet({ open, onClose, children }: { open: boolean; onClose: () => void; children: React.ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) d.showModal();
    if (!open && d.open) d.close();
  }, [open]);
  return (
    <dialog
      ref={ref}
      onClose={onClose}
      onClick={(e) => e.target === ref.current && onClose()}
      aria-label="Menu"
      className="m-0 h-full max-h-none w-72 max-w-[85vw] bg-side p-0 text-side-ink"
    >
      <button onClick={onClose} aria-label="Close menu" className="absolute right-3 top-5 rounded-control p-2 text-side-ink hover:bg-side-hover">
        <X className="h-5 w-5" aria-hidden />
      </button>
      {children}
    </dialog>
  );
}

function ShellSkeleton() {
  return (
    <div className="flex min-h-screen" aria-busy="true" aria-label="Loading">
      <div className="hidden w-64 shrink-0 bg-side md:block" />
      <div className="flex-1 px-6 py-10 md:px-14">
        <Skeleton className="h-9 w-48" />
        <Skeleton className="mt-4 h-4 w-80 max-w-full" />
        <Skeleton className="mt-12 h-32 w-full max-w-2xl" />
      </div>
    </div>
  );
}

export default function AppShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [me, setMe] = useState<Me | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const [pending, setPending] = useState<number | null>(null);
  const [attempt, setAttempt] = useState(0);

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
        if (!cancelled) {
          setMe(who);
          setError(null);
        }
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
  }, [router, attempt]);

  // The badge on "Work orders": how many wait for review. Best effort only.
  const refreshPending = useCallback(() => {
    api<WorkOrderQueue>("/api/work-orders?status=pending_review")
      .then((q) => setPending(q.available ? q.counts.pending_review ?? 0 : null))
      .catch(() => setPending(null));
  }, []);
  useEffect(() => {
    if (me) refreshPending();
  }, [me, pathname, refreshPending]);

  // Close the phone menu whenever the page changes.
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setMenuOpen(false);
  }, [pathname]);

  if (error) {
    return (
      <div className="mx-auto mt-24 max-w-md px-5">
        <ErrorState title="Can't load your account" message={error} onRetry={() => setAttempt((n) => n + 1)} />
        <div className="mt-4 text-center">
          <Button variant="ghost" size="sm" onClick={() => supabase.auth.signOut()}>
            Log out
          </Button>
        </div>
      </div>
    );
  }
  if (!me) return <ShellSkeleton />;

  return (
    <MeContext.Provider value={me}>
      <a href="#main" className="sr-only z-50 rounded-control bg-primary px-4 py-2 text-primary-ink focus:not-sr-only focus:fixed focus:left-4 focus:top-4">
        Skip to content
      </a>
      <div className="flex min-h-screen">
        <aside className="sticky top-0 hidden h-screen w-64 shrink-0 bg-side md:block">
          <SidebarContent me={me} pending={pending} />
        </aside>
        <div className="flex min-w-0 flex-1 flex-col">
          <header className="sticky top-0 z-30 flex items-center gap-3 bg-side px-4 py-3 md:hidden">
            <button
              onClick={() => setMenuOpen(true)}
              aria-label="Open menu"
              aria-expanded={menuOpen}
              className="-ml-1 rounded-control p-2 text-side-ink hover:bg-side-hover"
            >
              <Menu className="h-5 w-5" aria-hidden />
            </button>
            <span className="font-serif text-xl font-medium text-side-strong">{BRAND.short}</span>
          </header>
          <MobileSheet open={menuOpen} onClose={() => setMenuOpen(false)}>
            <SidebarContent me={me} pending={pending} onNavigate={() => setMenuOpen(false)} />
          </MobileSheet>
          <main id="main" tabIndex={-1} className="flex-1 outline-none">
            {children}
          </main>
        </div>
      </div>
    </MeContext.Provider>
  );
}

/** Page heading: serif title, a one-line description and optional actions. */
export function PageTitle({ title, subtitle, children }: { title: string; subtitle?: string; children?: React.ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-4 border-b border-line pb-6">
      <div className="min-w-0">
        <h1 className="font-serif text-[1.75rem] leading-tight tracking-tight text-ink md:text-2xl">{title}</h1>
        {subtitle && <p className="mt-2 max-w-2xl text-base text-muted">{subtitle}</p>}
      </div>
      {children}
    </div>
  );
}

/** Standard page padding. */
export function Page({ children, className }: { children: React.ReactNode; className?: string }) {
  return <div className={cn("mx-auto w-full max-w-6xl px-5 pb-16 pt-8 md:px-12 md:pt-10", className)}>{children}</div>;
}
