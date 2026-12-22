import type { Concept, Note } from "./types"

export function clock(seconds: number): string {
  const whole = Math.max(0, Math.floor(seconds))
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`
}

/** Split text into plain and highlighted parts. Longer concepts win where they overlap. */
export function highlight(text: string, terms: string[]): { text: string; term?: string }[] {
  const usable = terms.filter(Boolean).sort((a, b) => b.length - a.length)
  if (usable.length === 0) return [{ text }]
  const escaped = usable.map((term) =>
    term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/\s+/g, "\\s+"),
  )
  const pattern = new RegExp(`(?<![\\p{L}\\p{N}])(${escaped.join("|")})(?![\\p{L}\\p{N}])`, "giu")
  return text
    .split(pattern)
    .map((part, index) =>
      index % 2 ? { text: part, term: part.toLowerCase().replace(/\s+/g, " ") } : { text: part },
    )
    .filter((part) => part.text)
}

/** A name for a note: its strongest concepts, or the date when there are none. */
export function noteTitle(concepts: Concept[], date: Date): string {
  const terms = concepts.slice(0, 2).map((c) => c.term)
  if (terms.length === 0) return `Note from ${date.toLocaleDateString()}`
  const joined = terms.join(", ")
  return joined[0].toUpperCase() + joined.slice(1)
}

export function noteAsText(note: Note): string {
  return [
    note.title,
    new Date(note.createdAt).toLocaleString(),
    "",
    note.transcript.text,
    "",
    "Concepts",
    ...note.concepts.map((c) => `- ${c.term}`),
    "",
    "Sources",
    ...note.resources.map(
      (r) => `- ${r.title}, ${r.license.attribution}, ${r.license.type}\n  ${r.url}`,
    ),
    "",
  ].join("\n")
}

/** Harvested links are data from elsewhere, so only ever link to web pages. */
export function safeUrl(url: string | null): string | undefined {
  return url && /^https?:\/\//i.test(url) ? url : undefined
}
