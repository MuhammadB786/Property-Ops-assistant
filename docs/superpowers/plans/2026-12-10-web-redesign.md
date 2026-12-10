# Web redesign (direction C) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Restyle every screen of `web/` in the editorial direction, with a token-based design system, without changing any API call, URL or RLS behaviour.

**Architecture:** Tokens live as CSS variables in `globals.css` (`:root` and `.dark`) and are mapped into Tailwind v4 with `@theme inline`. Small shadcn-style components in `src/components/ui/`. Pure logic (quote picking, version grouping, confidence label) lives in `src/lib/*.ts` with `node --test` unit tests. Pages keep their files and URLs.

**Tech Stack:** Next.js 16.5 static export, React 19, Tailwind 4.3, lucide-react, @fontsource-variable (Newsreader, Inter Tight) through next/font/local.

**Spec:** `docs/superpowers/specs/2026-12-10-web-redesign-design.md` and its review `docs/superpowers/specs/2026-12-10-web-redesign-review.md`.

## Global Constraints
- `output: "export"` and `trailingSlash: true` stay. No new paid services; no backend changes.
- Every existing fetch in `src/lib/api.ts` keeps its path, method, params and body.
- Brand text comes from one constant `BRAND` in `src/lib/brand.ts` (the company name, now "Corbel").
- Motion 150 / 200 / 250 ms, none under `prefers-reduced-motion: reduce`.
- Brass text colour `#7A5A22` (light), `#D2B072` (dark). Input borders `#858D87` or darker.
- `npm run lint`, `npm run build` and `npm test` pass.

## Review Focus
- Search returns hits whose content has no sentence sharing a question word: answer falls back to the first sentence of the top hit (test in Task 2).
- Two documents with the same title in different scopes: version history must not merge them (test in Task 2).
- Backend down / 401 on any screen: error state with Retry; 401 signs out (existing AppShell rule) (screenshot scenario 11).
- Work-order poll fires while a confirm dialog is open: dialog and typed reason survive (poll paused while open).
- Staff login on Upload and Work orders: permission-denied / read-only state, no action buttons (screenshot scenario 08).

---

### Task 1: Design system foundation
**Files:** Modify `web/package.json`, `web/src/app/globals.css`, `web/src/app/layout.tsx`. Create `web/src/lib/brand.ts`, `web/src/lib/cn.ts`, `web/src/lib/theme.ts`, `web/src/components/ui/{button,input,badge,card,skeleton,dialog,state}.tsx`.
**Produces:** `cn(...classes: (string|false|null|undefined)[]): string`; `BRAND = { name, short, tagline }`; `Button({variant: "primary"|"secondary"|"ghost"|"danger", size: "sm"|"md"})`; `Skeleton({className})`; `Dialog({open, onClose, title, children})` on native `<dialog>`; `EmptyState`, `ErrorState({message, onRetry})`, `DeniedState`; theme helpers `getTheme()`, `setTheme("light"|"dark"|"system")`.
- [ ] Install `lucide-react`, `@fontsource-variable/newsreader`, `@fontsource-variable/inter-tight`.
- [ ] Tokens + `@custom-variant dark` + `@theme inline` mapping; reduced-motion rule.
- [ ] `layout.tsx`: next/font/local fonts, inline no-flash theme script, `suppressHydrationWarning`, metadata from BRAND.
- [ ] `npm run build` passes. Commit.

### Task 2: Pure logic with tests
**Files:** Create `web/src/lib/answer.ts`, `web/src/lib/answer.test.ts`, `web/src/lib/versions.ts`, `web/src/lib/versions.test.ts`; add `"test": "node --test src/lib/"` to package.json and a `npm test` step to `.github/workflows` web job.
**Produces:** `pickQuotes(question: string, hits: HitLike[], max = 3): {text: string; source: number}[]` (source = 1-based index into hits); `matchLabel(hits): "strong" | "partial"` (strong when top similarity ≥ 0.88 or all_words_match); `groupVersions(docs: DocLike[]): {current: DocLike; older: DocLike[]}[]` keyed on lower(title) + (property_id ?? "company").
- [ ] Tests: late-fee fixture picks the "8% … $116" sentence citing source 1; no word overlap → first sentence of hit 1; at most one quote per sentence, no duplicates; same title in two properties → two groups; retired v1 lands in `older` of v2.
- [ ] Run `npm test` → fail; implement; pass. Commit.

### Task 3: App shell and sign-in
**Files:** Modify `web/src/components/AppShell.tsx`, `web/src/app/login/page.tsx`.
- [ ] Sidebar (Ask, Documents, Upload for can_upload, Work orders), user menu with role, properties, theme toggle, log out; skip link; `<main id="main" tabIndex={-1}>`; phone top bar + `<dialog>` sheet closing on route change. Loading skeleton and error state with Retry. Auth logic unchanged.
- [ ] Sign-in split screen. Commit.

### Task 4: Ask screen
**Files:** Modify `web/src/app/search/page.tsx`; create `web/src/components/ask/{Answer,Sources}.tsx`.
- [ ] Thread of asked questions; picker; suggestions; skeleton; answer from `pickQuotes`; footnote buttons; sources margin with selected-source detail + `<mark>`; no strong match; error; popup-safe open file. Commit.

### Task 5: Documents and upload
**Files:** Modify `web/src/app/library/page.tsx`, `web/src/app/upload/page.tsx`; create `web/src/components/UploadForm.tsx`, `web/src/lib/upload.ts` (`uploadDocument(form: FormData, onProgress: (pct: number) => void): Promise<UploadResult>` via XHR, same errors as `api()`).
- [ ] Table with badges, version history from `groupVersions`, skeleton rows, empty/error; upload dialog; progress bar; denied state. Commit.

### Task 6: Work orders
**Files:** Modify `web/src/app/approvals/page.tsx`.
- [ ] Urgency edge + badge, cited rule quote, confirm dialog (approve) and reason (reject), poll paused while dialog open or tab hidden, read-only notice, skeleton/empty/error. Commit.

### Task 7: Verify and deliver
- [ ] `npm run lint`, `npm test`, `npm run build`; screenshots via `scripts/screenshots.mjs` (desktop + phone, light + dark); Lighthouse on `out/` for login and search (≥ 90 perf and a11y); `docs/demo-script.md`; PR.
