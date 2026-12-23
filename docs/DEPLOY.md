# Putting Countersign online

Everything runs on one Vercel account: two projects from this repository, and a Neon database that Vercel creates. All of it fits the free plans at the time of writing (December 2026).

1. **API.** Import the repository with **Root Directory** `apps/api`. Vercel finds FastAPI by itself.
2. **Database.** In the API project, open **Storage**, create a **Neon** database and connect it. Vercel sets `DATABASE_URL`. Pick a region close to the one in `apps/api/vercel.json`. Use a new, empty database: the demo wipes its own tables every day.
3. **Web app.** Import the repository again with **Root Directory** `apps/web`, and set `NEXT_PUBLIC_API_URL` to the API's address, without a slash at the end.
4. **Connect them.** In the API project, set `COUNTERSIGN_WEB_ORIGINS` to `["https://YOUR-SITE.vercel.app"]`, then redeploy both.
5. Open `https://YOUR-API.vercel.app/health`. It should say `ok`.

The API creates and updates its own tables when it starts.

## Good to know

- **The first visit can be slow** after a quiet spell, while the API and database wake up.
- **Scripted or real AI.** Without a key the demo is scripted and says so. To use Gemini, add `COUNTERSIGN_GEMINI_API_KEY` to the API project. On the free tier Google may use what you send to improve its products, which is fine here because everything is fictional.
- **Spending.** `COUNTERSIGN_DAILY_COST_USD` (default 1.0) stops new AI work for the day, for all visitors together. Cases already running can go slightly over.
- **Why work stays inside the request.** Serverless hosts may freeze a process after its last response. So starting a case answers at once and then holds the request open until the agents finish. If a server dies anyway, the next one to start picks the case up.
- **Any Docker host works too.** `apps/api/Dockerfile` needs only `COUNTERSIGN_DATABASE_URL` and `COUNTERSIGN_WEB_ORIGINS`.
