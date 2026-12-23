# Countersign

**AI agents that process supplier invoices, and stop for a human signature before anything risky.**

> Status: phases 1 to 4 of 10 are done. The full agent team works end to end with a scripted model in tests. It has not been measured with a real model yet, approvals cannot resume the graph yet, and there is no web app.

Everything here is fictional: companies, invoices and payments. Payments go to a mock ledger, and no real money can move.

## The idea

A model may *propose* an action. It can never *approve* one. Every write passes through a small, deterministic [policy engine](apps/api/countersign/policy/engine.py) that reads rules from [policy.yaml](apps/api/countersign/policy/policy.yaml):

| Risk | Example | What happens |
|---|---|---|
| Low | Add a note | Runs automatically |
| Medium | Small payment, clean match, Reviewer agrees | Runs automatically |
| High | Large payment, new vendor, mismatch, any email | One human approval |
| Critical | Changed bank details, suspected duplicate | Approval, a typed reason and a verification tick |

If a fact is unknown, it counts against the action. If no rule matches, a person decides.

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
```

The Matcher and the policy gate are plain code. The other agents use a model, inside limits on calls, tokens, cost and time.

## What works today

- An Extractor that reads PDFs and scans with Gemini, then checks the reading: values must be printed in the PDF, and scans are read twice
- A Planner, Investigator and Reviewer that work together in a [LangGraph graph](apps/api/countersign/agents/graph.py)
- Three-way match of invoice, purchase order and delivery receipt
- Approvals tied to a fingerprint of the exact action, with expiry
- One payment per case, even with simultaneous requests
- An audit log that the database refuses to change
- 88 labelled test invoices, including poor scans, duplicates, changed bank details and 12 prompt injections

No accuracy has been measured with a real model yet, so none is shown.

## Run it

```bash
docker compose up --build          # API on http://localhost:8000/docs
```

For development, with [uv](https://docs.astral.sh/uv/):

```bash
docker compose up -d db
cd apps/api
uv sync
uv run alembic upgrade head
uv run pytest
uv run python -m countersign.synth   # writes the invoices to data/invoices
```

## Measure reading accuracy

Get a [Gemini API key](https://aistudio.google.com/apikey), then either:

- **On GitHub:** save it as a repository secret called `GEMINI_API_KEY`, then run *Reading benchmark* from the Actions tab.
- **On your computer:** copy `.env.example` to `.env`, add the key, and run `uv run python -m countersign.evals.extraction`.

## Read more

- [DESIGN_DECISIONS.md](DESIGN_DECISIONS.md): what was chosen, and what was given up
- [INTERVIEW_NOTES.md](INTERVIEW_NOTES.md): the project in simple English
- [PROJECT_BRIEF.md](PROJECT_BRIEF.md): the full plan
