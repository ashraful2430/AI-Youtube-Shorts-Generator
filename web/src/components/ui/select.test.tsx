import { describe, expect, it } from "vitest"
import { render, screen } from "@testing-library/react"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "./select"

// Regression: a long value like "Claude - manual" inside a fixed-width trigger wrapped onto two
// lines (no text-overflow handling), growing the trigger and shifting everything below it on the
// page — the "screen shakes when selecting a provider" bug reported against V61. The fix is a
// truncating wrapper around the value; this guards that it doesn't quietly get removed later.
describe("SelectTrigger", () => {
  it("truncates its value instead of letting it wrap and grow the trigger's height", () => {
    render(
      <Select defaultValue="claude">
        <SelectTrigger className="w-36">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="codex">Codex</SelectItem>
          <SelectItem value="claude">Claude - manual</SelectItem>
        </SelectContent>
      </Select>,
    )
    const trigger = screen.getByRole("combobox")
    expect(trigger.className).toMatch(/\boverflow-hidden\b/)
    const valueWrapper = trigger.querySelector("span.truncate")
    expect(valueWrapper).toBeTruthy()
    expect(valueWrapper!.className).toMatch(/\btruncate\b/)
  })
})
