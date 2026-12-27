export interface Job {
  state: "running" | "complete" | "failed" | "interrupted" | string
  operation?: string
  run?: string
  started?: number
  ended?: number
  output?: string
  error?: string
  progress?: { current: number; total: number; unit: string }
  events?: { stage: string; at: number; detail?: string }[]
}

export interface Clip {
  id: string
  title?: string
  path?: string
  url?: string
  poster?: string
  stage?: string
  duration?: number
  score?: number
  qa?: string
  analytics?: Record<string, unknown>
}

export interface Campaign {
  id: string
  name: string
  status: string
  mode?: string
  production_allowed?: boolean
  pilot?: { max_outputs?: number }
  payout?: unknown
  campaign_url?: string
  brief?: string
  rules?: unknown
  blockers?: unknown
  local_assets: unknown[]
  asset_inventory_truncated?: boolean
  pending_downloads?: number
  manifest?: unknown
  clips: Clip[]
}

export interface CommandCenter {
  system: { ram_free?: number }
  campaigns: Campaign[]
  jobs: Job[]
  history: unknown[]
  settings: Record<string, unknown>
  checkpoint?: string
}

export interface AccountStatus {
  agent: string
  status: "connected" | "disconnected" | "unknown" | string
  version: string | null
  quota: unknown
  checked_at: number
  detail?: string
}

export interface StudioVersion {
  name: string
  path?: string
  url: string
  modified?: number
  poster?: string
}

export interface Candidate {
  id: string
  title?: string
  status?: string
  overall?: number
  start_hms?: string
  end_hms?: string
}

export interface Frame {
  name: string
  url: string
  modified?: number
}

export interface StudioRun {
  id: string
  title?: string
  channel?: string
  source_duration?: number
  finished?: boolean
  versions?: StudioVersion[]
  previews?: StudioVersion[]
  original?: StudioVersion[]
  frames?: Frame[]
  candidates?: Candidate[]
  shortlist?: Candidate[]
  // chunks/windows/candidates are counted straight off the filesystem (glob + file length),
  // not agent-reported — see studio.py's snapshot(). Real numbers, not estimates.
  counts?: { chunks: number; windows: number; candidates: number }
}

export interface StudioSnapshot {
  session: string
  run?: StudioRun
  runs: { id: string }[]
  campaigns: Campaign[]
  active: Job[]
}

export type AgentId = "codex" | "claude"

export type MemeLicenseStatus = "COMMERCIAL_APPROVED" | "ATTRIBUTION_REQUIRED" | "RESEARCH_ONLY" | "BLOCKED"
export type MemeAssetType = "overlay" | "video" | "image" | "voice_clip" | "sound_effect" | "reference_only" | string

export interface MemeAsset {
  id: string
  filename: string | null
  relative_path: string | null
  title: string | null
  known_meme_name: string | null
  asset_type: MemeAssetType
  category: string | null
  emotion: string | null
  source_url: string | null
  creator: string | null
  license_name: string | null
  commercial_use_status: MemeLicenseStatus
  attribution_required: boolean | null
  file_size_bytes: number | null
  duration_seconds: number | null
  dimensions: string | null
  suggested_usage: string | null
  content_suitability_notes: string | null
}

export interface MemeLibrary {
  assets: MemeAsset[]
}
