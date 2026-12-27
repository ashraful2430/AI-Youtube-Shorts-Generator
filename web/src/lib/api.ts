import type { AccountStatus, CommandCenter, MemeLibrary, StudioSnapshot } from "./types"

let session = ""

export function setSession(token: string) {
  session = token
}

async function getJSON<T>(url: string): Promise<T> {
  const r = await fetch(url, { cache: "no-store" })
  if (!r.ok) throw new Error(`${url} -> ${r.status}`)
  return r.json() as Promise<T>
}

async function postJSON(url: string, body: unknown): Promise<boolean> {
  try {
    const r = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Studio-Session": session },
      body: JSON.stringify(body),
    })
    return r.ok
  } catch {
    return false
  }
}

export const fetchCommandCenter = () => getJSON<CommandCenter>("/api/command-center")
export const fetchMemeLibrary = () => getJSON<MemeLibrary>("/api/memes")

/** manifest relative_path is Windows-style (assets\memes\overlays\x.svg); the real route is
 * /memes/<path within assets/memes>, forward-slashed. */
export function memeAssetUrl(relativePath: string): string {
  const normalized = relativePath.replace(/\\/g, "/")
  const withoutPrefix = normalized.replace(/^assets\/memes\//, "")
  return "/memes/" + withoutPrefix.split("/").map(encodeURIComponent).join("/")
}
export const fetchAccounts = () => getJSON<AccountStatus[]>("/api/accounts")
export async function fetchStudio(run?: string) {
  const snapshot = await getJSON<StudioSnapshot>(run ? `/api/studio/${encodeURIComponent(run)}` : "/api/studio")
  // every /api/studio response carries the current per-launch session; POSTs need it in X-Studio-Session.
  if (snapshot.session) setSession(snapshot.session)
  return snapshot
}

export const submitEditRequest = (run: string, file: string, note: string) =>
  postJSON("/api/edit-request", { run, file, note })

export const openFolder = (campaign: string, which: string) =>
  postJSON("/api/open-folder", { campaign, which })

export const submitReplacementDecision = (campaign: string, clip: string, decision: string) =>
  postJSON("/api/replacement-decision", { campaign, clip, decision })
