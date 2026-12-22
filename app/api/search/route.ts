import type { NextRequest } from "next/server"
import { forward } from "@/lib/backend"

export async function POST(request: NextRequest) {
  return forward(request, "/api/v1/resources/search", {
    method: "POST",
    body: await request.text(),
    headers: { "Content-Type": "application/json" },
  })
}
