import { useEffect, useMemo, useRef, useState } from "react"
import { Search, Lock, Image as ImageIcon, Film, Sticker, Music2, Mic2, Clapperboard, Grid2x2, List } from "lucide-react"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { EmptyState } from "@/components/ui/empty-state"
import { Dialog, DialogContent } from "@/components/ui/dialog"
import { fetchMemeLibrary, memeAssetUrl } from "@/lib/api"
import type { MemeAsset, MemeLicenseStatus } from "@/lib/types"

const STATUS_LABEL: Record<MemeLicenseStatus, string> = {
  COMMERCIAL_APPROVED: "Approved",
  ATTRIBUTION_REQUIRED: "Attribution required",
  RESEARCH_ONLY: "Research only",
  BLOCKED: "Blocked",
}
const STATUS_COLOR: Record<MemeLicenseStatus, string> = {
  COMMERCIAL_APPROVED: "bg-emerald/15 text-emerald",
  ATTRIBUTION_REQUIRED: "bg-amber/15 text-amber",
  RESEARCH_ONLY: "bg-coral/15 text-coral",
  BLOCKED: "bg-line text-dim",
}

const CATEGORIES: { key: string; label: string; icon: typeof Mic2; match: (a: MemeAsset) => boolean }[] = [
  { key: "all", label: "All assets", icon: Grid2x2, match: () => true },
  { key: "voice_clip", label: "Meme voices", icon: Mic2, match: (a) => a.asset_type === "voice_clip" },
  { key: "image", label: "Reaction images", icon: ImageIcon, match: (a) => a.asset_type === "image" },
  { key: "video", label: "Reaction videos", icon: Film, match: (a) => a.asset_type === "video" },
  { key: "animation", label: "Animated assets", icon: Clapperboard, match: (a) => a.asset_type === "animation" },
  { key: "overlay", label: "Transparent overlays", icon: Sticker, match: (a) => a.asset_type === "overlay" },
  { key: "sound_effect", label: "Sound effects", icon: Music2, match: (a) => a.asset_type === "sound_effect" },
  { key: "music", label: "Music", icon: Music2, match: (a) => a.asset_type === "music" },
]

function fmtDuration(s: number | null) {
  if (s == null) return null
  const m = Math.floor(s / 60)
  const sec = Math.round(s % 60)
  return m > 0 ? `${m}:${sec.toString().padStart(2, "0")}` : `${sec}s`
}
function fmtBytes(n: number | null) {
  if (n == null) return null
  if (n > 1048576) return (n / 1048576).toFixed(1) + " MB"
  return Math.round(n / 1024) + " KB"
}

function Thumb({ asset }: { asset: MemeAsset }) {
  if (!asset.relative_path) {
    return (
      <div className="flex aspect-square items-center justify-center rounded-lg bg-panel-raised text-dim">
        <Lock className="size-5" />
      </div>
    )
  }
  const url = memeAssetUrl(asset.relative_path)
  if (asset.asset_type === "video" || asset.asset_type === "animation") {
    return (
      <video
        src={url}
        preload="none"
        muted
        playsInline
        controls
        className="aspect-square w-full rounded-lg bg-panel-raised object-cover"
      />
    )
  }
  if (asset.asset_type === "image" || asset.asset_type === "overlay") {
    return (
      <img
        src={url}
        alt={asset.title ?? asset.id}
        loading="lazy"
        className={`aspect-square w-full rounded-lg object-contain ${
          asset.asset_type === "overlay"
            ? "bg-[repeating-conic-gradient(#2a2b38_0_25%,#22232e_0_50%)] bg-[length:16px_16px] p-3"
            : "bg-panel-raised"
        }`}
      />
    )
  }
  const Icon = asset.asset_type === "voice_clip" ? Mic2 : Music2
  return (
    <div className="flex aspect-square flex-col items-center justify-center gap-2 rounded-lg bg-panel-raised px-2 text-dim">
      <Icon className="size-6" />
      <audio src={url} controls preload="none" className="h-7 w-full" />
    </div>
  )
}

function DetailsDialog({ asset, onClose }: { asset: MemeAsset; onClose: () => void }) {
  const rows: [string, string | null][] = [
    ["Original filename", asset.filename],
    ["Source URL", asset.source_url],
    ["Creator", asset.creator],
    ["License", asset.license_name],
    ["Attribution required", asset.attribution_required == null ? "Unknown" : asset.attribution_required ? "Yes" : "No"],
    ["Suggested usage", asset.suggested_usage],
    ["Emotion / category", [asset.emotion, asset.category].filter(Boolean).join(" / ") || null],
    ["Duration", fmtDuration(asset.duration_seconds)],
    ["Size", fmtBytes(asset.file_size_bytes)],
    ["Notes", asset.content_suitability_notes],
  ]
  return (
    <Dialog open onOpenChange={(v) => !v && onClose()}>
      <DialogContent title={asset.title ?? asset.id} className="max-h-[85vh] overflow-y-auto">
        <span className={`mb-4 inline-block w-fit rounded px-2 py-0.5 text-xs font-medium ${STATUS_COLOR[asset.commercial_use_status] ?? "bg-line text-dim"}`}>
          {STATUS_LABEL[asset.commercial_use_status] ?? asset.commercial_use_status}
        </span>
        <dl className="divide-y divide-line text-sm">
          {rows.map(([label, value]) =>
            value ? (
              <div key={label} className="flex flex-col gap-1 py-2.5 sm:flex-row sm:justify-between sm:gap-4">
                <dt className="shrink-0 text-dim">{label}</dt>
                <dd className="min-w-0 break-words text-right text-ink sm:max-w-[65%]">{value}</dd>
              </div>
            ) : null,
          )}
        </dl>
        {asset.commercial_use_status === "RESEARCH_ONLY" && (
          <p className="mt-4 rounded-lg border border-dashed border-coral/40 bg-coral/5 p-3 text-xs text-coral">
            Research-only: excluded from paid production until the owner independently verifies commercial rights.
          </p>
        )}
      </DialogContent>
    </Dialog>
  )
}

export function Library() {
  const [assets, setAssets] = useState<MemeAsset[] | null>(null)
  const [query, setQuery] = useState("")
  const [category, setCategory] = useState("all")
  const [status, setStatus] = useState("all")
  const [sort, setSort] = useState("name")
  const [view, setView] = useState<"grid" | "list">("grid")
  const [visibleCount, setVisibleCount] = useState(30)
  const [detailsId, setDetailsId] = useState<string | null>(null)
  const containerRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    fetchMemeLibrary()
      .then((lib) => setAssets(lib.assets))
      .catch(() => setAssets([]))
  }, [])

  // Only one preview plays at a time: capture every "play" event in the grid and pause every
  // other media element. Capture phase so this runs before the browser actually starts playback.
  useEffect(() => {
    const container = containerRef.current
    if (!container) return
    const onPlayCapture = (e: Event) => {
      const started = e.target as HTMLMediaElement
      container.querySelectorAll<HTMLMediaElement>("audio,video").forEach((el) => {
        if (el !== started && !el.paused) el.pause()
      })
    }
    container.addEventListener("play", onPlayCapture, true)
    return () => container.removeEventListener("play", onPlayCapture, true)
  }, [assets])

  useEffect(() => {
    const container = containerRef.current
    return () => {
      // stop playback when leaving the page
      container?.querySelectorAll<HTMLMediaElement>("audio,video").forEach((el) => el.pause())
    }
  }, [])

  const categoryCounts = useMemo(() => {
    const counts: Record<string, number> = {}
    for (const c of CATEGORIES) counts[c.key] = (assets ?? []).filter(c.match).length
    return counts
  }, [assets])

  const filtered = useMemo(() => {
    if (!assets) return []
    const activeCategory = CATEGORIES.find((c) => c.key === category) ?? CATEGORIES[0]
    const q = query.trim().toLowerCase()
    let list = assets.filter((a) => {
      if (!activeCategory.match(a)) return false
      if (status !== "all" && a.commercial_use_status !== status) return false
      if (q) {
        const haystack = `${a.title ?? ""} ${a.known_meme_name ?? ""} ${a.emotion ?? ""} ${a.filename ?? ""}`.toLowerCase()
        if (!haystack.includes(q)) return false
      }
      return true
    })
    list = [...list].sort((a, b) => {
      if (sort === "duration") return (b.duration_seconds ?? -1) - (a.duration_seconds ?? -1)
      if (sort === "type") return a.asset_type.localeCompare(b.asset_type)
      return (a.title ?? a.id).localeCompare(b.title ?? b.id)
    })
    return list
  }, [assets, query, category, status, sort])

  const totalCommercial = (assets ?? []).filter((a) => a.commercial_use_status !== "RESEARCH_ONLY").length
  const detailsAsset = assets?.find((a) => a.id === detailsId) ?? null

  return (
    <div ref={containerRef} className="mx-auto flex max-w-6xl gap-6 px-6 pb-16 pt-10">
      <aside className="w-56 shrink-0">
        <h2 className="mb-3 px-2 text-xs font-semibold uppercase tracking-wide text-dim">Categories</h2>
        <nav className="flex flex-col gap-0.5">
          {CATEGORIES.map(({ key, label, icon: Icon }) => (
            <button
              key={key}
              onClick={() => {
                setCategory(key)
                setVisibleCount(30)
              }}
              className={`flex items-center justify-between gap-2 rounded-lg px-3 py-2 text-left text-sm transition-colors duration-150 ${
                category === key ? "bg-panel-raised text-violet-light" : "text-dim hover:bg-panel-raised hover:text-ink"
              }`}
            >
              <span className="flex min-w-0 items-center gap-2">
                <Icon className="size-4 shrink-0" />
                <span className="truncate">{label}</span>
              </span>
              <span className="shrink-0 text-xs text-dim">{categoryCounts[key] ?? 0}</span>
            </button>
          ))}
        </nav>
      </aside>

      <div className="min-w-0 flex-1">
        <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-ink">Asset Library</h1>
            <p className="mt-1 text-sm text-dim">
              {assets ? `${assets.length} assets · ${totalCommercial} usable in production` : "Loading..."}
            </p>
          </div>
          <div className="flex items-center gap-1 rounded-lg border border-line p-1">
            <button
              onClick={() => setView("grid")}
              aria-label="Grid view"
              className={`rounded-md p-1.5 ${view === "grid" ? "bg-panel-raised text-violet-light" : "text-dim hover:text-ink"}`}
            >
              <Grid2x2 className="size-4" />
            </button>
            <button
              onClick={() => setView("list")}
              aria-label="List view"
              className={`rounded-md p-1.5 ${view === "list" ? "bg-panel-raised text-violet-light" : "text-dim hover:text-ink"}`}
            >
              <List className="size-4" />
            </button>
          </div>
        </div>

        <div className="mb-5 flex flex-wrap gap-2">
          <div className="relative min-w-[200px] flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 size-3.5 -translate-y-1/2 text-dim" />
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search title, meme name, emotion..."
              className="w-full rounded-lg border border-line bg-panel-raised py-2 pl-9 pr-3 text-sm text-ink outline-none focus:border-violet"
            />
          </div>
          <Select value={status} onValueChange={setStatus}>
            <SelectTrigger className="w-48">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">Any license status</SelectItem>
              {(Object.keys(STATUS_LABEL) as MemeLicenseStatus[]).map((s) => (
                <SelectItem key={s} value={s}>
                  {STATUS_LABEL[s]}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <Select value={sort} onValueChange={setSort}>
            <SelectTrigger className="w-40">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="name">Sort: Name</SelectItem>
              <SelectItem value="type">Sort: Type</SelectItem>
              <SelectItem value="duration">Sort: Duration</SelectItem>
            </SelectContent>
          </Select>
        </div>

        {!assets ? (
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            {Array.from({ length: 8 }).map((_, i) => (
              <Skeleton key={i} className="aspect-square" />
            ))}
          </div>
        ) : filtered.length === 0 ? (
          <EmptyState
            icon={Search}
            title="No assets match this filter"
            description="Try a different category, status or search term."
          />
        ) : (
          <>
            <div className={view === "grid" ? "grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4" : "flex flex-col gap-2"}>
              {filtered.slice(0, visibleCount).map((a) =>
                view === "grid" ? (
                  <div key={a.id} className="flex min-w-0 flex-col gap-1.5" data-library-thumb data-asset-id={a.id}>
                    <Thumb asset={a} />
                    <button
                      onClick={() => setDetailsId(a.id)}
                      className="truncate text-left text-[11px] text-ink hover:text-violet-light"
                      title={a.title ?? a.id}
                    >
                      {a.title ?? a.id}
                    </button>
                    <div className="flex items-center justify-between gap-1">
                      <span className={`truncate rounded px-1.5 py-0.5 text-[10px] font-medium ${STATUS_COLOR[a.commercial_use_status] ?? "bg-line text-dim"}`}>
                        {STATUS_LABEL[a.commercial_use_status] ?? a.commercial_use_status}
                      </span>
                      {fmtDuration(a.duration_seconds) && (
                        <span className="shrink-0 text-[10px] text-dim">{fmtDuration(a.duration_seconds)}</span>
                      )}
                    </div>
                  </div>
                ) : (
                  <button
                    key={a.id}
                    onClick={() => setDetailsId(a.id)}
                    className="flex items-center gap-3 rounded-lg border border-line px-3 py-2 text-left hover:bg-panel-raised"
                  >
                    <span className="min-w-0 flex-1 truncate text-sm text-ink">{a.title ?? a.id}</span>
                    <span className="shrink-0 text-xs text-dim">{a.category ?? "—"}</span>
                    {fmtDuration(a.duration_seconds) && <span className="shrink-0 text-xs text-dim">{fmtDuration(a.duration_seconds)}</span>}
                    <span className={`shrink-0 rounded px-1.5 py-0.5 text-[10px] font-medium ${STATUS_COLOR[a.commercial_use_status] ?? "bg-line text-dim"}`}>
                      {STATUS_LABEL[a.commercial_use_status] ?? a.commercial_use_status}
                    </span>
                  </button>
                ),
              )}
            </div>
            {visibleCount < filtered.length && (
              <Button variant="secondary" className="mt-5 w-full" onClick={() => setVisibleCount((v) => v + 30)}>
                Show more ({filtered.length - visibleCount} remaining)
              </Button>
            )}
          </>
        )}
      </div>

      {detailsAsset && <DetailsDialog asset={detailsAsset} onClose={() => setDetailsId(null)} />}
    </div>
  )
}
