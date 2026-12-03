import { useEffect, useState } from "react"
import { Image as ImageIcon, Scan, Scissors, Trophy } from "lucide-react"
import { fetchStudio } from "@/lib/api"
import type { StudioRun } from "@/lib/types"

function hms(s?: number) {
  if (!Number.isFinite(s)) return null
  const n = Math.round(s!)
  return new Date(n * 1000).toISOString().slice(11, 19)
}

/**
 * Real evidence only: run.counts is computed straight from the filesystem (glob counts,
 * candidates.json length — see studio.py's snapshot()), not agent-reported. frames/candidates/
 * versions are real files that exist on disk right now. Nothing here is a fixture or an estimate —
 * if a run has no data yet, each section just doesn't render rather than showing a placeholder.
 */
export function ProductionCanvas({ runId }: { runId: string }) {
  const [run, setRun] = useState<StudioRun | null>(null)

  useEffect(() => {
    let stopped = false
    fetchStudio(runId)
      .then((s) => {
        if (!stopped) setRun(s.run ?? null)
      })
      .catch(() => {})
    const interval = setInterval(() => {
      if (!document.hidden) {
        fetchStudio(runId)
          .then((s) => !stopped && setRun(s.run ?? null))
          .catch(() => {})
      }
    }, 5000)
    return () => {
      stopped = true
      clearInterval(interval)
    }
  }, [runId])

  if (!run) return null
  const counts = run.counts
  const frames = (run.frames ?? []).slice(0, 10)
  const candidates = run.candidates ?? []
  const duration = hms(run.source_duration)

  const hasAnything = (counts && (counts.chunks || counts.windows || counts.candidates)) || frames.length || candidates.length
  if (!hasAnything) return null

  return (
    <div className="mt-6 rounded-xl border border-line/70 bg-panel/60 p-4">
      <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-dim">
        {run.title && <span className="font-medium text-ink">{run.title}</span>}
        {duration && <span>Source length {duration}</span>}
        {!!counts && (
          <>
            <span className="flex items-center gap-1">
              <Scan className="size-3.5 text-blue" /> {counts.chunks} segments analysed
            </span>
            <span className="flex items-center gap-1">
              <Scissors className="size-3.5 text-cyan" /> {counts.windows} windows scanned
            </span>
            <span className="flex items-center gap-1">
              <Trophy className="size-3.5 text-amber" /> {counts.candidates} candidates found
            </span>
          </>
        )}
      </div>

      {frames.length > 0 && (
        <div className="mt-3 flex gap-2 overflow-x-auto pb-1">
          {frames.map((f) => (
            <img
              key={f.url}
              src={f.url}
              alt=""
              loading="lazy"
              className="h-16 w-28 shrink-0 rounded-md border border-line object-cover"
            />
          ))}
        </div>
      )}
      {frames.length === 0 && (
        <p className="mt-3 flex items-center gap-1.5 text-xs text-dim">
          <ImageIcon className="size-3.5" /> No key frames saved for this run yet.
        </p>
      )}

      {candidates.length > 0 && (
        <ul className="mt-3 flex flex-col gap-1.5">
          {candidates.slice(0, 6).map((c) => (
            <li key={c.id} className="flex items-center justify-between gap-3 rounded-lg border border-line/70 px-3 py-1.5 text-xs">
              <span className="truncate text-ink">{c.title ?? c.id}</span>
              <span className="shrink-0 text-dim">
                {c.start_hms && c.end_hms ? `${c.start_hms}–${c.end_hms} · ` : ""}
                {c.overall != null ? `${c.overall}/10 · ` : ""}
                {c.status ?? "candidate"}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
