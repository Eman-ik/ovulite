import * as React from "react";
import { cn } from "@/lib/utils";

const Badge = React.forwardRef<
  HTMLSpanElement,
  React.HTMLAttributes<HTMLSpanElement> & {
    variant?: "default" | "secondary" | "destructive" | "outline" | "success";
  }
>(({ className, variant = "default", ...props }, ref) => {
  return (
    <span
      ref={ref}
      className={cn(
        "inline-flex items-center rounded-md border px-2.5 py-0.5 text-xs font-semibold transition-colors focus:outline-none focus:ring-2 focus:ring-ring focus:ring-offset-2",
        {
          // Text on a primary tint is foreground, not primary: primary on its own 25% tint is 4.37:1, under AA for
          // 12px text. No hover tint: a badge is a label, not a control, and a hover background would also apply
          // under callers that set their own (bg-primary text-white would fade to a pale tint under white text).
          "border-transparent bg-primary/25 text-foreground shadow":
            variant === "default",
          "border-transparent bg-secondary/70 text-secondary-foreground hover:bg-secondary":
            variant === "secondary",
          "border-transparent bg-destructive text-destructive-foreground shadow hover:bg-destructive/80":
            variant === "destructive",
          "border-[var(--border)] bg-[var(--card)] text-foreground": variant === "outline",
          "border-transparent bg-primary/25 text-foreground":
            variant === "success",
        },
        className
      )}
      {...props}
    />
  );
});
Badge.displayName = "Badge";

export { Badge };
