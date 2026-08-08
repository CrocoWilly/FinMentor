// Session refresh + route guard for Next.js middleware. Supabase stores the session in
// cookies; this reads them, refreshes the token when needed, and writes any updated cookies
// back onto the response so the browser stays logged in.
import { createServerClient } from "@supabase/ssr";
import { NextResponse, type NextRequest } from "next/server";

// Routes reachable without a session. Everything else requires login.
const PUBLIC_PATHS = ["/login", "/auth"];

export async function updateSession(request: NextRequest): Promise<NextResponse> {
  const response = NextResponse.next({ request });

  const supabase = createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
    {
      cookies: {
        getAll() {
          return request.cookies.getAll();
        },
        setAll(cookiesToSet) {
          for (const { name, value, options } of cookiesToSet) {
            response.cookies.set(name, value, options);
          }
        },
      },
    },
  );

  const {
    data: { user },
  } = await supabase.auth.getUser();

  const path = request.nextUrl.pathname;
  const isPublic = PUBLIC_PATHS.some((p) => path.startsWith(p));

  // Gate 1: no session and heading somewhere protected → login.
  if (!user && !isPublic) {
    return NextResponse.redirect(new URL("/login", request.url));
  }
  // Already logged in but sitting on /login → send into the app.
  if (user && path === "/login") {
    return NextResponse.redirect(new URL("/", request.url));
  }

  return response;
}
