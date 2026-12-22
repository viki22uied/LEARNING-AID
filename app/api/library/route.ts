import type { NextRequest } from "next/server"
import { forward } from "@/lib/backend"

export async function GET(request: NextRequest) {
  return forward(request, "/api/v1/resources/stats/overview")
}
