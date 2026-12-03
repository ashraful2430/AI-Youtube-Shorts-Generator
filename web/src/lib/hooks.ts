import { useEffect, useRef, useState } from "react"
import { fetchAccounts, fetchCommandCenter } from "./api"
import type { AccountStatus, CommandCenter } from "./types"

export function useHashRoute(pages: string[], fallback: string) {
  const [hash, setHash] = useState(() => location.hash.slice(1) || fallback)
  useEffect(() => {
    const onChange = () => {
      const next = location.hash.slice(1) || fallback
      if (!pages.includes(next)) {
        location.hash = fallback
        setHash(fallback)
      } else {
        setHash(next)
      }
    }
    onChange()
    window.addEventListener("hashchange", onChange)
    return () => window.removeEventListener("hashchange", onChange)
  }, [pages, fallback])
  return hash
}

export function useCommandCenter() {
  const [data, setData] = useState<CommandCenter | null>(null)
  const [error, setError] = useState(false)
  const loading = useRef(false)

  useEffect(() => {
    let stopped = false
    async function update() {
      if (loading.current || document.hidden) return
      loading.current = true
      try {
        const next = await fetchCommandCenter()
        if (!stopped) {
          setData(next)
          setError(false)
        }
      } catch {
        if (!stopped) setError(true)
      } finally {
        loading.current = false
      }
    }
    update()
    const interval = setInterval(update, 15000)
    const onVisible = () => {
      if (!document.hidden) update()
    }
    document.addEventListener("visibilitychange", onVisible)
    return () => {
      stopped = true
      clearInterval(interval)
      document.removeEventListener("visibilitychange", onVisible)
    }
  }, [])

  return { data, error }
}

export function useAccounts() {
  const [accounts, setAccounts] = useState<AccountStatus[] | null>(null)
  useEffect(() => {
    let stopped = false
    async function check() {
      try {
        const a = await fetchAccounts()
        if (!stopped) setAccounts(a)
      } catch {
        if (!stopped) setAccounts([])
      }
    }
    check()
    const interval = setInterval(() => {
      if (!document.hidden) check()
    }, 300000)
    return () => {
      stopped = true
      clearInterval(interval)
    }
  }, [])
  return accounts
}
