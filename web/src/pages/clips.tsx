import { useEffect, useMemo, useState } from "react"
import { Film, RefreshCcw } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { EmptyState } from "@/components/ui/empty-state"
import { ClipCard } from "@/components/clip-card"
import { Editor } from "@/pages/editor"
import { fetchStudio } from "@/lib/api"
import { buildClipsList, type GalleryClip } from "@/lib/clips"
import type { StudioSnapshot } from "@/lib/types"

export function Clips() {
  const [studio, setStudio] = useState<StudioSnapshot | null>(null)
  const [loading, setLoading] = useState(true)
  const [filter, setFilter] = useState("all")
  const [editing, setEditing] = useState<GalleryClip | null>(null)

  async function load(showSkeleton = true) {
    if (showSkeleton) setLoading(true)
    try {
      setStudio(await fetchStudio())
    } catch {
      /* keep prior state; the header connection indicator already reports this */
    } finally {
      if (showSkeleton) setLoading(false)
    }
  }

  useEffect(() => {
    load()
    // new drafts should show up without a manual refresh, on the same cadence as Workspace's polling
    const interval = setInterval(() => {
      if (!document.hidden) load(false)
    }, 15000)
    const onVisible = () => {
      if (!document.hidden) load(false)
    }
    document.addEventListener("visibilitychange", onVisible)
    return () => {
      clearInterval(interval)
      document.removeEventListener("visibilitychange", onVisible)
    }
  }, [])

  const list = useMemo(() => buildClipsList(studio), [studio])
  const groups = useMemo(() => {
    const seen = new Map<string, string>()
    for (const k of list) if (k.campaignId) seen.set(k.campaignId, k.campaign ?? k.campaignId)
    return [...seen.entries()]
  }, [list])
  const filtered = filter === "all" ? list : list.filter((k) => k.campaignId === filter)

  if (editing) return <Editor clip={editing} onBack={() => setEditing(null)} />

  return (
    <div className="mx-auto max-w-6xl px-6 pb-16 pt-10">
      <div className="mb-7 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-ink">My Clips</h1>
          <p className="mt-1 text-sm text-dim">Your best moments, ready for a closer look.</p>
        </div>
        <div className="flex items-center gap-2">
          {groups.length > 1 && (
            <Select value={filter} onValueChange={setFilter}>
              <SelectTrigger className="w-44">
                <SelectValue placeholder="All campaigns" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All campaigns</SelectItem>
                {groups.map(([id, name]) => (
                  <SelectItem key={id} value={id}>
                    {name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          )}
          <Button variant="secondary" size="sm" onClick={() => load()}>
            <RefreshCcw className="size-3.5" /> Refresh
          </Button>
        </div>
      </div>

      {loading && !studio ? (
        <div className="grid grid-cols-2 gap-5 sm:grid-cols-3 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="aspect-[9/13] w-full" />
          ))}
        </div>
      ) : filtered.length === 0 ? (
        <EmptyState
          icon={Film}
          title="Your clips start here"
          description="When a draft is saved, it will appear here for review."
          action={
            <Button variant="primary" onClick={() => (location.hash = "workspace")}>
              Back to workspace
            </Button>
          }
        />
      ) : (
        <div className="grid grid-cols-2 gap-5 sm:grid-cols-3 lg:grid-cols-4">
          {filtered.map((clip) => (
            <ClipCard key={clip.path ?? clip.url} clip={clip} onReview={() => setEditing(clip)} />
          ))}
        </div>
      )}

      <p className="mt-8 border-t border-line pt-5 text-xs text-dim">
        <a href="/legacy" className="hover:text-ink hover:underline">
          Saved previews &amp; advanced tools
        </a>{" "}
        &mdash; compare versions, saved timeline, key frames, reels and campaign detail views not yet ported to this
        app.
      </p>
    </div>
  )
}
