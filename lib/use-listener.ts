"use client"
import { useCallback, useEffect, useRef, useState } from "react"
import type { Concept, Resource } from "./types"

const WS_URL = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000"
const CHUNK_MS = 2500
const TYPES = [
  ["audio/webm;codecs=opus", "webm"],
  ["audio/ogg;codecs=opus", "ogg"],
  ["audio/mp4", "mp4"],
] as const

export interface LiveState {
  text: string
  concepts: Concept[]
  resources: Resource[]
}

const EMPTY: LiveState = { text: "", concepts: [], resources: [] }

async function toBase64(blob: Blob): Promise<string> {
  const bytes = new Uint8Array(await blob.arrayBuffer())
  let binary = ""
  for (let i = 0; i < bytes.length; i += 0x8000)
    binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000))
  return btoa(binary)
}

/**
 * Records the microphone and streams it for live results. The recording is also kept whole and
 * handed over at the end, so a dropped live connection never loses the note.
 */
export function useListener(onRecorded: (file: File) => void) {
  const [listening, setListening] = useState(false)
  const [seconds, setSeconds] = useState(0)
  const [live, setLive] = useState<LiveState>(EMPTY)
  const [liveLost, setLiveLost] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const recorder = useRef<MediaRecorder | null>(null)

  useEffect(() => {
    if (!listening) return
    const timer = setInterval(() => setSeconds((s) => s + 1), 1000)
    return () => clearInterval(timer)
  }, [listening])

  useEffect(
    () => () => {
      const active = recorder.current
      if (!active) return
      active.onstop = null
      active.stream.getTracks().forEach((track) => track.stop())
    },
    [],
  )

  const start = useCallback(async () => {
    setError(null)
    const type = TYPES.find(([mime]) => window.MediaRecorder?.isTypeSupported(mime))
    if (!type || !navigator.mediaDevices) {
      setError("This browser can't record audio. Upload a recording instead.")
      return
    }
    let stream: MediaStream
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    } catch {
      setError("Microphone access is blocked. Allow it in your browser, or upload a recording.")
      return
    }
    setLive(EMPTY)
    setLiveLost(false)
    setSeconds(0)

    const socket = new WebSocket(`${WS_URL}/api/v1/recommendations/stream`)
    socket.onmessage = (event) => {
      const message = JSON.parse(event.data)
      if (message.type === "error") setLiveLost(true)
      if (message.type !== "live_update") return
      const { transcript, concepts, recommendations } = message.data
      setLive((old) => ({
        text: transcript.text || old.text,
        concepts: concepts.length ? concepts : old.concepts,
        resources: recommendations.length ? recommendations : old.resources,
      }))
    }
    socket.onerror = () => setLiveLost(true)

    const [mimeType, format] = type
    const active = new MediaRecorder(stream, { mimeType })
    const pieces: Blob[] = []
    let queue = Promise.resolve() // keeps the pieces in order
    active.ondataavailable = ({ data }) => {
      if (!data.size) return
      pieces.push(data)
      const all = pieces.length
      queue = queue.then(async () => {
        if (socket.readyState === WebSocket.CONNECTING)
          await new Promise((done) => {
            socket.addEventListener("open", done, { once: true })
            socket.addEventListener("error", done, { once: true })
          })
        const audio_data = await toBase64(pieces[all - 1])
        if (socket.readyState !== WebSocket.OPEN) return
        socket.send(
          JSON.stringify({ type: "audio_chunk", data: { audio_data, format, is_final: false } }),
        )
      })
    }
    active.onstop = () => {
      stream.getTracks().forEach((track) => track.stop())
      socket.close()
      recorder.current = null
      setListening(false)
      const plain = mimeType.split(";")[0]
      onRecorded(new File(pieces, `recording.${format}`, { type: plain }))
    }
    recorder.current = active
    active.start(CHUNK_MS)
    setListening(true)
  }, [onRecorded])

  const stop = useCallback(() => recorder.current?.stop(), [])

  return { listening, seconds, live, liveLost, error, start, stop }
}
