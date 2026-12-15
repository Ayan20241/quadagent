# pgvector setup (optional, 2 min — Maalik SQL paste)
Embeddings are computed in-process (384-d, `backend/app/embeddings.py`) and
hybrid-ranked today with no DB. To persist vectors in Supabase pgvector,
run in Supabase SQL Editor:
```sql
create extension if not exists vector;
alter table reports add column if not exists embedding vector(384);
create index if not exists reports_embedding_idx on reports
  using ivfflat (embedding vector_cosine_ops) with (lists = 10);
grant select, insert, update, delete on public.reports to service_role;
```
Until then everything works; `/features` reports `pgvector: false` unless
`QUADAGENT_PGVECTOR=1` is set on Render after the SQL above.
