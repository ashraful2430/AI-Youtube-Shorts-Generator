import type { StudioSnapshot } from "./types"

export interface GalleryClip {
  id: string
  title?: string
  url: string
  poster?: string
  stage?: string
  duration?: number
  path?: string
  campaign?: string
  campaignId?: string
  run?: string
}

/** Same file can appear in both campaign.clips and run.versions — dedupe by path/url like the legacy app did. */
export function buildClipsList(studio: StudioSnapshot | null): GalleryClip[] {
  if (!studio) return []
  const list: GalleryClip[] = []
  const seen = new Set<string>()
  for (const c of studio.campaigns ?? []) {
    for (const k of c.clips ?? []) {
      if (!k.url) continue
      const key = k.path || k.url
      if (seen.has(key)) continue
      seen.add(key)
      list.push({ ...k, url: k.url, campaign: c.name, campaignId: c.id })
    }
  }
  for (const v of studio.run?.versions ?? []) {
    const key = v.path || v.url
    if (!v.url || seen.has(key)) continue
    seen.add(key)
    list.push({
      id: v.name,
      title: v.name,
      url: v.url,
      poster: v.poster,
      path: v.path,
      campaign: studio.run?.title,
      campaignId: studio.run?.id,
      run: studio.run?.id,
      stage: "Review draft",
    })
  }
  return list
}
