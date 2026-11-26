import { cva } from "class-variance-authority";

import { cn } from "@/lib/utils";

const badgeVariants = cva("inline-flex items-center border px-1.5 py-0.5 font-mono text-[10px] tracking-wide", {
  variants: {
    variant: {
      default: "border-rule text-mute",
      running: "border-scope text-scope",
      done: "border-rule text-ok",
      failed: "border-danger text-danger",
      queued: "border-rule text-mute",
    },
  },
  defaultVariants: { variant: "default" },
});

export function Badge({ className, variant, ...props }) {
  return <span className={cn(badgeVariants({ variant, className }))} {...props} />;
}
