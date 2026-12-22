"use client"
import { useCallback, useEffect, useRef, useState, type DragEvent } from "react"
import { Library } from "@/components/library"
import { Sources } from "@/components/sources"
import { Marked, StudySheet } from "@/components/study-sheet"
import { analyzeAudio, librarySize } from "@/lib/client"
import { useStoredList } from "@/lib/storage"
import { clock, noteTitle } from "@/lib/text"
import type { Note, Resource } from "@/lib/types"
import { useListener } from "@/lib/use-listener"

const VIEWS = ["New note", "Library", "Saved", "History"] as const
type View = (typeof VIEWS)[number]
const MAX_HISTORY = 50

export default function Home() {
  const [view, setView] = useState<View>("New note")
  const [note, setNote] = useState<Note | null>(null)
  const [audio, setAudio] = useState<{ url: string; file: File } | null>(null)
  const [working, setWorking] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [dropping, setDropping] = useState(false)
  const [size, setSize] = useState<number | null>(null)
  const [history, updateHistory] = useStoredList<Note>("notes")
  const [saved, updateSaved] = useStoredList<Resource>("saved")
  const picker = useRef<HTMLInputElement>(null)

  useEffect(() => {
    librarySize().then(setSize, () => setSize(null))
  }, [])
  useEffect(() => () => void (audio && URL.revokeObjectURL(audio.url)), [audio])

  const analyze = useCallback(
    async (file: File) => {
      setView("New note")
      setNote(null)
      setError(null)
      setWorking(true)
      setAudio({ url: URL.createObjectURL(file), file })
      try {
        const { transcript, concepts, recommendations } = await analyzeAudio(file)
        const now = new Date()
        const made: Note = {
          id: crypto.randomUUID(),
          title: transcript.text ? noteTitle(concepts, now) : "Nothing heard",
          createdAt: now.toISOString(),
          transcript,
          concepts,
          resources: recommendations,
        }
        setNote(made)
        if (transcript.text && !updateHistory((old) => [made, ...old].slice(0, MAX_HISTORY)))
          setError("This note isn't in your history because your browser's storage is full.")
      } catch (e) {
        setError((e as Error).message)
      } finally {
        setWorking(false)
      }
    },
    [updateHistory],
  )
  const mic = useListener(analyze)

  const drop = (event: DragEvent) => {
    event.preventDefault()
    setDropping(false)
    const file = event.dataTransfer.files[0]
    if (file) void analyze(file)
  }
  const startOver = () => {
    setNote(null)
    setAudio(null)
    setError(null)
  }
  const renderSources = (resources: Resource[]) => (
    <Sources
      resources={resources}
      saved={saved}
      onToggleSaved={(r) => {
        const stored = updateSaved((old) =>
          old.some((s) => s.id === r.id) ? old.filter((s) => s.id !== r.id) : [r, ...old],
        )
        if (!stored) setError("Couldn't save that because your browser's storage is full.")
      }}
    />
  )
  const sourcesOr = (resources: Resource[], message: string) =>
    resources.length ? renderSources(resources) : <p className="empty">{message}</p>

  return (
    <>
      <header className="bar">
        <span className="brand">Learning Aid</span>
        <nav aria-label="Main">
          {VIEWS.map((name) => (
            <button
              key={name}
              aria-current={view === name ? "page" : undefined}
              disabled={mic.listening && name !== "New note"}
              onClick={() => {
                if (name === "New note" && view === name && !working && !mic.listening) startOver()
                setView(name)
              }}
            >
              {name}
            </button>
          ))}
        </nav>
      </header>
      <main>
        <div role="alert">
          {(error || mic.error) && (
            <p className="message">
              {error || mic.error}{" "}
              {error && audio && !note && !working && (
                <button className="link-button" onClick={() => analyze(audio.file)}>
                  Try this recording again
                </button>
              )}
            </p>
          )}
        </div>

        {view === "New note" && mic.listening && (
          <section>
            <div className="recorder">
              <h1 className="sr-only">Listening</h1>
              <span className="time" role="timer">{clock(mic.seconds)}</span>
              <button className="button stop" onClick={mic.stop}>Stop and make notes</button>
            </div>
            <div className="study">
              <div className="page">
                <p className="live-text" aria-live="polite">
                  {mic.live.text ? (
                    <Marked text={mic.live.text} concepts={mic.live.concepts} />
                  ) : (
                    <span className="meta">
                      {mic.liveLost
                        ? "Live results aren't available right now. You're still being recorded, and your notes will be made when you stop."
                        : "Start talking. Your words appear here after a few seconds."}
                    </span>
                  )}
                </p>
              </div>
              <aside className="side">
                <h2>Read next</h2>
                {sourcesOr(mic.live.resources, "Sources appear here as you mention concepts.")}
              </aside>
            </div>
          </section>
        )}

        {view === "New note" && !mic.listening && working && (
          <section className="working" role="status">
            <h1>Making your notes</h1>
            <p className="meta">Transcribing the recording, then finding concepts and sources. Long recordings take a few minutes.</p>
            <progress aria-label="Working" />
          </section>
        )}

        {view === "New note" && !mic.listening && !working && note && (
          <StudySheet
            key={note.id}
            note={note}
            audioUrl={audio?.url}
            sources={sourcesOr(note.resources, "The library has nothing close to these concepts yet.")}
          />
        )}

        {view === "New note" && !mic.listening && !working && !note && (
          <section
            className={`start ${dropping ? "dropping" : ""}`}
            onDragOver={(e) => {
              e.preventDefault()
              setDropping(true)
            }}
            onDragLeave={() => setDropping(false)}
            onDrop={drop}
          >
            <h1>
              Explain it out loud. Get back <mark>the key ideas</mark> and what to read next.
            </h1>
            <p>
              Record yourself or a lecture. You get a transcript, its main concepts, and sources you
              can use and share freely.
            </p>
            <div className="actions">
              <button className="button primary" onClick={mic.start}>Start recording</button>
              <button className="button" onClick={() => picker.current?.click()}>Upload a recording</button>
              <input
                ref={picker}
                type="file"
                accept="audio/*,.mp3,.wav,.m4a,.aac,.ogg,.webm,.flac"
                hidden
                data-testid="picker"
                onChange={(e) => {
                  const file = e.target.files?.[0]
                  e.target.value = ""
                  if (file) void analyze(file)
                }}
              />
            </div>
            <p className="fine">
              Up to 50 MB, or drop a file here.
              {size ? ` ${size.toLocaleString()} open sources in the library.` : ""}
            </p>
          </section>
        )}

        {view === "Library" && <Library renderSources={renderSources} />}

        {view === "Saved" && (
          <section className="narrow">
            <div className="list-head"><h1>Saved sources</h1></div>
            {sourcesOr(saved, "Nothing saved yet. Choose Save on any source to keep it here.")}
          </section>
        )}

        {view === "History" && (
          <section className="narrow">
            <div className="list-head"><h1>Your notes</h1></div>
            <p className="meta">Kept only in this browser, without the audio.</p>
            {history.length ? (
              <ul className="history">
                {history.map((n) => (
                  <li key={n.id}>
                    <button
                      className="open"
                      onClick={() => {
                        setAudio(null)
                        setError(null)
                        setNote(n)
                        setView("New note")
                      }}
                    >
                      <strong>{n.title}</strong>
                      <span className="meta">{new Date(n.createdAt).toLocaleString()}</span>
                    </button>
                    <button
                      className="link-button"
                      aria-label={`Delete ${n.title}`}
                      onClick={() => updateHistory((old) => old.filter((o) => o.id !== n.id))}
                    >
                      Delete
                    </button>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="empty">Your notes will be listed here once you make one.</p>
            )}
          </section>
        )}
      </main>
    </>
  )
}
