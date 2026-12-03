import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import App from "./App"

const commandCenter = {
  system: {},
  campaigns: [{ id: "tyr", name: "Tyr", status: "ACTIVE", local_assets: [], clips: [] }],
  jobs: [],
  history: [],
  settings: { root: "workspace" },
  checkpoint: "Checkpoint evidence",
}

const studioSnapshot = {
  session: "tok",
  runs: [{ id: "r1" }],
  run: { id: "r1", title: "Run", versions: [] },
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

function stubFetch() {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      if (url === "/api/command-center") return { ok: true, json: async () => commandCenter }
      if (url === "/api/accounts") return { ok: true, json: async () => [] }
      if (url === "/api/studio") return { ok: true, json: async () => studioSnapshot }
      return { ok: true, json: async () => ({}) }
    }),
  )
}

beforeEach(() => {
  stubFetch()
  // ClipCard observes its video element; jsdom has no IntersectionObserver.
  vi.stubGlobal(
    "IntersectionObserver",
    class {
      observe() {}
      disconnect() {}
      unobserve() {}
    },
  )
  location.hash = ""
})

afterEach(() => {
  vi.unstubAllGlobals()
  location.hash = ""
})

describe("App shell", () => {
  it("renders exactly two primary nav pages", async () => {
    render(<App />)
    const nav = await screen.findByRole("navigation", { name: "Main navigation" })
    expect(within(nav).getAllByRole("link")).toHaveLength(2)
  })

  it("keeps Start task disabled until execution is connected", async () => {
    render(<App />)
    const start = await screen.findByRole("button", { name: "Start task" })
    expect(start).toBeDisabled()
  })

  it("falls back an unknown legacy hash route to workspace", async () => {
    location.hash = "#video"
    render(<App />)
    await waitFor(() => expect(location.hash).toBe("#workspace"))
    expect(await screen.findByText("What will you create?")).toBeInTheDocument()
  })

  it("shows non-review editor tabs as not connected yet", async () => {
    location.hash = "#clips"
    render(<App />)
    const user = userEvent.setup()
    await user.click(await screen.findByRole("button", { name: "Review & edit" }))
    await user.click(await screen.findByRole("tab", { name: /Captions/ }))
    expect(await screen.findByText(/Not connected yet/)).toBeInTheDocument()
  })

  it("opens the Settings drawer from the gear icon", async () => {
    render(<App />)
    const user = userEvent.setup()
    await user.click(await screen.findByRole("button", { name: "Open settings" }))
    expect(await screen.findByRole("heading", { name: "Settings" })).toBeInTheDocument()
  })
})
