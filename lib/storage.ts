"use client"
import { useCallback, useSyncExternalStore } from "react"

const cache = new Map<string, { raw: string | null; value: unknown }>()
const CHANGED = "learning-aid:changed"

function subscribe(listener: () => void) {
  window.addEventListener("storage", listener)
  window.addEventListener(CHANGED, listener)
  return () => {
    window.removeEventListener("storage", listener)
    window.removeEventListener(CHANGED, listener)
  }
}

function readList<T>(key: string, empty: T[]): T[] {
  const raw = localStorage.getItem(key)
  const known = cache.get(key)
  if (known && known.raw === raw) return known.value as T[]
  let value = empty
  try {
    const parsed = raw ? JSON.parse(raw) : empty
    if (Array.isArray(parsed)) value = parsed
  } catch {
    // Unreadable data is treated as empty.
  }
  cache.set(key, { raw, value })
  return value
}

const EMPTY: never[] = []

/** A list kept in this browser. The setter returns false when the browser refuses to store it. */
export function useStoredList<T>(name: string): [T[], (update: (old: T[]) => T[]) => boolean] {
  const key = `learning-aid:${name}`
  const list = useSyncExternalStore(
    subscribe,
    () => readList<T>(key, EMPTY),
    () => EMPTY as T[],
  )
  const update = useCallback(
    (change: (old: T[]) => T[]) => {
      try {
        localStorage.setItem(key, JSON.stringify(change(readList<T>(key, EMPTY))))
      } catch {
        return false
      }
      window.dispatchEvent(new Event(CHANGED))
      return true
    },
    [key],
  )
  return [list, update]
}
