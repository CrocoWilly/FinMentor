// Runs before every matched request (Next.js 16 renamed the "middleware" convention to
// "proxy"). Gate 1 (has a session?) lives here; gate 2 (has a profile?) is handled inside
// the app by a profile query, because it needs a call to our backend and is cleaner as
// data-loading than as edge middleware.
import { type NextRequest } from "next/server";

import { updateSession } from "@/lib/supabase/middleware";

export async function proxy(request: NextRequest) {
  return updateSession(request);
}

export const config = {
  // Skip Next internals and static assets; guard everything else.
  matcher: ["/((?!_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|jpeg|gif|webp)$).*)"],
};
