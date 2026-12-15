# Accounts setup (Maalik, ~2 min)
Frontend sign-in (email magic link) is built. It activates when the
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
Google sign-in additionally needs Google provider enabled in
Supabase → Authentication → Providers (OAuth client) — optional.
