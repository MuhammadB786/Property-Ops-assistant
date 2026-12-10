# Web app redesign: editorial direction (design)

## Why
Mustafa is showing the web app to Fuze Real Estate's CEO. It has to look like a premium, finished product. The redesign is visual and UX only: every feature, API call and Supabase RLS behaviour stays exactly as it is.

## Goals
- A premium look that feels like real estate, not a generic dashboard.
- Citations are the centrepiece: every answer sentence points to a numbered source, and the source opens at that section.
- Polished empty, loading (skeleton), error and permission-denied states on every screen.
- Light and dark mode, WCAG AA contrast, keyboard navigation with visible focus, motion of 150 to 250 ms that respects prefers-reduced-motion.
- Lighthouse 90+ for performance and accessibility on the static build.
- Responsive down to phone width (390 px).

## Non-goals and anti-goals
- No backend changes, no new endpoints, no new paid services. `output: 'export'` stays, so Vercel static hosting works.
- No AI-written answers in the web app (no Claude API credit). The answer is made of exact sentences quoted from the search hits. It must never look as though it says more than the documents say.
- URLs stay the same (`/search/`, `/library/`, `/upload/`, `/approvals/`, `/login/`) so links and the README keep working; only labels change.

## Approaches considered
- A, calm enterprise: white, quiet blue, fixed sources panel. Safe but generic.
- B, modern proptech: navy sidebar, cobalt, slide-over drawer. Energetic but the most templated.
- **C, editorial luxury (chosen by Mustafa, 2026-12-10)**: estate green and brass, serif answers, sources set as footnotes in a right-hand margin.

## Design system
- Colour tokens as CSS variables, mapped into Tailwind v4 `@theme`. Light: paper `#F2F3EF`, surface `#FBFBF9`, ink `#1A201D`, muted `#5A625D`, line `#DCDFD8`, estate green `#1E3A32`, brass `#7A5A22` (AA-safe on paper and brass-soft; see the review), brass-soft `#F1E9D8`. Status colours: emergency red, urgent amber, routine slate, success green, each with a soft background and a text colour that passes AA. Dark: deep green-black surfaces (`#101714`, `#16201C`), ink `#E7ECE8`, brass `#D2B072`. Dark mode follows the system setting, and a toggle in the user menu stores the choice in localStorage (an inline script in the layout sets the class before paint, to avoid a flash).
- Type: Newsreader (serif, for page titles, the question and answer text, and footnote numerals) and Inter Tight (sans, for UI). Self-hosted from `@fontsource-variable` woff2 files through `next/font/local` (free, preloaded, works offline and in a static export). Scale: 12, 13, 14 (base), 16, 19 (answer), 24, 34.
- Spacing on a 4 px grid; radius 6 (controls), 10 (panels), 999 (pills); two shadows (raised, overlay); motion tokens 150 / 200 / 250 ms with one easing curve, all disabled under prefers-reduced-motion.
- Components in `src/components/ui/` in the shadcn/ui style (plain React plus Tailwind, `cn()` helper, variants), no new UI runtime: Button, Input, Select, Badge, Card, Skeleton, Dialog (native `<dialog>`), Tabs, Toast, EmptyState, ErrorState. Icons from `lucide-react`.

## Screens
- **Sign-in**: split screen; left is estate-green with the Fuze wordmark in Newsreader and the value line "Every answer, with the page it came from."; right is the form. Config-missing warning kept.
- **App shell**: estate-green sidebar (Ask, Documents, Work orders with a pending count), user menu at the bottom (name, role, properties, theme toggle, log out). Under 768 px: a top bar with a menu button that opens the sidebar as a sheet. A skip-to-content link.
- **Ask** (`/search/`): property picker in the header ("Answering for ..."). Empty state shows suggested questions. After asking: the question in serif italic; a confidence line (Strong match when the best similarity is at least 0.88 or all words match, otherwise Partial match); the answer as up to 3 quoted sentences picked from the top hits (sentences that share the most question words), each with a numbered footnote; and a Sources margin listing every hit as a footnote. Clicking a footnote number selects that source, scrolls the margin to it and shows its full section text with the quoted sentence highlighted, plus "Open the file". On phones the sources sit below the answer. "No strong match" state explains what that means. Loading uses skeleton lines. Previous questions in the session stay above, as a simple thread.
- **Documents** (`/library/`): search box, scope filter, "Show old versions" toggle; table with type, scope badge (Company-wide or the property), who can read it (role badge), effective date, status. Rows with older versions show a "v2 · history" control that expands the older versions (from the existing `include_old` call). "Upload" opens the upload form in a dialog for managers and admins. Skeleton rows while loading; empty and error states.
- **Upload** (`/upload/` and the dialog): drag and drop zone with a hover state; on submit a progress bar driven by XMLHttpRequest upload progress, then a "Reading and indexing" stage until the response arrives (same endpoint and form fields). Outcome cards for added, duplicate and needs OCR. Staff see a permission-denied state.
- **Work orders** (`/approvals/`): tabs with counts; cards with a coloured urgency edge and badge, unit, tenant and contact, "respond by" time, and the cited emergency rule shown as a footnote-style quote with its source id. Approve and reject open a confirmation dialog; reject requires a reason (as today). Staff see a read-only notice. 30 second refresh kept.

## States everywhere
Loading skeletons, empty states with a next action, error states with the API's message and a Retry button, permission-denied states (staff on upload and approve).

## Left to the builder
Exact sentence-picking heuristic, component internals, and copy details, within the rules above.
