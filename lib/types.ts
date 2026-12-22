export interface Segment {
  text: string
  start: number
  end: number
  confidence: number
}

export interface Transcript {
  text: string
  language: string
  duration: number
  confidence: number
  segments: Segment[]
}

export interface Concept {
  term: string
  category: string
  relevance: number
}

export interface Resource {
  id: string
  title: string
  type: "document" | "video" | "article" | "course"
  url: string
  description: string
  license: { type: string; url: string | null; attribution: string }
  source: string
  difficulty_level: "beginner" | "intermediate" | "advanced" | null
  relevance_score?: number
  snippet?: string
}

export interface Note {
  id: string
  title: string
  createdAt: string
  transcript: Transcript
  concepts: Concept[]
  resources: Resource[]
}

export interface Filters {
  resource_type: string
  difficulty: string
  license: string
}
