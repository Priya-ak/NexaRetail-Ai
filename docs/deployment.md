# Deploying: Supabase + Render + Vercel

Not yet performed on the real services (it needs your accounts). The backend start command (migrate, then serve) was smoke-tested locally; the PostgreSQL path was tested on a local PostgreSQL 16. Free-plan limits: see [free-resource-guide.md](free-resource-guide.md).

**Vercel Hobby is for non-commercial personal use only.** If you will charge customers, use a paid Vercel plan or another host.

## 1. Database - Neon (recommended) or Supabase
**Neon:** create a project at neon.com (pick the region nearest your Render region), then **Connect** and copy the connection string (use the *pooled* one if offered; it must include `sslmode=require`). Paste it as `DATABASE_URL` on Render. Neon suspends idle compute after 5 minutes and wakes on the next query, so the first request after idle is a little slower; the app recycles connections to cope with this. The rest of this section is the Supabase alternative.

1. Create a project (free plan). Save the database password.
2. Project **Connect** > copy the **pooled / transaction** connection string (port 6543, host `...pooler.supabase.com`). Replace `[YOUR-PASSWORD]`. URL-encode special characters in the password.
3. Keep it secret: it only goes into Render's environment settings, never into git or the frontend.

## 2. Backend - Render
1. Push the repo to GitHub (private is fine).
2. Render > **New > Blueprint** and pick the repo (it reads `render.yaml`), or **New > Web Service** with: root directory `backend`, build `pip install -r requirements.txt`, start `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT`, plan Free.
3. Environment variables:

| Key | Value |
|---|---|
| `DATABASE_URL` | the Supabase pooled string |
| `JWT_SECRET` | long random value (the blueprint generates one) |
| `DEMO_MODE` | `false` (the app refuses to start with the default dev secret when this is false) |
| `FRONTEND_URL` | your Vercel URL, no trailing slash (CORS allow-list) |
| `GOOGLE_CLIENT_ID` | optional |
| `PYTHON_VERSION` | `3.12.3` |

4. After deploy open `https://<service>.onrender.com/health` - it should report `"database":"postgresql"`. The first start runs the migrations. The free service sleeps after about 15 minutes idle, so the first request afterwards is slow.

## 3. Frontend - Vercel
1. **Add New > Project**, import the repo, set **Root Directory** to `frontend` (framework: Next.js is detected).
2. Environment variable: `NEXT_PUBLIC_API_URL` = the Render URL (no trailing slash). It is baked in at build time, so redeploy after changing it.
3. Deploy. Then put the Vercel URL into Render's `FRONTEND_URL` and redeploy the backend, otherwise the browser blocks API calls (CORS). Preview deployments get different URLs and will be blocked unless you add them.

## 4. Google login (optional)
In Google Cloud Console add the Vercel URL under **Authorised JavaScript origins** of the OAuth client, and set the same client id as `GOOGLE_CLIENT_ID` on Render.

## 5. First data
- Do **not** run the demo seed in production.
- Register your business at `/register`.
- Optional platform admin (runs against the production database from your computer):
  ```bash
  cd backend
  set DATABASE_URL=<supabase string>
  python -m app.create_admin you@yourdomain.com
  ```
  It asks for a password (10+ characters).

## Known production gaps
- **Password reset does not work with `DEMO_MODE=false`**: the reset token is only shown in demo mode and there is no email sending. Reset passwords manually (or add an email provider) until this is built.
- Product images are saved on Render's disk and disappear on restart; use external storage before relying on images.
- Free-plan Supabase projects pause after inactivity and have no backups you can rely on; export your data regularly.
- Rate limiting is in memory (one process); tokens live in the browser's localStorage.
- See [technical-review.md](technical-review.md) for the full list.
