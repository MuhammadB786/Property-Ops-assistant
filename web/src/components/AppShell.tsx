"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { ChevronsUpDown, ClipboardCheck, LibraryBig, LogOut, Menu, MessageSquareQuote, Monitor, Moon, Sun, Upload, X } from "lucide-react";
import { api, ApiError, type Me, type WorkOrderQueue } from "@/lib/api";
import { supabase } from "@/lib/supabase";
import { Logo } from "@/components/Logo";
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
    <div role="radiogroup" aria-label="Appearance" className="grid grid-cols-3 gap-0.5 rounded-control bg-sunken p-0.5">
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
            "flex h-7 items-center justify-center gap-1.5 rounded-[6px] text-xs font-medium",
            choice === o.value ? "bg-raised text-ink shadow-raised" : "text-muted hover:text-ink",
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
  return (
    <div ref={box} className="relative">
      {open && (
        <div
          id="user-menu"
          className="absolute inset-x-0 bottom-full z-40 mb-1.5 origin-bottom animate-rise rounded-panel border border-line bg-raised p-1.5 shadow-overlay"
        >
          <div className="px-2.5 pb-2.5 pt-2">
            <p className="truncate text-sm font-medium text-ink">{me.full_name ?? me.email}</p>
            <p className="truncate text-sm text-muted">{me.email}</p>
          </div>
          <div className="border-t border-line px-2.5 pb-2 pt-2.5">
            <p className="mb-1.5 text-xs text-muted">Appearance</p>
            <ThemeSwitch />
          </div>
          <button
            onClick={() => supabase.auth.signOut()}
            className="flex h-8 w-full items-center gap-2 rounded-[6px] px-2.5 text-sm text-ink hover:bg-ink/[0.05] active:!scale-100"
          >
            <LogOut className="h-4 w-4 text-muted" aria-hidden />
            Log out
          </button>
        </div>
      )}
      <button
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        aria-controls="user-menu"
        className="flex w-full items-center gap-2.5 rounded-control p-1.5 text-left hover:bg-ink/[0.04] active:!scale-100"
      >
        <span className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-brass-soft text-[0.6875rem] font-medium text-brass">{initials(me)}</span>
        <span className="min-w-0 flex-1">
          <span className="block truncate text-sm font-medium text-ink">{me.full_name ?? me.email}</span>
          <span className="block truncate text-xs text-muted">{ROLE_LABEL[me.role]}</span>
        </span>
        <ChevronsUpDown className="h-4 w-4 text-faint" aria-hidden />
      </button>
    </div>
  );
}

function SidebarContent({ me, pending, onNavigate }: { me: Me; pending: number | null; onNavigate?: () => void }) {
  const pathname = usePathname();
  const scope = me.role === "admin" ? [] : me.properties;
  return (
    <div className="flex h-full flex-col px-3 pb-3 pt-4">
      <div className="flex h-8 items-center px-1.5">
        <Logo />
      </div>
      <nav aria-label="Main" className="mt-6 space-y-0.5">
        {navFor(me).map((item) => {
          const active = pathname.startsWith(item.href.replace(/\/$/, ""));
          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={onNavigate}
              aria-current={active ? "page" : undefined}
              className={cn(
                "flex h-8 items-center gap-2.5 rounded-control px-2 text-base transition-colors duration-150",
                active ? "bg-raised font-medium text-ink shadow-raised" : "text-muted hover:bg-ink/[0.04] hover:text-ink",
              )}
            >
              <item.icon className={cn("h-4 w-4", active ? "text-ink" : "text-faint")} strokeWidth={1.75} aria-hidden />
              {item.label}
              {item.href === "/approvals/" && pending ? (
                <span className="tnum ml-auto text-xs font-medium text-brass">
                  {pending}
                  <span className="sr-only"> waiting for review</span>
                </span>
              ) : null}
            </Link>
          );
        })}
      </nav>
      <div className="mt-7 px-2">
        <p className="text-xs text-muted">{me.role === "admin" ? "Access" : "Your properties"}</p>
        <ul className="mt-2 space-y-1.5 text-sm text-muted">
          {me.role === "admin" ? (
            <li className="flex items-center gap-2.5">
              <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-ok-edge" />
              All properties
            </li>
          ) : scope.length ? (
            scope.map((p) => (
              <li key={p.id} className="flex items-center gap-2.5">
                <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-line-strong" />
                <span className="truncate">{p.name}</span>
              </li>
            ))
          ) : (
            <li>None yet</li>
          )}
        </ul>
      </div>
      <div className="mt-auto pt-3">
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
      className="m-0 h-full max-h-none w-72 max-w-[85vw] bg-paper p-0 text-ink"
    >
      <button onClick={onClose} aria-label="Close menu" className="absolute right-3 top-3.5 z-10 rounded-control p-1.5 text-muted hover:bg-ink/[0.05] hover:text-ink">
        <X className="h-5 w-5" aria-hidden />
      </button>
      {children}
    </dialog>
  );
}

function ShellSkeleton() {
  return (
    <div className="flex min-h-screen" aria-busy="true" aria-label="Loading">
      <div className="hidden w-60 shrink-0 space-y-3 px-4 pt-5 md:block">
        <Skeleton className="h-6 w-24" />
        <Skeleton className="mt-7 h-4 w-32" />
        <Skeleton className="h-4 w-28" />
        <Skeleton className="h-4 w-32" />
      </div>
      <div className="flex-1 md:py-2 md:pr-2">
        <div className="h-full min-h-[calc(100vh-1rem)] bg-surface px-6 py-6 md:rounded-shell md:border md:border-line md:px-8">
          <Skeleton className="h-5 w-40" />
          <Skeleton className="mt-3 h-4 w-80 max-w-full" />
          <Skeleton className="mt-12 h-40 w-full max-w-3xl" />
        </div>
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
      <div className="flex min-h-screen bg-paper">
        <aside className="sticky top-0 hidden h-screen w-60 shrink-0 md:block">
          <SidebarContent me={me} pending={pending} />
        </aside>
        <div className="flex min-w-0 flex-1 flex-col md:py-2 md:pr-2">
          <header className="sticky top-0 z-30 flex h-12 items-center gap-2 border-b border-line bg-surface px-3 md:hidden">
            <button
              onClick={() => setMenuOpen(true)}
              aria-label="Open menu"
              aria-expanded={menuOpen}
              className="rounded-control p-1.5 text-muted hover:bg-ink/[0.05] hover:text-ink"
            >
              <Menu className="h-5 w-5" aria-hidden />
            </button>
            <Logo />
          </header>
          <MobileSheet open={menuOpen} onClose={() => setMenuOpen(false)}>
            <SidebarContent me={me} pending={pending} onNavigate={() => setMenuOpen(false)} />
          </MobileSheet>
          <main
            id="main"
            tabIndex={-1}
            className="flex flex-1 flex-col bg-surface outline-none md:rounded-shell md:border md:border-line md:shadow-panel"
          >
            {children}
          </main>
        </div>
      </div>
    </MeContext.Provider>
  );
}

/** Page heading: a quiet title bar across the top of the content panel, with actions on the right. */
export function PageTitle({ title, subtitle, children }: { title: string; subtitle?: string; children?: React.ReactNode }) {
  return (
    <div className="-mx-5 -mt-6 mb-6 flex min-h-14 flex-wrap items-center gap-x-4 gap-y-1 border-b border-line px-5 py-2.5 md:-mx-8 md:px-8">
      <h1 className="text-md font-medium text-ink">{title}</h1>
      {subtitle && <p className="min-w-0 flex-1 text-sm text-muted">{subtitle}</p>}
      {children && <div className="ml-auto">{children}</div>}
    </div>
  );
}

/** Standard page padding inside the content panel. */
export function Page({ children, className }: { children: React.ReactNode; className?: string }) {
  return <div className={cn("w-full px-5 pb-16 pt-6 md:px-8", className)}>{children}</div>;
}
