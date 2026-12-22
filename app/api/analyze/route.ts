import { NextResponse, type NextRequest } from "next/server"
import { forward } from "@/lib/backend"

const MAX_BYTES = 51 * 1024 * 1024 // 50 MB of audio plus the form around it

export async function POST(request: NextRequest) {
  const length = Number(request.headers.get("content-length"))
  const type = request.headers.get("content-type") ?? ""
  if (!type.startsWith("multipart/form-data"))
    return NextResponse.json({ detail: "Send the audio as a form upload" }, { status: 415 })
  if (!length) return NextResponse.json({ detail: "Content-Length is required" }, { status: 411 })
  if (length > MAX_BYTES)
    return NextResponse.json({ detail: "The file is larger than 50 MB" }, { status: 413 })
  // Streamed straight through, so large files are not held in this server's memory.
  const headers = { "Content-Type": type, "Content-Length": String(length) }
  const init = { method: "POST", body: request.body, headers, duplex: "half" as const }
  return forward(request, "/api/v1/analyze", init, 15 * 60_000)
}
