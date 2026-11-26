import { PIPELINE } from "@/lib/pipeline";
import { cn } from "@/lib/utils";

export function Pipeline({ steps }) {
  return (
    <ol className="m-0 flex gap-2.5 px-4 pb-2.5 pt-1.5 font-mono text-[11px] uppercase tracking-wider text-mute">
      {PIPELINE.map((step) => (
        <li key={step} className={cn("flex items-center", steps[step] && "text-print")}>
          <i
            className={cn(
              "mr-1.5 inline-block h-1.5 w-1.5 rounded-full border border-rule",
              steps[step] && "border-scope bg-scope",
            )}
          />
          {step}
        </li>
      ))}
    </ol>
  );
}
