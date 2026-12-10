import type { Hit } from "@/lib/api";

/** "Rent and late fee policy > Late fees" -> the section part, "Late fees". */
export function sectionName(hit: Hit): string {
  const parts = hit.section_path.split(" > ");
  return parts.length > 1 ? parts.slice(1).join(" › ") : parts[0];
}

/** First page number from "p. 3" or "pp. 3-4", for opening a PDF there. */
export function firstPage(hit: Hit): number | null {
  const m = hit.pages.match(/\d+/);
  return m ? Number(m[0]) : null;
}

export function sourceLabel(n: number, hit: Hit): string {
  return `Source ${n}: ${hit.document_title}, ${sectionName(hit)}`;
}

export function reduceMotion(): boolean {
  return typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}
