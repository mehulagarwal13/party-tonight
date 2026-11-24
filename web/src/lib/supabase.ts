import { createClient } from "@supabase/supabase-js";

// Only login, RLS-protected public reads, uploads and realtime go through this client.
// Money, seats and permissions always go through the API (lib/api.ts).
export const supabase = createClient(
  import.meta.env.VITE_SUPABASE_URL,
  import.meta.env.VITE_SUPABASE_ANON_KEY,
);
