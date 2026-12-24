# Countersign: instructions for coding agents

Read `PROJECT_BRIEF.md` first. All phases are built. It is live, and first real measurements are in `apps/api/results/`. Each push to main redeploys.

- All writes go through `service.execute`. Never add another way to pay, email or change a vendor.
- The policy engine stays pure: no database, no clock, no model calls.
- Facts for the gate come from our records, never from a model's claim.
- Every policy rule needs a test. `test_every_rule_has_a_test` enforces this. Change `version` in `policy.yaml` when a rule changes.
- Models copy text; `agents/reading.py` converts and checks it. Tests use `FakeModel`, never a real key.
- Agents get a `Meter`, never a raw model. Investigator tools are read-only. The Reviewer must not see findings.
- Graph state must stay plain JSON, because it is saved after every step.
- A person's decision is saved first and the graph resumes second (`desk.py`). Keep that order.
- `synth/scripted.py` is the demo's stand-in for the AI. The site must always say when it is used.
- Web app: colours, radii and motion come from `app/globals.css` and `components/ui.tsx`. Indigo is for actions, red for stopped or unsafe, amber for waiting, green for safe. Motion must show a change of state, and must respect reduced motion.
- Money is an integer number of paise. Pass `now` in; do not read the clock inside logic.
- Never tune on `held_out` cases. Never write a benchmark number that was not measured.
- Before committing, in `apps/api`: `uv run ruff check . && uv run mypy && uv run pytest`. In `apps/web`: `npm run types && npm run build`, and `npm run e2e` with the API running.
- Update `INTERVIEW_NOTES.md` after each phase. No co-author trailer on commits.
