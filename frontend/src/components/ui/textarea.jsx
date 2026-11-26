import { cn } from "@/lib/utils";

export function Textarea({ className, ...props }) {
  return (
    <textarea
      className={cn(
        "min-h-20 w-full resize-y border border-rule bg-stage px-2.5 py-2 text-sm text-print placeholder:text-mute focus-visible:outline-none focus-visible:border-tungsten disabled:opacity-45",
        className,
      )}
      {...props}
    />
  );
}
