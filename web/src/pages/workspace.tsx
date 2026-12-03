import { useEffect, useMemo, useState, type KeyboardEvent } from "react"
import { toast } from "sonner"
import { Paperclip, Search, ClipboardList, Sparkles, History } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { TaskProgress } from "@/components/task-progress"
import { ProductionCanvas } from "@/components/production-canvas"
import { ProviderIcon } from "@/components/provider-icon"
import type { AccountStatus, CommandCenter } from "@/lib/types"

const AGENTS = [
  { id: "codex", label: "Codex" },
  { id: "claude", label: "Claude - manual" },
]

const QUICK_ACTIONS = [
  { label: "Analyse campaign", prompt: "Analyse this campaign brief and list its requirements: ", color: "text-blue" },
  { label: "Find clips", prompt: "Find strong moments in the authorized footage for this campaign. ", color: "text-cyan" },
  { label: "Review clips", prompt: "Review the attached exact clip and give timestamped feedback. ", color: "text-amber" },
]

export function Workspace({
  center,
  accounts,
  onOpenCampaigns,
}: {
  center: CommandCenter | null
  accounts: AccountStatus[] | null
  onOpenCampaigns: () => void
}) {
  const [draft, setDraft] = useState("")
  const [campaign, setCampaign] = useState("")
  const [agent, setAgent] = useState("codex")

  useEffect(() => {
    if (!campaign && center?.campaigns.length) {
      setCampaign(center.campaigns.find((c) => c.status === "ACTIVE")?.id ?? center.campaigns[0].id)
    }
  }, [center, campaign])

  const runningJob = useMemo(() => center?.jobs.find((j) => j.state === "running"), [center])

  const prompt = () =>
    `Project: ${center?.settings.root ?? "workspace"}\nCampaign: ${campaign}\nAgent: ${agent}\nRead AGENTS.md and the current checkpoint. Preserve campaign authorization and exact-file approval gates. No publishing, spending or unrelated process interruption.\n\n${draft}`

  async function copy(text: string) {
    try {
      await navigator.clipboard.writeText(text)
      toast.success("Copied to clipboard")
    } catch {
      toast.error("Clipboard unavailable")
    }
  }

  function startAttempt() {
    toast.info("Direct execution isn't connected yet — copy the prompt and continue in your native agent.")
  }

  function handleComposerKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault()
      startAttempt()
    }
  }

  const codex = accounts?.find((a) => a.agent === "codex")
  const claude = accounts?.find((a) => a.agent === "claude")

  return (
    <div className="mx-auto max-w-3xl px-6 pb-20 pt-20">
      <div className="mb-8 text-center">
        <span className="text-[11px] font-semibold uppercase tracking-[0.2em] text-violet-light">
          Your next great clip
        </span>
        <h1 className="mt-3 text-4xl font-semibold tracking-tight text-ink">What will you create?</h1>
        <p className="mt-2 text-sm text-dim">Drop in a campaign link. Bring an idea. Make it yours.</p>
      </div>

      <div className="rounded-2xl border border-line bg-panel shadow-lg transition-[box-shadow,border-color] duration-200 focus-within:border-violet/60 focus-within:shadow-[0_0_0_4px_rgba(121,87,232,0.12),0_12px_30px_rgba(0,0,0,0.25)]">
        <textarea
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={handleComposerKeyDown}
          maxLength={16000}
          rows={5}
          aria-label="Your prompt or campaign URL"
          placeholder="Paste a brief, a campaign link, or tell us what you have in mind..."
          className="w-full resize-y bg-transparent px-6 py-6 text-base text-ink outline-none placeholder:text-dim/80"
        />
        <div className="flex flex-wrap items-center justify-between gap-3 px-4 pb-4">
          <div className="flex min-w-0 flex-wrap items-center gap-2">
            <Select value={campaign} onValueChange={setCampaign}>
              <SelectTrigger className="max-w-[220px]">
                <SelectValue placeholder="Campaign" />
              </SelectTrigger>
              <SelectContent>
                {center?.campaigns.map((c) => (
                  <SelectItem key={c.id} value={c.id}>
                    {c.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Select value={agent} onValueChange={setAgent}>
              <SelectTrigger className="w-44">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {AGENTS.map((a) => (
                  <SelectItem key={a.id} value={a.id}>
                    <span className="flex items-center gap-2">
                      <ProviderIcon agent={a.id} />
                      {a.label}
                    </span>
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Tooltip>
              <TooltipTrigger asChild>
                <Button variant="ghost" size="icon" disabled aria-label="Attach a file">
                  <Paperclip className="size-4" />
                </Button>
              </TooltipTrigger>
              <TooltipContent>File attachments need a backend endpoint — not available yet</TooltipContent>
            </Tooltip>
          </div>
          <Tooltip>
            <TooltipTrigger asChild>
              <Button variant="primary" disabled onClick={startAttempt}>
                Start task
              </Button>
            </TooltipTrigger>
            <TooltipContent>Agent execution is not connected yet</TooltipContent>
          </Tooltip>
        </div>
      </div>

      <div className="mt-5 flex flex-wrap justify-center gap-2">
        {QUICK_ACTIONS.map((q) => (
          <Button
            key={q.label}
            variant="pill"
            size="sm"
            className={q.color}
            onClick={() => setDraft((d) => q.prompt + d)}
          >
            {q.label === "Analyse campaign" && <Search className="size-3.5" />}
            {q.label === "Find clips" && <Sparkles className="size-3.5" />}
            {q.label === "Review clips" && <ClipboardList className="size-3.5" />}
            {q.label}
          </Button>
        ))}
      </div>

      <div className="mt-7 flex flex-col items-center gap-3 text-center text-xs text-dim">
        <p>
          Direct execution is coming. Continue in your native agent.{" "}
          <button onClick={() => copy(prompt())} className="font-medium text-violet-light hover:underline">
            Copy prompt
          </button>
        </p>
        <div className="flex gap-5">
          {[
            { id: "codex", status: codex },
            { id: "claude", status: claude },
          ].map(({ id, status }) => (
            <span key={id} className={`flex items-center gap-1.5 ${status?.status === "connected" ? "text-emerald" : ""}`}>
              <ProviderIcon agent={id} className="size-4" />
              <span className="capitalize">{id}</span> &middot; {status?.status ?? (accounts === null ? "checking" : "unknown")}
              {status?.status === "connected" && <span className="size-1.5 rounded-full bg-emerald" />}
            </span>
          ))}
        </div>
      </div>

      {runningJob && (
        <>
          <TaskProgress job={runningJob} />
          {runningJob.run && <ProductionCanvas runId={runningJob.run} />}
        </>
      )}

      {!!center?.jobs.length && (
        <div className="mt-10 border-t border-line pt-6">
          <h3 className="mb-3 flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-dim">
            <History className="size-3.5" /> Recent activity
          </h3>
          <ul className="flex flex-col gap-2">
            {center.jobs.slice(0, 4).map((j, i) => (
              <li key={i} className="flex items-center justify-between rounded-lg border border-line px-3 py-2 text-xs">
                <span className="text-ink">{j.operation ?? j.run ?? "Task"}</span>
                <span className="text-dim">{j.state}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="mt-10 flex justify-center gap-5 border-t border-line pt-5 text-xs text-dim">
        <button onClick={onOpenCampaigns} className="hover:text-ink">
          Campaign details
        </button>
        <button
          onClick={() => copy(prompt() + "\n\n" + (center?.checkpoint ?? ""))}
          className="hover:text-ink"
        >
          Copy continuation
        </button>
      </div>
    </div>
  )
}
