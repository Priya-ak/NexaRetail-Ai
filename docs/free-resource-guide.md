# Free resources and hosting

Everything needed to develop and demo is free and open source: Python, FastAPI, SQLAlchemy, Alembic, openpyxl, PyJWT, pytest, Node.js, Next.js, Tailwind, Recharts, Playwright, SQLite. No paid API, no payment gateway, no Docker, Redis or Celery.

## Local (recommended)
Backend on SQLite + frontend dev server (see README). Works offline.

## Hosted demo - **not deployed by me**
Deployment needs your own provider accounts and credentials, so it was not performed. The steps below are untested on the real services; the PostgreSQL path itself was tested locally (migrations, seed and the full test suite on PostgreSQL 16 via `backend/scripts/pg_check.py`).

Limits below come from a web search on 2026-11-09, mostly third-party summaries plus provider docs. **Free plans change - confirm on the provider pages before relying on any number.**

| Part | Option | Limits found | Source |
|---|---|---|---|
| Frontend | Vercel Hobby | Non-commercial personal use only (commercial use needs Pro); reported 100 GB fast data transfer and 1M edge requests / month; when exceeded you wait until the 30-day window resets | [Vercel fair use](https://vercel.com/docs/limits/fair-use-guidelines), [Hobby plan](https://vercel.com/docs/plans/hobby-plan) |
| Backend | Render free web service | Spins down after 15 min without traffic (cold start up to about a minute); 750 free instance hours / workspace / month; ephemeral filesystem (uploads and SQLite are lost on restart); may be restarted or suspended at any time | [Render free docs](https://render.com/docs/free) |
| Database | Supabase free | 500 MB database, 5 GB egress, 1 GB file storage, 2 active projects; projects pause after about 7 days of inactivity | [Supabase pricing](https://supabase.com/pricing.md) (pause rule from third-party sources) |
| Alt. database | Render free Postgres | Expires 30 days after creation (one source says 90; check) - not suitable for persistent business records | [Render free docs](https://render.com/docs/free) |

Consequences for this app: use Supabase (or other external PostgreSQL), never SQLite or `uploads/` on Render; expect a slow first request after idle; keep the demo non-commercial on Vercel Hobby. Do not enable paid upgrades; do not treat trial credits as free tier.

## Deploy steps
1. Create the Supabase project; copy the pooled connection string.
2. Backend host env: `DATABASE_URL` (add `?sslmode=require` if needed), `JWT_SECRET` (random), `DEMO_MODE=false`, `FRONTEND_URL`; build with `pip install -r requirements.txt psycopg2-binary`; start `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
3. From `backend/`: `alembic upgrade head`, then optionally `python -m app.seed` for demo data.
4. Frontend host: set `NEXT_PUBLIC_API_URL` to the backend URL, build with `npm run build`.
