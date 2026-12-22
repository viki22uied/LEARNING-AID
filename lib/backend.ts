import "server-only"
import { NextResponse, type NextRequest } from "next/server"

const BACKEND = process.env.BACKEND_BASE_URL || "http://127.0.0.1:8000"

/** Pass a request on to the backend. The backend enforces limits and validates input. */
export async function forward(
  request: NextRequest,
  path: string,
  init: RequestInit & { duplex?: "half" } = {},
  timeoutMs = 15_000,
) {
  const headers = new Headers(init.headers)
  // The last entry was added by this server, so a visitor cannot fake it.
  const visitor = request.headers.get("x-forwarded-for")?.split(",").pop()?.trim()
  if (visitor) headers.set("X-Forwarded-For", visitor)
  try {
    const response = await fetch(BACKEND + path, {
      ...init,
      headers,
      cache: "no-store",
      signal: AbortSignal.timeout(timeoutMs),
    })
    return new NextResponse(response.body, {
      status: response.status,
      headers: { "Content-Type": response.headers.get("Content-Type") ?? "application/json" },
    })
  } catch (error) {
    console.error("Backend request failed", path, error)
    return NextResponse.json({ detail: "The backend is unavailable" }, { status: 502 })
  }
}
