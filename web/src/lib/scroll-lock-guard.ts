/**
 * Defensive fix for a confirmed Radix Select/Dialog bug (reproduced with real measurements,
 * see docs/v67-ui-refinement-checkpoint.md): after closing a Select — via Escape or by picking an
 * option, with real pointer events, not just synthetic ones — react-remove-scroll's lock
 * (`document.body` gets `data-scroll-locked="1"` and `style="pointer-events: none"`) sometimes
 * never releases, even though no Radix overlay is left open. That makes the entire page
 * unclickable until reload. No upstream fix exists in the installed @radix-ui/react-select 2.4.1 /
 * react-remove-scroll 2.7.2 (checked: already latest stable). This watches for exactly that stuck
 * state and clears it.
 */
export function installScrollLockGuard(): () => void {
  if (typeof document === "undefined") return () => {}

  const isAnyOverlayOpen = () =>
    document.querySelector('[data-state="open"][role], [data-state="open"].anim-popover, [data-state="open"].anim-overlay, [data-state="open"].anim-drawer') !== null

  let timer: number | undefined
  const check = () => {
    window.clearTimeout(timer)
    timer = window.setTimeout(() => {
      if (document.body.style.pointerEvents === "none" && !isAnyOverlayOpen()) {
        document.body.style.pointerEvents = ""
        document.body.style.removeProperty("overflow")
        document.body.removeAttribute("data-scroll-locked")
      }
    }, 120) // grace period so a legitimately-still-closing overlay isn't interrupted
  }

  // Must watch the whole subtree for data-state changes too: the stuck lock is only detectable
  // right as a descendant (the Select/Dialog content) transitions to data-state="closed" — if we
  // only watched body's own attributes, the one mutation that matters (the failed cleanup) never
  // fires a second event to re-check against.
  const observer = new MutationObserver(check)
  observer.observe(document.body, {
    attributes: true,
    attributeFilter: ["style", "data-scroll-locked", "data-state"],
    subtree: true,
  })

  return () => {
    window.clearTimeout(timer)
    observer.disconnect()
  }
}
