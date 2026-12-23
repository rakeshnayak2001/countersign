# Countersign: instructions for coding agents

Read `PROJECT_BRIEF.md` first. Phases 1 to 4 are done; phase 5 (pause, approve, edit, reject and resume with a Postgres checkpointer) is next.

- All writes go through `service.execute`. Never add another way to pay, email or change a vendor.
- The policy engine stays pure: no database, no clock, no model calls.
- Facts for the gate come from our records, never from a model's claim.
- Every policy rule needs a test. `test_every_rule_has_a_test` enforces this. Change `version` in `policy.yaml` when a rule changes.
- Models copy text; `agents/reading.py` converts and checks it. Tests use `FakeModel`, never a real key.
- Agents get a `Meter`, never a raw model. Investigator tools are read-only. The Reviewer must not see findings.
- Graph state must stay plain JSON, because phase 5 saves it.
- Money is an integer number of paise. Pass `now` in; do not read the clock inside logic.
- Never tune on `held_out` cases. Never write a benchmark number that was not measured.
- Before committing, in `apps/api`: `uv run ruff check . && uv run mypy && uv run pytest`.
- Update `INTERVIEW_NOTES.md` after each phase. No co-author trailer on commits.
