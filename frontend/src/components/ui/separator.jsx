import * as SeparatorPrimitive from "@radix-ui/react-separator";

import { cn } from "@/lib/utils";

export function Separator({ className, orientation = "horizontal", ...props }) {
  return (
    <SeparatorPrimitive.Root
      decorative
      orientation={orientation}
      className={cn(orientation === "horizontal" ? "h-px w-full bg-rule" : "h-full w-px bg-rule", className)}
      {...props}
    />
  );
}
