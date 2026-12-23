# Countersign

**AI agents that process supplier invoices, and stop for a human signature before anything risky.**

> Status: phases 1 to 3 of 10 are done. Invoices can be read, checked, matched and sent through the policy gate. The Planner, Investigator and Reviewer agents and the web app are not built yet.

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

## What works today

- An Extractor that reads PDFs and scans with Gemini, then checks the reading: values must be printed in the PDF, and scans are read twice
- Three-way match of invoice, purchase order and delivery receipt
- Approvals tied to a fingerprint of the exact action, with expiry
- One payment per case, even with simultaneous requests
- An audit log that the database refuses to change
- 88 labelled test invoices, including poor scans, duplicates, changed bank details and 12 prompt injections

No reading accuracy has been measured yet, so none is shown.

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
