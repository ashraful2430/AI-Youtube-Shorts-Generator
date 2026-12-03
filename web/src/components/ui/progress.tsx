import * as React from "react"
import * as ProgressPrimitive from "@radix-ui/react-progress"
import { cn } from "@/lib/utils"

/** value=null renders an indeterminate sweep — never fabricate a percentage. */
export const Progress = React.forwardRef<
  React.ComponentRef<typeof ProgressPrimitive.Root>,
  React.ComponentPropsWithoutRef<typeof ProgressPrimitive.Root> & { value: number | null }
>(({ className, value, ...props }, ref) => (
  <ProgressPrimitive.Root
    ref={ref}
    value={value ?? undefined}
    className={cn("relative h-1.5 w-full overflow-hidden rounded-full bg-panel-raised", className)}
    {...props}
  >
    {value == null ? (
      <div className="absolute inset-y-0 left-0 w-1/3 animate-[indeterminate_1.1s_ease-in-out_infinite] rounded-full bg-violet" />
    ) : (
      <ProgressPrimitive.Indicator
        className="h-full rounded-full bg-violet transition-transform duration-300 ease-out"
        style={{ transform: `translateX(-${100 - Math.min(100, Math.max(0, value))}%)` }}
      />
    )}
  </ProgressPrimitive.Root>
))
