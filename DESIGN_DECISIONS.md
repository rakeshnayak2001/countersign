# Design decisions

**The gate is code, not a prompt.** A prompt can be argued with, and an invoice is written by a stranger. The gate is a pure function, so the same input always gives the same answer and every rule can be tested. *Cost:* it only knows the risks someone wrote down. Anything unlisted goes to a person.

**Unknown counts as risky.** A missing fact can trigger a rule that stops a payment, but can never satisfy a rule that allows one. *Cost:* more approvals when data is missing.

**Some floors are in code, not YAML.** No policy file can make a payment low risk or let bank details change without critical approval. A typo in a config file should not be able to cause fraud.

**An approval covers one exact action.** It stores a SHA-256 of the action. Change the amount or account and the approval no longer fits. The Reviewer's opinion is stored the same way, so an edited action counts as unreviewed.

**The gate runs again at the moment of payment.** An approval can be up to three days old. If a new risk has appeared since, or the policy version changed, the payment stops and goes back to a person.

**One payment per case, enforced by the database.** The idempotency key for a payment is the case, not the action, so an edited payment cannot become a second payment. Row locks put simultaneous requests in order, and unique constraints are the backstop. The vendor row is locked too, so two cases cannot both slip under the vendor's 7-day limit. *Cost:* part payments are not supported.

**Money is integer paise.** Floating point cannot represent most decimal amounts exactly.

**The audit log is append-only through a trigger.** This stops application bugs and careless edits. It does not stop a database administrator, who can disable the trigger. Hash-chaining the rows would make that visible, and is a possible next step.

**Test labels come from how a case was built, not from the gate.** Otherwise the test would only prove that the gate agrees with itself.

## Known limits

- Duplicates are found by the same vendor tax ID plus either the same number, or the same order and total within 30 days. A duplicate sent under a different tax ID is caught only by the other rules.
- An order billed in several partial invoices is not tracked across invoices yet.
- Tax is a flat 18%, and there is one currency.
- There is no login yet, so `decided_by` is only a name.
