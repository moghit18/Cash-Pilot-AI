# CashPilot AI
**Know your cash before it runs out.** Cash-flow planning for small businesses (INR).

FastAPI + SQLite backend, React + TypeScript + Tailwind + Recharts frontend, Gemini advisor.

## Run it
Needs Python 3.11+ and Node 22+.

```bash
cp .env.example .env                 # add GEMINI_API_KEY to enable the AI advisor
pip install -r backend/requirements.txt
cd frontend && npm ci && npm run build && cd ..
uvicorn app.main:app --app-dir backend --env-file .env
```
Open http://127.0.0.1:8000 and choose **Try the live demo**, or create an account.

Development: run the command above with `--reload`, and `npm run dev` in `frontend/` (port 5173).

## Test
```bash
pip install -r backend/requirements-dev.txt
cd backend && python -m pytest
# browser test, with the built app running:
pip install playwright && playwright install chromium && python scripts/e2e.py
```

## How the numbers work
- **Balance** = opening balance + income − expenses from the opening date to today.
- **Daily sales** = average `Sales` income over up to 28 days (or your override in Settings).
- **Typical daily expenses** = average over the same days, excluding invoice payments, recorded scheduled
  items and categories that have a repeating schedule.
- **Forecast** = balance, plus each day's sales, minus typical expenses, plus or minus open invoices,
  scheduled items and simulated purchases. No AI is involved.
- **Range** = daily sales ±15%. A scenario, not a probability.
- **Health score** (0–100): cash availability 25, expense-to-income 20, obligations 25, stability 15,
  receivables 15. Not a credit rating.
- **Unusual expense** = over 2× the category median and above mean + 2 standard deviations (5+ earlier entries).

## AI advisor and privacy
The server sends Gemini your question, recent chat turns and a summary of computed figures, **including
customer and supplier names and invoice numbers**. Rupee amounts in a reply that are not in that summary
are flagged; this check does not verify wording, dates or which figure an amount belongs to.
Without a key, or if the call fails, a labelled rule-based summary is shown.

## Security
PBKDF2 password hashing, hashed server-side session tokens in HttpOnly SameSite=Strict cookies, every query
scoped to the signed-in user, input validation, CSV size/row limits and formula-safe export, CSP and related
headers. CashPilot never initiates payments.

## Deploy

### Vercel frontend + Render API

Set the Vercel project's root directory to `frontend/` and use the Vite
framework preset. Deploy the API separately on Render from this repository's
`render.yaml`. After Render creates the service, set `VITE_API_URL` in the
Vercel project's Production environment to the API's public origin (for
example, `https://your-service.onrender.com`), then redeploy the frontend.
The API's `FRONTEND_ORIGINS` must exactly include
`https://cash-pilot-ai.vercel.app`; add any Vercel preview origins you intend
to use as comma-separated values. The cross-origin session cookie requires
`COOKIE_SAMESITE=none` and `COOKIE_SECURE=true`, already specified by the
Render Blueprint.

Render's free service filesystem is ephemeral. To keep accounts and financial
records across restarts and deploys, attach a persistent disk mounted at
`/data` (requires a Render plan that supports persistent disks); the Blueprint
sets `DATABASE_PATH=/data/cashpilot.db`.

The `Dockerfile` can also serve the API and UI together from one container:
```bash
docker build -t cashpilot .
docker run -p 8000:8000 -v cashpilot-data:/data -e GEMINI_API_KEY=... cashpilot
```
On Render, Railway, Fly.io or similar: deploy the Dockerfile, mount a persistent disk at `/data`, set the
variables from `.env.example`, and serve over HTTPS. Run **one instance** (SQLite and in-memory rate limits).
For a local Docker trial over plain HTTP add `-e COOKIE_SECURE=false`.

## Before real customers use it
No password reset or email verification; no automated backups; demo accounts are not cleaned up
(set `ENABLE_DEMO=false`); rate limits reset on restart and see the proxy's address unless forwarded IPs
are trusted; no schema migrations; lists are not paginated on the server.
