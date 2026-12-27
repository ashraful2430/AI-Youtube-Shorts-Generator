import { useState, type ReactNode } from "react"
import { toast } from "sonner"
import { ChevronDown } from "lucide-react"
import { Button } from "@/components/ui/button"
import { ProviderIcon } from "@/components/provider-icon"
import type { AccountStatus, CommandCenter } from "@/lib/types"

function gib(bytes?: number) {
  return bytes == null ? "Unavailable" : (bytes / 1073741824).toFixed(2) + " GiB"
}

async function copy(text: string) {
  try {
    await navigator.clipboard.writeText(text)
    toast.success("Copied to clipboard")
  } catch {
    toast.error("Clipboard unavailable")
  }
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section>
      <h3 className="mb-3 text-xs font-semibold uppercase tracking-wide text-dim">{title}</h3>
      {children}
    </section>
  )
}

export function SettingsPanel({
  center,
  accounts,
  onOpenCampaigns,
  onOpenAnalytics,
  onOpenLibrary,
}: {
  center: CommandCenter | null
  accounts: AccountStatus[] | null
  onOpenCampaigns: () => void
  onOpenAnalytics: () => void
  onOpenLibrary: () => void
}) {
  const [advancedOpen, setAdvancedOpen] = useState(false)
  if (!center) return <p className="text-sm text-dim">Loading...</p>

  return (
    <div className="flex flex-col gap-7 text-sm">
      <Section title="AI connections">
        <ul className="flex flex-col gap-2">
          {["codex", "claude"].map((id) => {
            const a = accounts?.find((x) => x.agent === id)
            const connected = a?.status === "connected"
            return (
              <li key={id} className="flex items-center gap-3 rounded-lg border border-line p-3">
                <ProviderIcon agent={id} className="size-7 rounded-lg" />
                <div className="min-w-0 flex-1">
                  <div className="font-medium capitalize text-ink">{id}</div>
                  <div className="text-xs text-dim">
                    {a?.version ? `v${a.version} · ` : ""}
                    {a?.detail ?? (connected ? "Connected" : a?.status ?? (accounts === null ? "Checking..." : "Unknown"))}
                  </div>
                </div>
                <span className={`size-2 rounded-full ${connected ? "bg-emerald" : "bg-line"}`} />
              </li>
            )
          })}
        </ul>
      </Section>

      <Section title="Campaign preferences">
        <ul className="flex flex-col gap-2">
          {center.campaigns.map((c) => (
            <li key={c.id} className="rounded-lg border border-line p-3">
              <div className="font-medium text-ink">{c.name}</div>
              <div className="text-xs text-dim">
                {c.status} &middot; {c.mode ?? "mode not recorded"} &middot; production{" "}
                {c.production_allowed ? "allowed" : "disabled"}
              </div>
            </li>
          ))}
        </ul>
        <div className="mt-3 flex flex-wrap gap-2">
          <Button variant="secondary" size="sm" onClick={onOpenCampaigns}>
            Campaign details
          </Button>
          <Button variant="secondary" size="sm" onClick={onOpenAnalytics}>
            Analytics &amp; earnings
          </Button>
        </div>
      </Section>

      <Section title="Editing defaults">
        <p className="rounded-lg border border-dashed border-line p-3 text-xs text-dim">
          Caption, audio, framing and effect defaults aren't connected to a backend yet — nothing to configure here
          until the editor's controls themselves do something. See the editor's tabs for current status.
        </p>
      </Section>

      <Section title="Asset library">
        <p className="mb-3 text-xs text-dim">
          Browse collected reaction images, overlays, clips and sound effects. Research-only assets are clearly
          marked and excluded from production by license, not by this panel.
        </p>
        <Button variant="secondary" size="sm" onClick={onOpenLibrary}>
          Browse asset library
        </Button>
      </Section>

      <section>
        <button
          type="button"
          onClick={() => setAdvancedOpen((v) => !v)}
          className="flex w-full items-center justify-between text-xs font-semibold uppercase tracking-wide text-dim hover:text-ink"
        >
          Advanced system information
          <ChevronDown className={`size-3.5 transition-transform duration-150 ${advancedOpen ? "rotate-180" : ""}`} />
        </button>
        {advancedOpen && (
          <dl className="mt-3 divide-y divide-line">
            {Object.entries(center.settings).map(([k, v]) => (
              <div key={k} className="flex justify-between gap-4 py-2">
                <dt className="text-dim">{k.replaceAll("_", " ")}</dt>
                <dd className="text-right text-ink">{String(v)}</dd>
              </div>
            ))}
            <div className="flex justify-between gap-4 py-2">
              <dt className="text-dim">Server</dt>
              <dd className="text-ink">{location.origin}</dd>
            </div>
            <div className="flex justify-between gap-4 py-2">
              <dt className="text-dim">Memory available</dt>
              <dd className="text-ink">{gib(center.system.ram_free)}</dd>
            </div>
            {!!center.checkpoint && (
              <div className="flex justify-between gap-4 py-2">
                <dt className="text-dim">Continuation checkpoint</dt>
                <dd>
                  <Button variant="secondary" size="sm" onClick={() => copy(center.checkpoint!)}>
                    Copy
                  </Button>
                </dd>
              </div>
            )}
          </dl>
        )}
      </section>

      <p className="text-xs text-dim">
        Settings are read-only here. No credentials are displayed, and existing approval/publishing policy cannot be
        changed from this panel.
      </p>
    </div>
  )
}
