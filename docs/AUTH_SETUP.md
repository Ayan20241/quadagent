# Accounts setup (Maalik, ~2 min)
Frontend sign-in is built: **Continue with Google** button + email magic
link, both in the header Sign in panel. It activates when the
publishable key is exposed to the frontend build:
1. Supabase → Settings → API → copy **Project URL** and **Publishable key**
   (sb_publishable_… — safe in browsers, unlike the secret key).
2. Vercel → quadagent project → Settings → Environment Variables → add
   `VITE_SUPABASE_URL` = Project URL, `VITE_SUPABASE_ANON_KEY` = publishable key.
3. Supabase → Authentication → URL Configuration → Site URL:
   `https://quadagent.vercel.app` (so magic links return to the app).
4. Supabase SQL Editor (user ownership + private reports):
```sql
alter table reports add column if not exists user_id uuid;
alter table reports add column if not exists is_public boolean default true;
grant select, insert, update, delete on public.reports to service_role;
```
5. Redeploy frontend (any push). Sign-in button appears in the header;
   My Reports + private/public share toggle activate. Until then the UI
   shows "Accounts setup pending" and everything else works.
## Google sign-in (extra ~5 min, Maalik)
The button exists in the UI; it works once the Google provider is on:
1. Google Cloud Console → APIs & Services → Credentials → Create OAuth
   client ID → type **Web application**.
2. Authorized redirect URI: the callback Supabase shows in step 3
   (`https://<project-id>.supabase.co/auth/v1/callback`) — copy it from
   Supabase to be safe.
3. Supabase → Authentication → Providers → **Google** → Enable → paste
   the Client ID + Client Secret from Google → Save.
4. Also add `https://quadagent.vercel.app` under Supabase →
   Authentication → URL Configuration → Redirect URLs.
Then: quadagent.vercel.app → Sign in → Continue with Google.
