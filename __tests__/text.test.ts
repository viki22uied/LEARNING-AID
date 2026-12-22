import { describe, expect, it } from "vitest"
import { clock, highlight, noteTitle, safeUrl } from "@/lib/text"

describe("highlight", () => {
  it("marks whole words only and prefers the longer concept", () => {
    const parts = highlight("Neural networks learn. A network is not networks.", ["networks", "neural networks"])
    expect(parts.filter((p) => p.term).map((p) => p.text)).toEqual(["Neural networks", "networks"])
    expect(parts.map((p) => p.text).join("")).toBe("Neural networks learn. A network is not networks.")
  })
  it("treats concepts as text, not as patterns", () => {
    expect(highlight("C++ (a language)", ["c++", "(a"]).map((p) => p.text).join("")).toBe("C++ (a language)")
    expect(highlight("plain", [])).toEqual([{ text: "plain" }])
  })
})

it("formats times, titles and links", () => {
  expect([clock(0), clock(65.9), clock(3600)]).toEqual(["0:00", "1:05", "60:00"])
  const concept = (term: string) => ({ term, category: "Concept", relevance: 1 })
  expect(noteTitle([concept("cells"), concept("dna"), concept("rna")], new Date())).toBe("Cells, dna")
  expect(safeUrl("https://a.org")).toBe("https://a.org")
  expect(safeUrl("javascript:alert(1)")).toBeUndefined()
})
