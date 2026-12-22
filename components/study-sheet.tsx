"use client"
import { useRef, useState, type ReactNode } from "react"
import { clock, highlight, noteAsText } from "@/lib/text"
import type { Concept, Note } from "@/lib/types"

const UNSURE = 0.5

function download(content: string, name: string, type: string) {
  const url = URL.createObjectURL(new Blob([content], { type }))
  const link = Object.assign(document.createElement("a"), { href: url, download: name })
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export function Marked({ text, concepts, active }: { text: string; concepts: Concept[]; active?: string | null }) {
  return highlight(text, concepts.map((c) => c.term)).map((part, i) =>
    part.term ? (
      <mark key={i} className={part.term === active ? "active" : undefined}>
        {part.text}
      </mark>
    ) : (
      part.text
    ),
  )
}

export function StudySheet({ note, audioUrl, sources }: { note: Note; audioUrl?: string; sources: ReactNode }) {
  const player = useRef<HTMLAudioElement>(null)
  const [active, setActive] = useState<string | null>(null)
  const [copied, setCopied] = useState(false)
  const { transcript, concepts } = note
  const heard = transcript.segments.length > 0
  const fileName = note.title.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "-").slice(0, 60)

  const playFrom = (seconds: number) => {
    if (!player.current) return
    player.current.currentTime = seconds
    void player.current.play()
  }
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(noteAsText(note))
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch {
      download(noteAsText(note), `${fileName}.txt`, "text/plain")
    }
  }

  return (
    <article>
      <header className="sheet-head">
        <div>
          <h1>{note.title}</h1>
          <p className="meta">
            {new Date(note.createdAt).toLocaleString()}, {clock(transcript.duration)} long
            {heard && `, ${Math.round(transcript.confidence * 100)}% average confidence`}
          </p>
        </div>
        {heard && (
          <div className="tools">
            <button className="button" onClick={copy}>{copied ? "Copied" : "Copy"}</button>
            <button className="button" onClick={() => download(noteAsText(note), `${fileName}.txt`, "text/plain")}>
              Text file
            </button>
            <button className="button" onClick={() => download(JSON.stringify(note, null, 2), `${fileName}.json`, "application/json")}>
              JSON
            </button>
            <button className="button" onClick={() => window.print()}>Print or PDF</button>
          </div>
        )}
      </header>
      <div className="study">
        <section className="page" aria-label="Transcript">
          {audioUrl && <audio ref={player} controls src={audioUrl} />}
          {heard ? (
            <ol className="lines">
              {transcript.segments.map((s, i) => (
                <li key={i}>
                  {audioUrl ? (
                    <button className="stamp" aria-label={`Play from ${clock(s.start)}`} onClick={() => playFrom(s.start)}>
                      {clock(s.start)}
                    </button>
                  ) : (
                    <span className="stamp">{clock(s.start)}</span>
                  )}
                  <p
                    className={s.confidence < UNSURE ? "unsure" : undefined}
                    title={s.confidence < UNSURE ? "The transcription is unsure about this line" : undefined}
                  >
                    <Marked text={s.text} concepts={concepts} active={active} />
                  </p>
                </li>
              ))}
            </ol>
          ) : (
            <p className="empty">
              No speech was found in this recording. Check that your microphone is picking you up,
              then record again.
            </p>
          )}
        </section>
        {heard && (
          <aside className="side" aria-label="Concepts and sources">
            <h2>Key concepts</h2>
            {concepts.length ? (
              <div className="concepts">
                {concepts.map((c) => (
                  <button
                    key={c.term}
                    aria-pressed={active === c.term}
                    onClick={() => setActive(active === c.term ? null : c.term)}
                  >
                    {c.term}
                  </button>
                ))}
              </div>
            ) : (
              <p className="empty">This note is too short to pick out concepts.</p>
            )}
            <h2>Read next</h2>
            {sources}
          </aside>
        )}
      </div>
    </article>
  )
}
