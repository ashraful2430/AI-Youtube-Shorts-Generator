import { useState } from "react"
import { TooltipProvider } from "@/components/ui/tooltip"
import { Header, type DrawerState } from "@/components/header"
import { Toaster } from "@/components/toaster"
import { Workspace } from "@/pages/workspace"
import { Clips } from "@/pages/clips"
import { useCommandCenter, useAccounts, useHashRoute } from "@/lib/hooks"

const PAGES = ["workspace", "clips"]

export default function App() {
  const hash = useHashRoute(PAGES, "workspace")
  const { data: center, error } = useCommandCenter()
  const accounts = useAccounts()

  const [settings, setSettings] = useState(false)
  const [campaigns, setCampaigns] = useState(false)
  const [analytics, setAnalytics] = useState(false)
  const drawers: DrawerState = { settings, setSettings, campaigns, setCampaigns, analytics, setAnalytics }

  return (
    <TooltipProvider delayDuration={200}>
      <Header hash={hash} center={center} accounts={accounts} connectionError={error} drawers={drawers} />
      <main>
        {hash === "workspace" ? (
          <Workspace center={center} accounts={accounts} onOpenCampaigns={() => setCampaigns(true)} />
        ) : (
          <Clips />
        )}
      </main>
      <Toaster />
    </TooltipProvider>
  )
}
