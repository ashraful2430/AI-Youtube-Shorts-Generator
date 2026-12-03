import type { Campaign } from "@/lib/types"

export function AnalyticsDrawer({ campaigns }: { campaigns: Campaign[] }) {
  const withAnalytics = campaigns.flatMap((c) => c.clips.filter((k) => k.analytics).map((k) => ({ c, k })))
  return (
    <div className="flex flex-col gap-5 text-sm">
      <p className="text-xs text-dim">
        Imported evidence only. Missing metrics are unknown; no projected or confirmed earnings are inferred from view
        counts.
      </p>
      {withAnalytics.length === 0 ? (
        <p className="text-sm text-dim">No imported analytics recorded for current campaign clips.</p>
      ) : (
        withAnalytics.map(({ c, k }) => (
          <details key={k.id} className="rounded-lg border border-line p-3">
            <summary className="cursor-pointer text-xs font-medium text-ink">
              {c.name} / {k.title ?? k.id}
            </summary>
            <pre className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap break-words text-xs text-dim">
              {JSON.stringify(k.analytics, null, 2)}
            </pre>
          </details>
        ))
      )}
      <section>
        <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-dim">Earnings provenance</h3>
        <dl className="divide-y divide-line">
          {campaigns.map((c) => (
            <div key={c.id} className="flex justify-between gap-4 py-2">
              <dt className="text-dim">{c.name} &mdash; payout terms</dt>
              <dd className="text-right text-ink">{c.payout ? JSON.stringify(c.payout) : "Not recorded"}</dd>
            </div>
          ))}
          <div className="flex justify-between gap-4 py-2">
            <dt className="text-dim">Estimated / approved / paid / withdrawable</dt>
            <dd className="text-ink">Not recorded</dd>
          </div>
        </dl>
      </section>
    </div>
  )
}
