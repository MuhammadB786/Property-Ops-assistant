import { cn } from "@/lib/cn";

/** The numbered citation after a quoted sentence. A real button: it opens the source. */
export function Footnote({ n, label, selected, controls, onSelect }: { n: number; label: string; selected: boolean; controls: string; onSelect: () => void }) {
  return (
    <button
      type="button"
      onClick={onSelect}
      aria-label={label}
      aria-controls={controls}
      aria-expanded={selected}
      className={cn(
        "relative -top-[0.45em] ml-0.5 inline-flex h-5 min-w-5 items-center justify-center rounded px-1 align-baseline font-sans text-[0.6875rem] font-bold leading-none text-brass transition-colors duration-150",
        "before:absolute before:-inset-1 before:content-['']",
        selected ? "bg-brass text-paper" : "bg-brass-soft hover:bg-brass hover:text-paper",
      )}
    >
      {n}
    </button>
  );
}
