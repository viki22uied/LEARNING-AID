import type { Concept, Filters, Resource, Transcript } from "./types"

export const MAX_UPLOAD_BYTES = 50 * 1024 * 1024

export interface Analysis {
  transcript: Transcript
  concepts: Concept[]
  recommendations: Resource[]
}

const MESSAGES: Record<number, string> = {
  413: "That file is larger than 50 MB. Choose a smaller one.",
  429: "Too many requests. Wait a minute, then try again.",
  502: "The server isn't responding. Try again in a moment.",
}

async function read<T>(response: Response): Promise<T> {
  const body = await response.json().catch(() => null)
  if (response.ok && body) return body as T
  const detail = typeof body?.detail === "string" ? body.detail : null
  throw new Error(MESSAGES[response.status] ?? detail ?? "Something went wrong. Try again.")
}

async function request(url: string, init?: RequestInit) {
  try {
    return await fetch(url, init)
  } catch {
    throw new Error("You seem to be offline. Check your connection and try again.")
  }
}

export async function analyzeAudio(file: File): Promise<Analysis> {
  if (file.size > MAX_UPLOAD_BYTES) throw new Error(MESSAGES[413])
  const body = new FormData()
  body.append("audio", file)
  return read(await request("/api/analyze", { method: "POST", body }))
}

export async function searchLibrary(query: string, filters: Filters): Promise<Resource[]> {
  const body = {
    query,
    filters: {
      max_results: 30,
      ...(filters.resource_type && { resource_types: [filters.resource_type] }),
      ...(filters.difficulty && { difficulty_levels: [filters.difficulty] }),
      ...(filters.license && { license_types: [filters.license] }),
    },
  }
  const response = await request("/api/search", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  })
  return (await read<{ results: Resource[] }>(response)).results
}

export async function librarySize(): Promise<number> {
  return (await read<{ total_resources: number }>(await request("/api/library"))).total_resources
}
