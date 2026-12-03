import type { ReactNode } from "react"
import type { LucideIcon } from "lucide-react"
import { cn } from "@/lib/utils"

export function EmptyState({
  icon: Icon,
  title,
  description,
  action,
  tone = "violet",
  className,
}: {
  icon: LucideIcon
  title: string
  description: string
  action?: ReactNode
  tone?: "violet" | "coral" | "amber"
  className?: string
}) {
  const toneClasses = {
    violet: "bg-violet/15 text-violet-light",
    coral: "bg-coral/15 text-coral",
    amber: "bg-amber/15 text-amber",
  }[tone]
  return (
    <div
      className={cn(
        "flex flex-col items-center gap-4 rounded-2xl border border-dashed border-line px-6 py-16 text-center",
        className,
      )}
    >
      <div className={cn("flex size-14 items-center justify-center rounded-2xl", toneClasses)}>
        <Icon className="size-6" />
      </div>
      <div>
        <h2 className="text-xl font-semibold text-ink">{title}</h2>
        <p className="mt-1.5 text-sm text-dim">{description}</p>
      </div>
      {action}
    </div>
  )
}

export const ErrorState = (props: Omit<Parameters<typeof EmptyState>[0], "tone">) => (
  <EmptyState {...props} tone="coral" />
)
