import { safeUrl } from "@/lib/text"
import type { Resource } from "@/lib/types"

interface Props {
  resources: Resource[]
  saved: Resource[]
  onToggleSaved: (resource: Resource) => void
}

export function Sources({ resources, saved, onToggleSaved }: Props) {
  return (
    <ul className="sources">
      {resources.map((r) => {
        const isSaved = saved.some((s) => s.id === r.id)
        return (
          <li key={r.id}>
            <h3>
              <a href={safeUrl(r.url)} target="_blank" rel="noopener noreferrer">
                {r.title}
              </a>
            </h3>
            <p>{[r.source, r.type, r.difficulty_level].filter(Boolean).join(", ")}</p>
            {(r.snippet || r.description) && (
              <p className="excerpt">{r.snippet || r.description}</p>
            )}
            <p>
              Licence:{" "}
              {safeUrl(r.license.url) ? (
                <a href={safeUrl(r.license.url)} target="_blank" rel="noopener noreferrer">
                  {r.license.type}
                </a>
              ) : (
                r.license.type
              )}
              . Credit: {r.license.attribution}
            </p>
            <button
              className="link-button"
              aria-pressed={isSaved}
              aria-label={`${isSaved ? "Remove" : "Save"} ${r.title}`}
              onClick={() => onToggleSaved(r)}
            >
              {isSaved ? "Remove from saved" : "Save"}
            </button>
          </li>
        )
      })}
    </ul>
  )
}
