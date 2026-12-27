import { Settings, Clapperboard, Wifi, WifiOff, LayoutGrid, Film, Library } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Drawer, DrawerContent, DrawerTrigger } from "@/components/ui/dialog"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { SettingsPanel } from "@/components/settings-panel"
import { CampaignDrawer } from "@/components/campaign-drawer"
import { AnalyticsDrawer } from "@/components/analytics-drawer"
import type { AccountStatus, CommandCenter } from "@/lib/types"

const PAGES = [
  ["workspace", "Workspace", LayoutGrid],
  ["clips", "My Clips", Film],
  ["library", "Asset Library", Library],
] as const

export interface DrawerState {
  settings: boolean
  setSettings: (v: boolean) => void
  campaigns: boolean
  setCampaigns: (v: boolean) => void
  analytics: boolean
  setAnalytics: (v: boolean) => void
}

export function Header({
  hash,
  center,
  accounts,
  connectionError,
  drawers,
}: {
  hash: string
  center: CommandCenter | null
  accounts: AccountStatus[] | null
  connectionError: boolean
  drawers: DrawerState
}) {
  return (
    <header className="sticky top-0 z-40 border-b border-line/60 bg-bg/90 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-6xl items-center gap-8 px-6">
        <a href="#workspace" className="flex items-center gap-2 text-ink no-underline">
          <span className="flex size-8 items-center justify-center rounded-lg bg-violet text-white">
            <Clapperboard className="size-4.5" />
          </span>
          <span className="text-base font-semibold tracking-tight">Clip Studio</span>
        </a>
        <nav className="flex items-center gap-1" aria-label="Main navigation">
          {PAGES.map(([id, label, Icon]) => (
            <a
              key={id}
              href={`#${id}`}
              aria-current={hash === id ? "page" : undefined}
              className={`relative flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium no-underline transition-colors duration-150 ${
                hash === id ? "text-violet-light" : "text-dim hover:bg-panel-raised hover:text-ink"
              }`}
            >
              <Icon className="size-4" />
              {label}
              {hash === id && <span className="absolute inset-0 -z-10 rounded-lg bg-panel-raised" aria-hidden />}
            </a>
          ))}
        </nav>
        <div className="ml-auto flex items-center gap-3">
          <span className="hidden items-center gap-1.5 text-xs text-dim sm:flex">
            {connectionError ? (
              <>
                <WifiOff className="size-3.5 text-coral" /> Connection unavailable
              </>
            ) : center ? (
              <>
                <Wifi className="size-3.5 text-emerald" /> Local workspace
              </>
            ) : (
              "Connecting"
            )}
          </span>
          <Drawer open={drawers.settings} onOpenChange={drawers.setSettings}>
            <Tooltip>
              <TooltipTrigger asChild>
                <DrawerTrigger asChild>
                  <Button variant="ghost" size="icon" aria-label="Open settings">
                    <Settings className="size-4.5" />
                  </Button>
                </DrawerTrigger>
              </TooltipTrigger>
              <TooltipContent>Settings</TooltipContent>
            </Tooltip>
            <DrawerContent title="Settings">
              <SettingsPanel
                center={center}
                accounts={accounts}
                onOpenCampaigns={() => {
                  drawers.setSettings(false)
                  drawers.setCampaigns(true)
                }}
                onOpenAnalytics={() => {
                  drawers.setSettings(false)
                  drawers.setAnalytics(true)
                }}
                onOpenLibrary={() => {
                  drawers.setSettings(false)
                  location.hash = "library"
                }}
              />
            </DrawerContent>
          </Drawer>
        </div>
      </div>
      <Drawer open={drawers.campaigns} onOpenChange={drawers.setCampaigns}>
        <DrawerContent
          title="Campaign details"
          onBack={() => {
            drawers.setCampaigns(false)
            drawers.setSettings(true)
          }}
        >
          {center && <CampaignDrawer campaigns={center.campaigns} />}
        </DrawerContent>
      </Drawer>
      <Drawer open={drawers.analytics} onOpenChange={drawers.setAnalytics}>
        <DrawerContent
          title="Analytics & earnings"
          onBack={() => {
            drawers.setAnalytics(false)
            drawers.setSettings(true)
          }}
        >
          {center && <AnalyticsDrawer campaigns={center.campaigns} />}
        </DrawerContent>
      </Drawer>
    </header>
  )
}
