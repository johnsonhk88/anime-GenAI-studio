import { Slot } from "@radix-ui/react-slot";
import { cva } from "class-variance-authority";

import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded-sm border px-2.5 py-1.5 font-mono text-xs tracking-wide transition-colors disabled:pointer-events-none disabled:opacity-45",
  {
    variants: {
      variant: {
        default: "border-rule bg-transparent text-print hover:border-tungsten hover:text-tungsten",
        primary: "border-tungsten bg-tungsten text-ink hover:bg-tungsten/90",
        ghost: "border-transparent hover:border-rule",
        active: "border-tungsten text-tungsten",
      },
      width: {
        auto: "",
        full: "w-full",
      },
    },
    defaultVariants: {
      variant: "default",
      width: "auto",
    },
  },
);

export function Button({ className, variant, width, asChild = false, ...props }) {
  const Comp = asChild ? Slot : "button";
  return <Comp className={cn(buttonVariants({ variant, width, className }))} {...props} />;
}
