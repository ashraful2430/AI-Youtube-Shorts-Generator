import { describe, expect, it } from "vitest"
import { buildClipsList } from "./clips"
import type { StudioSnapshot } from "./types"

describe("buildClipsList", () => {
  it("dedupes a clip that appears in both campaign.clips and run.versions", () => {
    const snapshot: StudioSnapshot = {
      session: "tok",
      runs: [{ id: "r1" }],
      run: { id: "r1", title: "Run", versions: [{ name: "Duplicate", path: "same.mp4", url: "/run/r1/same.mp4" }] },
      active: [],
      campaigns: [
        {
          id: "tyr",
          name: "Tyr",
          status: "ACTIVE",
          local_assets: [],
          clips: [{ id: "clip1", title: "Sample", path: "same.mp4", url: "/run/r1/same.mp4" }],
        },
      ],
    }
    const list = buildClipsList(snapshot)
    expect(list).toHaveLength(1)
    expect(list[0].title).toBe("Sample")
  })

  it("returns an empty list when there is no studio snapshot yet", () => {
    expect(buildClipsList(null)).toEqual([])
  })

  it("skips clips with no playable url", () => {
    const snapshot: StudioSnapshot = {
      session: "tok",
      runs: [],
      run: { id: "r1", versions: [] },
      active: [],
      campaigns: [{ id: "tyr", name: "Tyr", status: "ACTIVE", local_assets: [], clips: [{ id: "c1", title: "No file yet" }] }],
    }
    expect(buildClipsList(snapshot)).toEqual([])
  })
})
