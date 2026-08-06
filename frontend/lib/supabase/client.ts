// Supabase browser client. Handles the whole login flow (Google/email), stores the
// session, and refreshes the access token before it expires — none of which we implement
// ourselves. The backend never sees these; it only verifies the JWT this client hands us.
//
// Values are public by design: the anon key is a client-side identifier, and RLS is not
// what protects our data (ownership is enforced in the backend — ADR-0010).
import { createBrowserClient } from "@supabase/ssr";

const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL;
const supabaseAnonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;

if (!supabaseUrl || !supabaseAnonKey) {
  // Fail loudly at startup rather than mysteriously at login time.
  throw new Error(
    "Missing NEXT_PUBLIC_SUPABASE_URL / NEXT_PUBLIC_SUPABASE_ANON_KEY — see .env.local.example",
  );
}

export function createClient() {
  return createBrowserClient(supabaseUrl!, supabaseAnonKey!);
}
