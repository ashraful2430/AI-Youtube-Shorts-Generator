import { useState } from "react"
import { CheckCircle2, ChevronDown, CircleDashed } from "lucide-react"
import { Progress } from "@/components/ui/progress"
import type { Job } from "@/lib/types"

/** Renders only what real job.events/progress actually report — never a fake timer or percentage. */
export function TaskProgress({ job }: { job: Job }) {
  const [showDetails, setShowDetails] = useState(false)
  const [showDone, setShowDone] = useState(false)
  const events = job.events ?? []
  const last = events.at(-1)
  const done = [...new Set(events.slice(0, -1).map((e) => e.stage).filter((s) => s && s !== last?.stage))]
  const p = job.progress
  const pct = p && Number.isFinite(p.current) && Number.isFinite(p.total) && p.total > 0
    ? Math.round((Math.min(p.current, p.total) / p.total) * 100)
    : null

  return (
    <section className="mt-9 rounded-2xl border border-line/80 bg-panel p-6">
      <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-blue">
        <CircleDashed className="size-3.5 animate-spin" style={{ animationDuration: "2.2s" }} />
        In progress
      </div>
      <h2 className="mt-2 text-lg font-semibold text-ink">{job.operation ?? "Working on your clips"}</h2>
      <p className="mt-1 text-sm text-dim">{last?.stage ?? "Working"}</p>
      <div className="mt-3 flex items-center gap-3">
        <Progress value={pct} className="flex-1" />
        {pct != null && <span className="w-10 text-right text-xs font-medium text-violet-light">{pct}%</span>}
      </div>
      {last?.detail && <p className="mt-2 text-xs text-dim">{last.detail}</p>}

      {done.length > 0 && (
        <button
          type="button"
          onClick={() => setShowDone((v) => !v)}
          className="mt-4 flex w-full items-center gap-1.5 text-xs font-medium text-dim hover:text-ink"
        >
          <ChevronDown className={`size-3.5 transition-transform duration-150 ${showDone ? "rotate-180" : ""}`} />
          Completed stages ({done.length})
        </button>
      )}
      {showDone && (
        <ul className="mt-2 flex flex-col gap-1.5 pl-5">
          {done.map((stage) => (
            <li key={stage} className="flex items-center gap-2 text-xs text-dim">
              <CheckCircle2 className="size-3.5 text-emerald" /> {stage}
            </li>
          ))}
        </ul>
      )}

      {events.length > 0 && (
        <button
          type="button"
          onClick={() => setShowDetails((v) => !v)}
          className="mt-2 flex w-full items-center gap-1.5 text-xs font-medium text-dim hover:text-ink"
        >
          <ChevronDown className={`size-3.5 transition-transform duration-150 ${showDetails ? "rotate-180" : ""}`} />
          View details
        </button>
      )}
      {showDetails && (
        <pre className="mt-2 max-h-56 overflow-auto rounded-lg bg-panel-raised p-3 text-[11px] leading-relaxed text-dim">
          {events.map((e) => `${new Date(e.at * 1000).toLocaleTimeString()}  ${e.stage}${e.detail ? "  " + e.detail : ""}`).join("\n")}
        </pre>
      )}
      {job.output && <p className="mt-3 text-xs text-dim">Output: {job.output}</p>}
      <p className="mt-4 text-xs text-dim">Stop control is not available for this task.</p>
    </section>
  )
}
