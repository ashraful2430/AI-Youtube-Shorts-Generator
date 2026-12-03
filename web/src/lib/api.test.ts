import { afterEach, describe, expect, it, vi } from "vitest"
import { fetchStudio, submitEditRequest } from "./api"

describe("session wiring", () => {
  afterEach(() => vi.unstubAllGlobals())

  it("carries the session from /api/studio into the X-Studio-Session header on a later POST", async () => {
    const calls: { url: string; opts?: RequestInit }[] = []
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, opts?: RequestInit) => {
        calls.push({ url, opts })
        if (url === "/api/studio") {
          return { ok: true, json: async () => ({ session: "secret-token", runs: [], campaigns: [] }) }
        }
        return { ok: true, json: async () => ({}) }
      }),
    )

    await fetchStudio()
    await submitEditRequest("run1", "file.mp4", "make it punchier")

    const post = calls.find((c) => c.url === "/api/edit-request")
    expect(post).toBeTruthy()
    const headers = post!.opts!.headers as Record<string, string>
    expect(headers["X-Studio-Session"]).toBe("secret-token")
  })
})
