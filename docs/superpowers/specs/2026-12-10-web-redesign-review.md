# Web redesign: review of direction C (before building)

Three reviews of the spec and the C mockup: a frontend developer (Superteam), a design critique and an accessibility review (WCAG 2.1 AA). What changed in the plan because of them:

## Design critique
- First impression: the serif answer and the margin footnotes read as "premium" and put the evidence first. Keep.
- The mockup's "2024 edition was retired" line and "quoted from 2 documents" have no backing field in the API. Dropped the retired line; the document count is worked out from the hits.
- The empty Ask screen was a large blank. It now opens with a short greeting, the property picker and suggested questions grouped by topic.
- The sidebar had no Upload entry. Upload stays in the sidebar for managers and admins, and also opens as a dialog from Documents.
- Brass was used for both decoration and small text. Brass is now for numerals and accents only, at the darker AA-safe value.
- "Open the PDF at page 1" only works for PDFs: the link now says "Open the file" for Word and Markdown, and adds `#page=N` for PDFs.

## Accessibility (contrast checked with the WCAG formula)
| Pair | Ratio | Result |
|---|---|---|
| Ink #1A201D on paper #F2F3EF | 14.9 | pass |
| Muted #5A625D on paper | 5.6 | pass |
| Brass #8C6A2E on paper (mockup) | 4.47 | fail for small text: changed to #7A5A22 (5.7; 5.3 on brass-soft) |
| Sidebar text #C9D3CC on green #1E3A32 | 8.0 | pass |
| Sidebar muted #9FB0A6 on green | 5.4 | pass |
| Dark ink #E7ECE8 on #101714 | 15.2 | pass |
| Dark muted #9AA6A0 on #16201C | 6.6 | pass |
| Dark brass #D2B072 on #16201C | 8.1 | pass |
| Input border #858D87 on surface | 3.3 | pass (1.4.11) |
- Footnotes are real buttons with an accessible name ("Source 1: Rent and late fee policy, Late fees"), at least 24 px, with a visible focus ring. Selecting one updates a polite live region; the highlighted sentence uses `<mark>`.
- Dialogs and the mobile menu use native `<dialog>` with `showModal()` (focus trap, Escape, inert background), return focus to the opener, and close on route change.
- Skip link to `<main>`; tabs follow the ARIA tabs pattern with arrow keys; skeletons sit under `aria-busy`; upload progress uses `<progress>` with a label; reject reason is `required` with a described error.
- All motion (150 to 250 ms) is off under prefers-reduced-motion.

## Frontend developer
- Use the backend's `strong` for match / no strong match. The "Strong" vs "Partial" label is display only, from the best similarity.
- Open document links in a window opened on click (then set its address), so Safari doesn't block the popup.
- The XHR upload helper keeps everything `api()` does: Bearer token, `detail` error text, the "can't reach the backend" message, no hand-set Content-Type.
- Work-order polling pauses while a confirm dialog is open or the tab is hidden, so a typed reject reason is never lost.
- Theme: inline script in `<head>` with `suppressHydrationWarning`, following Next 16's own guide; tokens in `:root` and `.dark`, mapped with `@theme inline`; `@custom-variant dark`.
- Fonts via `next/font/local` from the fontsource woff2 files (latin only, preloaded, metric fallback) for LCP and CLS.
- Named lucide imports; upload code loaded only when opened.
- Older versions grouped on the client by title plus scope.
