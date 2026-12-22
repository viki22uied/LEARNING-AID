"use client"
import { useState, type FormEvent, type ReactNode } from "react"
import { searchLibrary } from "@/lib/client"
import type { Filters, Resource } from "@/lib/types"

type Render = (resources: Resource[]) => ReactNode

export function Library({ renderSources }: { renderSources: Render }) {
  const [results, setResults] = useState<Resource[] | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const field = (name: string) => String(form.get(name) ?? "")
    const query = field("query").trim()
    if (!query) return
    const filters: Filters = {
      resource_type: field("resource_type"),
      difficulty: field("difficulty"),
      license: field("license"),
    }
    setBusy(true)
    setError(null)
    try {
      setResults(await searchLibrary(query, filters))
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="library narrow">
      <h1 className="sr-only">Library</h1>
      <form role="search" onSubmit={submit}>
        <input type="search" name="query" maxLength={1000} required aria-label="Topic or question" placeholder="A topic or a question" />
        <button className="button primary" disabled={busy}>{busy ? "Searching" : "Search"}</button>
        <select name="resource_type" aria-label="Type">
          <option value="">Any type</option>
          <option value="article">Articles</option>
          <option value="document">Documents</option>
          <option value="video">Videos</option>
          <option value="course">Courses</option>
        </select>
        <select name="difficulty" aria-label="Level">
          <option value="">Any level</option>
          <option value="beginner">Beginner</option>
          <option value="intermediate">Intermediate</option>
          <option value="advanced">Advanced</option>
        </select>
        <select name="license" aria-label="Licence">
          <option value="">Any open licence</option>
          <option value="CC-BY">CC BY</option>
          <option value="CC-BY-SA">CC BY-SA</option>
          <option value="CC-BY-NC-SA">CC BY-NC-SA</option>
          <option value="CC0">Public domain (CC0)</option>
        </select>
      </form>
      <div aria-live="polite">
        {error && <p className="message">{error}</p>}
        {results?.length === 0 && !error && (
          <p className="empty">Nothing in the library matches that. Try a broader topic or remove a filter.</p>
        )}
      </div>
      {!!results?.length && renderSources(results)}
    </section>
  )
}
