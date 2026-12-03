import { useState } from "react"
import { toast } from "sonner"
import { ArrowLeft, Captions, Volume2, Crop, Wand2, Sparkles } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { submitEditRequest } from "@/lib/api"
import type { GalleryClip } from "@/lib/clips"

function reviewPrompt(clip: GalleryClip) {
  return `Review this exact clip independently. Do not invent observations or predict virality.\nCampaign: ${clip.campaign}\nClip: ${clip.title ?? clip.id}\nFile: ${clip.path ?? clip.url}\nInspect the actual video; report timestamped hook, setup, payoff, caption, audio, continuity and branding issues. Treat unverified evidence as unknown. No approval or publishing authority.\nRecorded evidence:\n${JSON.stringify(clip, null, 2)}`
}

const NOT_CONNECTED = "Not connected yet — this tab is a placeholder for a later implementation phase."

export function Editor({ clip, onBack }: { clip: GalleryClip; onBack: () => void }) {
  const [note, setNote] = useState("")
  const [saving, setSaving] = useState(false)

  async function copy(text: string) {
    try {
      await navigator.clipboard.writeText(text)
      toast.success("Copied to clipboard")
    } catch {
      toast.error("Clipboard unavailable")
    }
  }

  async function saveRevision() {
    if (!note.trim()) return
    if (!clip.run) {
      await copy(reviewPrompt(clip) + "\nRequested changes:\n" + note)
      return
    }
    setSaving(true)
    try {
      const ok = await submitEditRequest(clip.run, clip.url, note)
      toast[ok ? "success" : "error"](ok ? "Revision request saved" : "Could not save revision request")
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="mx-auto max-w-6xl px-6 pb-16 pt-10">
      <div className="mb-6 flex items-center gap-4">
        <Button variant="ghost" size="sm" onClick={onBack}>
          <ArrowLeft className="size-4" /> Back to My Clips
        </Button>
        <h1 className="truncate text-xl font-semibold text-ink">{clip.title ?? clip.id}</h1>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="flex items-center justify-center rounded-2xl border border-line bg-[#0c0d11] p-4">
          <video src={clip.url} controls playsInline className="max-h-[65vh] w-auto rounded-lg" style={{ aspectRatio: "9/16" }} />
        </div>

        <div className="rounded-2xl border border-line bg-panel p-5">
          <Tabs defaultValue="review">
            <TabsList className="mb-4 flex-wrap">
              <TabsTrigger value="review">
                <Wand2 className="mr-1.5 inline size-3.5" />
                Review
              </TabsTrigger>
              <TabsTrigger value="captions">
                <Captions className="mr-1.5 inline size-3.5" />
                Captions
              </TabsTrigger>
              <TabsTrigger value="audio">
                <Volume2 className="mr-1.5 inline size-3.5 text-pink" />
                Audio
              </TabsTrigger>
              <TabsTrigger value="framing">
                <Crop className="mr-1.5 inline size-3.5" />
                Framing
              </TabsTrigger>
              <TabsTrigger value="ai">
                <Sparkles className="mr-1.5 inline size-3.5 text-cyan" />
                AI Review
              </TabsTrigger>
            </TabsList>

            <TabsContent value="review" className="flex flex-col gap-3">
              <h2 className="text-base font-semibold text-ink">Make it better</h2>
              <p className="text-xs text-amber">{clip.stage ?? "Review draft"}</p>
              <textarea
                value={note}
                onChange={(e) => setNote(e.target.value)}
                maxLength={2000}
                rows={5}
                placeholder="What should change? Add timestamps for precise feedback."
                aria-label="Revision instructions"
                className="w-full resize-y rounded-lg border border-line bg-panel-raised p-3 text-sm text-ink outline-none focus:border-violet"
              />
              <Button variant="primary" disabled={saving} onClick={saveRevision}>
                {clip.run ? "Save revision request" : "Copy revision request"}
              </Button>
              <Button variant="secondary" onClick={() => copy(reviewPrompt(clip))}>
                Copy independent review prompt
              </Button>
              <details className="mt-2 rounded-lg border border-line p-3 text-xs text-dim">
                <summary className="cursor-pointer font-medium text-ink">Review evidence &amp; exact-file checks</summary>
                <pre className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap break-words">{JSON.stringify(clip, null, 2)}</pre>
              </details>
            </TabsContent>

            {(["captions", "audio", "framing"] as const).map((tab) => (
              <TabsContent key={tab} value={tab}>
                <p className="rounded-lg border border-dashed border-line p-4 text-sm text-dim">{NOT_CONNECTED}</p>
              </TabsContent>
            ))}

            <TabsContent value="ai">
              <p className="rounded-lg border border-dashed border-line p-4 text-sm text-dim">
                Import of external AI feedback and scoring display are planned for a later phase — no fabricated scores
                are shown here.
              </p>
            </TabsContent>
          </Tabs>
          <p className="mt-4 text-xs text-dim">Final approval and export remain in the existing exact-file workflow.</p>
        </div>
      </div>
      <a href="/legacy" className="mt-6 inline-block text-xs text-dim hover:text-ink hover:underline">
        Compare versions &amp; inspect saved timeline
      </a>
    </div>
  )
}
