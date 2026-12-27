import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { Library } from "./library"
import type { MemeLibrary } from "@/lib/types"

const LIBRARY: MemeLibrary = {
  assets: [
    {
      id: "a1", filename: "thinking.svg", relative_path: "assets\\memes\\overlays\\thinking.svg",
      title: "thinking face", known_meme_name: null, asset_type: "overlay", category: "confusion",
      emotion: "thinking", source_url: null, creator: "OpenMoji", license_name: "CC BY-SA 4.0",
      commercial_use_status: "ATTRIBUTION_REQUIRED", attribution_required: true, file_size_bytes: 1826,
      duration_seconds: null, dimensions: null, suggested_usage: "Side-eye beat", content_suitability_notes: null,
    },
    {
      id: "a2", filename: "clip.mp4", relative_path: "assets\\memes\\videos\\clip.mp4",
      title: "surprised reaction", known_meme_name: null, asset_type: "video", category: "shock",
      emotion: "shock", source_url: "https://mixkit.co/x", creator: "Mixkit", license_name: "Mixkit Free License",
      commercial_use_status: "COMMERCIAL_APPROVED", attribution_required: false, file_size_bytes: 123456,
      duration_seconds: 3.3, dimensions: "1280x720", suggested_usage: null, content_suitability_notes: null,
    },
    {
      id: "a3", filename: null, relative_path: null,
      title: "Gigachad", known_meme_name: "Gigachad", asset_type: "reference_only", category: "success",
      emotion: null, source_url: "https://knowyourmeme.com/memes/gigachad", creator: null, license_name: null,
      commercial_use_status: "RESEARCH_ONLY", attribution_required: null, file_size_bytes: null,
      duration_seconds: null, dimensions: null, suggested_usage: null, content_suitability_notes: null,
    },
  ],
}

beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    if (url === "/api/memes") return { ok: true, json: async () => LIBRARY }
    return { ok: true, json: async () => ({}) }
  }))
})
afterEach(() => vi.unstubAllGlobals())

describe("Library page", () => {
  it("shows real category counts and filters when a category is selected", async () => {
    render(<Library />)
    await screen.findByText("thinking face")
    expect(screen.getByText("surprised reaction")).toBeInTheDocument()
    expect(screen.getByText("Gigachad")).toBeInTheDocument()

    const user = userEvent.setup()
    const overlaysNav = screen.getByRole("button", { name: /Transparent overlays/ })
    expect(within(overlaysNav).getByText("1")).toBeInTheDocument() // real count, not invented
    await user.click(overlaysNav)

    await waitFor(() => expect(screen.queryByText("surprised reaction")).not.toBeInTheDocument())
    expect(screen.getByText("thinking face")).toBeInTheDocument()
  })

  it("never renders a playable preview for a research-only asset with no local file", async () => {
    render(<Library />)
    await screen.findByText("Gigachad")
    expect(document.querySelector('video[alt="Gigachad"]')).toBeNull()
    expect(document.querySelector('img[alt="Gigachad"]')).toBeNull()
  })

  it("opens a details dialog with real metadata, not invented fields", async () => {
    render(<Library />)
    const user = userEvent.setup()
    await user.click(await screen.findByText("surprised reaction"))
    expect(await screen.findByText("Mixkit")).toBeInTheDocument()
    expect(screen.getByText("Mixkit Free License")).toBeInTheDocument()
  })

  it("pauses any other playing media when a new preview starts (single concurrent playback)", async () => {
    render(<Library />)
    await screen.findByText("surprised reaction")
    const video = document.querySelector("video") as HTMLVideoElement
    const audio = document.createElement("audio")
    video.parentElement?.appendChild(audio)
    const pauseSpy = vi.spyOn(audio, "pause")
    Object.defineProperty(audio, "paused", { get: () => false, configurable: true })
    video.dispatchEvent(new Event("play", { bubbles: true }))
    expect(pauseSpy).toHaveBeenCalled()
  })
})
