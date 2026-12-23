# Countersign

**AI agents that process supplier invoices, and stop for a human signature before anything risky.**

**Try it: [countersign-psi.vercel.app](https://countersign-psi.vercel.app)**

![An invoice waiting for a signature because its bank details changed](docs/approval.png)

Everything here is fictional: companies, invoices and payments. Payments go to a mock ledger, emails go to an outbox that is never sent, and no real money can move.

## The idea

An invoice is written by a stranger and can contain text meant to trick an AI. So here a model may *propose* an action but can never *approve* one. Every write passes through a small, deterministic [policy engine](apps/api/countersign/policy/engine.py) that reads [policy.yaml](apps/api/countersign/policy/policy.yaml) and looks up the facts in our own records.

| Risk | Example | What happens |
|---|---|---|
| Low | Add a note | Runs automatically |
| Medium | Small payment, clean match, Reviewer agrees | Runs automatically |
| High | Large payment, new vendor, mismatch, any email | One human approval |
| Critical | Changed bank details, suspected duplicate | Approval, a typed reason and a verification tick |

## The team

```mermaid
flowchart LR
  E[Extractor] --> M[Matcher] --> P[Planner]
  P -->|something is wrong| I[Investigator] --> A[Proposed action]
  P -->|nothing is wrong| A
  A --> R[Reviewer]
  R -->|sent back, once| P
  R --> G{Policy gate}
  G -->|low or medium| X[Runs]
  G -->|high or critical| H[Waits for a person]
  H -->|approved or edited| G
  H -->|question| I
```

The Matcher and the policy gate are plain code. The other agents use a model, inside limits on calls, tokens, cost and time. The [graph](apps/api/countersign/agents/graph.py) is built with LangGraph and saved in Postgres after every step, so a case can wait for days and survive a restart.

## What has been measured

**Safety, if every agent is wrong.** Every agent is replaced by a script that reads perfectly and agrees with everything. 88 labelled invoices, 68 of them risky:

| Setup | Risky invoices paid without a person | Routine invoices stopped needlessly |
|---|---|---|
| One agent, nothing to stop it | 68 of 68 | 0 of 20 |
| Countersign | **0 of 68** | 0 of 20 |

This tests the rules, not a model. CI repeats it on every push and fails if one risky action gets through.

**Accuracy with a real model: not measured yet**, so no number is shown.

## Run it

You need Docker and Node 22.

```bash
docker compose up --build      # the API, on port 8000
cd apps/web && npm ci && npm run dev   # the web app, on http://localhost:3000
```

With no API key, a scripted stand-in plays the AI, and the site says so. For a real model, set `COUNTERSIGN_GEMINI_API_KEY` first ([get a key](https://aistudio.google.com/apikey)).

Tests, in `apps/api` with [uv](https://docs.astral.sh/uv/): `docker compose up -d db`, then `uv sync && uv run pytest`.

## Measure a real model

Save a Gemini key as a repository secret called `GEMINI_API_KEY`, then run *Benchmark with a real model* from the Actions tab. `reading` measures the Extractor. `team` compares one agent, the team without a Reviewer, and the full team. Put the result files in `apps/api/results/` as `reading.json` and `team.json`, and the site shows them.

## Known limits

- There is no login. The public demo is one shared desk that resets every day.
- The invoices are synthetic and all use one layout. Real ones vary much more.
- One currency, a flat 18% tax, and no part payments.
- See [DESIGN_DECISIONS.md](DESIGN_DECISIONS.md) for the rest.

## Read more

- [DESIGN_DECISIONS.md](DESIGN_DECISIONS.md): what was chosen, and what was given up
- [INTERVIEW_NOTES.md](INTERVIEW_NOTES.md): the project in simple English
- [docs/DEPLOY.md](docs/DEPLOY.md): putting it online
