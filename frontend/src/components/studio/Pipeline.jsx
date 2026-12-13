import { STEPS } from "@/lib/pipeline";
import { cn } from "@/lib/utils";

export function Pipeline({ done = {}, current = "", onSelect }) {
  return (
    <ol className="m-0 flex gap-2 overflow-auto px-4 pb-2 font-mono text-[11px] text-mute">
      {STEPS.map((step) => (
        <li key={step.id}>
          <button type="button" className={cn(current === step.id && "text-tungsten", done[step.id] && "text-print")} onClick={() => onSelect?.(step.id)}>
            {step.label}
          </button>
        </li>
      ))}
    </ol>
  );
}
