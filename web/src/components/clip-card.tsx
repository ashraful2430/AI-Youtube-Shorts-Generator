import { useEffect, useRef, useState } from "react"
import { Play } from "lucide-react"
import { Button } from "@/components/ui/button"
import type { GalleryClip } from "@/lib/clips"

export function ClipCard({ clip, onReview }: { clip: GalleryClip; onReview: () => void }) {
  const videoRef = useRef<HTMLVideoElement>(null)
  const [visible, setVisible] = useState(false)
  const [duration, setDuration] = useState<string | null>(null)
  const [previewFailed, setPreviewFailed] = useState(false)

  useEffect(() => {
    const el = videoRef.current
    if (!el || typeof IntersectionObserver === "undefined") {
      setVisible(true)
      return
    }
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries[0].isIntersecting) {
          setVisible(true)
          observer.disconnect()
        }
      },
      { rootMargin: "100px" },
    )
    observer.observe(el)
    return () => observer.disconnect()
  }, [])

  const durationLabel = duration ?? (Number.isFinite(clip.duration) ? `${Math.round(clip.duration!)}s` : "Duration not recorded")

  return (
    <article className="min-w-0">
      <button
        type="button"
        onClick={onReview}
        aria-label={`Review ${clip.title ?? clip.id}`}
        className="group relative block aspect-[9/13] w-full overflow-hidden rounded-xl border border-line bg-panel p-0"
      >
        <video
          ref={videoRef}
          src={clip.url}
          preload={visible ? "metadata" : "none"}
          muted
          playsInline
          poster={clip.poster}
          className="size-full object-cover"
          onLoadedMetadata={(e) => {
            const v = e.currentTarget
            setDuration(Number.isFinite(v.duration) ? `${Math.round(v.duration)}s` : "Duration unavailable")
            if (!clip.poster && v.duration > 0) v.currentTime = Math.min(0.1, v.duration / 2)
          }}
          onError={() => setPreviewFailed(true)}
        />
        <span className="absolute inset-0 flex items-center justify-center bg-black/0 transition-colors duration-150 group-hover:bg-black/20">
          <span className="rounded-full bg-black/70 p-2.5 opacity-0 transition-opacity duration-150 group-hover:opacity-100">
            <Play className="size-4 fill-white text-white" />
          </span>
        </span>
        <span className="absolute bottom-2 right-2 rounded-md bg-black/80 px-1.5 py-0.5 text-[11px] text-ink">
          {previewFailed ? "Preview unavailable" : durationLabel}
        </span>
      </button>
      <h2 className="mt-3 truncate text-sm font-medium text-ink">{clip.title ?? clip.id}</h2>
      <p className="mt-1 text-xs text-amber">{clip.stage ?? "Review needed"}</p>
      <Button variant="secondary" size="sm" className="mt-2 w-full" onClick={onReview}>
        Review & edit
      </Button>
    </article>
  )
}
