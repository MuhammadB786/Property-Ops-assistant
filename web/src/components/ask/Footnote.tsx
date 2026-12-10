import { cn } from "@/lib/cn";

/** The numbered citation after a quoted sentence. A real button: it shows that source's page. */
export function Footnote({ n, label, selected, controls, onSelect }: { n: number; label: string; selected: boolean; controls: string; onSelect: () => void }) {
  return (
    <button
      type="button"
      onClick={onSelect}
      aria-label={label}
      aria-controls={controls}
      aria-expanded={selected}
      className={cn(
        "tnum relative -top-px mx-0.5 inline-flex h-[1.125rem] min-w-[1.125rem] items-center justify-center rounded-[5px] px-1 align-middle font-sans text-[0.6875rem] font-medium leading-none",
        "before:absolute before:-inset-1.5 before:content-['']",
        selected ? "bg-brass text-raised" : "bg-brass-soft text-brass hover:bg-brass hover:text-raised",
      )}
    >
      {n}
    </button>
  );
}
