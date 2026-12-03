import { toast } from "sonner"
import { FolderOpen } from "lucide-react"
import { Button } from "@/components/ui/button"
import { openFolder } from "@/lib/api"
import type { Campaign } from "@/lib/types"

function copy(text: string) {
  navigator.clipboard
    .writeText(text)
    .then(() => toast.success("Copied to clipboard"))
    .catch(() => toast.error("Clipboard unavailable"))
}

export function CampaignDrawer({ campaigns }: { campaigns: Campaign[] }) {
  return (
    <div className="flex flex-col gap-6 text-sm">
      {campaigns.map((c) => (
        <section key={c.id} className="border-b border-line pb-5 last:border-0">
          <h3 className="text-base font-semibold text-ink">{c.name}</h3>
          <p className="mt-1 text-xs text-dim">
            {c.status} &middot; {c.mode ?? "mode not recorded"} &middot; production{" "}
            {c.production_allowed ? "allowed" : "disabled"} &middot; {c.local_assets.length} asset files
            {c.asset_inventory_truncated ? " (limited inventory)" : ""} &middot; {c.pending_downloads ?? 0} pending downloads
          </p>

          {!!c.brief && (
            <details className="mt-3 rounded-lg border border-line p-3">
              <summary className="cursor-pointer text-xs font-medium text-ink">Brief / supplied requirements</summary>
              <pre className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap break-words text-xs text-dim">{String(c.brief)}</pre>
            </details>
          )}
          {!!c.rules && (
            <details className="mt-2 rounded-lg border border-line p-3">
              <summary className="cursor-pointer text-xs font-medium text-ink">Rules and prohibited content</summary>
              <pre className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap break-words text-xs text-dim">
                {JSON.stringify(c.rules, null, 2)}
              </pre>
            </details>
          )}
          {!!c.blockers && (
            <details className="mt-2 rounded-lg border border-line p-3">
              <summary className="cursor-pointer text-xs font-medium text-ink">Eligibility and blockers</summary>
              <pre className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap break-words text-xs text-dim">
                {JSON.stringify(c.blockers, null, 2)}
              </pre>
            </details>
          )}

          <div className="mt-3 flex flex-wrap gap-2">
            <Button variant="secondary" size="sm" onClick={() => copy(String(c.brief ?? "Brief not recorded"))}>
              Copy brief
            </Button>
            <Button variant="secondary" size="sm" onClick={() => copy(String(c.campaign_url ?? "Campaign URL not recorded"))}>
              Copy campaign URL
            </Button>
            <Button
              variant="secondary"
              size="sm"
              onClick={async () => {
                const ok = await openFolder(c.id, "campaign")
                toast[ok ? "success" : "error"](ok ? "Opened campaign folder" : "Folder could not be opened")
              }}
            >
              <FolderOpen className="size-3.5" /> Open campaign folder
            </Button>
          </div>
        </section>
      ))}
    </div>
  )
}
