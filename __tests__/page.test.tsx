import { cleanup, render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import Home from "@/app/page"

const resource = {
  id: "r1",
  title: "Photosynthesis",
  type: "article",
  url: "https://en.wikipedia.org/wiki/Photosynthesis",
  description: "How plants make sugar.",
  license: { type: "CC-BY-SA-4.0", url: "https://creativecommons.org/licenses/by-sa/4.0/", attribution: "Wikipedia" },
  source: "Wikipedia",
  difficulty_level: "beginner",
}
const text = "Chloroplasts capture light."
const analysis = {
  transcript: { text, language: "en", duration: 3, confidence: 0.71, segments: [{ text, start: 0, end: 3, confidence: 0.71 }] },
  concepts: [{ term: "chloroplasts", category: "Concept", relevance: 0.8 }],
  recommendations: [resource],
}
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })
let analyzeReply: () => Promise<Response>

beforeEach(() => {
  localStorage.clear()
  URL.createObjectURL = () => "blob:test"
  URL.revokeObjectURL = () => {}
  analyzeReply = async () => json(analysis)
  vi.stubGlobal("fetch", async (url: string) => {
    if (url === "/api/library") return json({ total_resources: 1234 })
    if (url === "/api/search") return json({ results: [resource] })
    return analyzeReply()
  })
})
afterEach(cleanup)

const upload = () =>
  userEvent.upload(screen.getByTestId("picker"), new File(["x"], "quantum.wav", { type: "audio/wav" }))

it("turns an upload into notes, and keeps notes and saved sources", async () => {
  render(<Home />)
  await screen.findByText(/1,234 open sources/)
  await upload()
  expect((await screen.findByText("Chloroplasts", { selector: "mark" })).textContent).toBe("Chloroplasts")
  screen.getByText(/71% average confidence/)
  await userEvent.click(screen.getByRole("button", { name: "Save Photosynthesis" }))
  await userEvent.click(screen.getByRole("button", { name: "Saved" }))
  screen.getByRole("link", { name: "Photosynthesis" })

  cleanup() // a page reload
  render(<Home />)
  await userEvent.click(screen.getByRole("button", { name: "History" }))
  await userEvent.click(screen.getByRole("button", { name: /^Chloroplasts/ }))
  screen.getByText("Chloroplasts", { selector: "mark" })
})

it.each([
  ["the backend is down", async () => json({ detail: "x" }, 502), /server isn't responding/],
  ["the file is not audio", async () => json({ detail: "This file could not be read as audio." }, 422), /could not be read/],
  ["the visitor is offline", async () => Promise.reject(new TypeError()), /offline/],
])("shows an error and no results when %s", async (_name, reply, message) => {
  analyzeReply = reply
  render(<Home />)
  await upload()
  await screen.findByText(message)
  expect(screen.queryByText("Key concepts")).toBeNull()
  expect(localStorage.getItem("learning-aid:notes")).toBeNull()
  screen.getByRole("button", { name: "Try this recording again" })
})

it("says so when a recording has no speech", async () => {
  analyzeReply = async () =>
    json({ transcript: { text: "", language: "en", duration: 1, confidence: 0, segments: [] }, concepts: [], recommendations: [] })
  render(<Home />)
  await upload()
  await screen.findByText(/No speech was found/)
  expect(screen.queryByText(/confidence/)).toBeNull()
})

it("searches the library", async () => {
  render(<Home />)
  await userEvent.click(screen.getByRole("button", { name: "Library" }))
  await userEvent.type(screen.getByRole("searchbox"), "plants{Enter}")
  await waitFor(() => screen.getByRole("link", { name: "Photosynthesis" }))
})
