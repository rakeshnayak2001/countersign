# Putting Countersign online

Three parts: a database on Neon, the API on Render and the web app on Vercel. All three have free plans at the time of writing (December 2026). Check their current limits.

## 1. Database: Neon

1. Create a project at [neon.com](https://neon.com).
2. Copy the connection string. It starts with `postgresql://`.

Use a new, empty database. The demo wipes its own tables every day.

## 2. API: Render

1. At [render.com](https://render.com), choose **New > Blueprint** and pick this repository. It reads `render.yaml`.
2. Fill in two values:
   - `COUNTERSIGN_DATABASE_URL`: the Neon connection string
   - `COUNTERSIGN_WEB_ORIGINS`: `["https://YOUR-SITE.vercel.app"]`. Put a guess for now and correct it after step 3.
3. When it is live, open `https://YOUR-API.onrender.com/health`. It should say `ok`.

## 3. Web app: Vercel

1. Import the repository and set **Root Directory** to `apps/web`.
2. Add `NEXT_PUBLIC_API_URL` with the Render address, without a slash at the end.
3. Deploy, then put the real Vercel address into `COUNTERSIGN_WEB_ORIGINS` on Render.

## Good to know

- **The first visit can be slow.** A free Render service sleeps when nobody uses it and takes about a minute to wake. Open the site before an interview.
- **Scripted or real AI.** Without a key the demo is scripted and says so. To use Gemini, add `COUNTERSIGN_GEMINI_API_KEY` on Render. On the free tier Google may use what you send to improve its products, which is fine here because everything is fictional.
- **Spending.** `COUNTERSIGN_DAILY_COST_USD` (default 1.0) stops new AI work for the day, for all visitors together. Cases already running can go slightly over. Set a budget in Google's console too.
- **Visitor limits** use the address the host passes on. A determined person can get around them, so the daily limit is the real protection.
