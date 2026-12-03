import { Sparkle, TerminalSquare, type LucideIcon } from "lucide-react"
import { cn } from "@/lib/utils"

/**
 * No verified, locally-licensed Codex/OpenAI or Claude/Anthropic logo asset is available in this
 * project, and fetching one from the web mid-session isn't something to do for a trademarked mark
 * without the owner sourcing it. These are deliberately distinct placeholder glyphs (shape + color),
 * not a recreation of either company's logo — swap for a licensed SVG asset when the owner has one.
 */
const PROVIDERS: Record<string, { icon: LucideIcon; className: string; label: string }> = {
  codex: { icon: TerminalSquare, className: "bg-blue/15 text-blue", label: "Codex" },
  claude: { icon: Sparkle, className: "bg-[#d97757]/15 text-[#d97757]", label: "Claude" },
}

export function ProviderIcon({ agent, className }: { agent: string; className?: string }) {
  const p = PROVIDERS[agent]
  if (!p) return null
  const Icon = p.icon
  return (
    <span className={cn("flex size-5 shrink-0 items-center justify-center rounded-md", p.className, className)}>
      <Icon className="size-3" />
    </span>
  )
}
