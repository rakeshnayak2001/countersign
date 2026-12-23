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

**The model copies, code converts.** The model returns `1,23,456.00` exactly as printed, and Python turns it into paise. An unclear amount such as `1.234,50` is refused, not guessed.

**Every reading is checked.** In a digital PDF, each copied value must appear in the PDF's own text, which catches both misreadings and a model that was tricked into lying. A scan has no text, so it is read twice and both readings must agree. A failed check does not discard the invoice, but a person must approve it. *Cost:* scans need two model calls, and the same mistake made twice would pass this check. The order match, the arithmetic and the account on file are the next lines of defence.

**The model's confidence can only add caution.** Models are often confidently wrong, so high confidence never unlocks anything.

**The Matcher has no model in it.** The brief calls it an agent, but comparing numbers has one right answer. Plain code is free, instant and testable.

**Payments use the account on file, never the one on the invoice.** Even if every check failed, an invoice cannot redirect the money.

**Default model: `gemini-3.1-flash-lite`.** Google lists it with a free tier and PDF input. It is one setting, so the benchmark can compare others.

**Code finds the issues; the Planner orders them.** The Planner can add steps and choose questions, but any issue it leaves out is added back. So a tricked or lazy Planner cannot skip a check. It also runs after matching rather than first, because there is nothing to plan until something is wrong. A clean PDF costs two model calls.

**The Investigator must show evidence.** It has to cite records it was actually shown. A firm answer with missing or invented references is downgraded to "unclear". Its tools run in a read-only transaction, and the vendor is fixed by code.

**The Reviewer has to prove it looked.** It copies the invoice number, total and bank account from the document itself, and code compares them. It is not told what the other agents found, so it cannot just agree. *Cost:* a second model call that reads the document, for every case.

**Agents choose advice, not permission.** Findings change what is recommended and which action is proposed. They are not facts for the gate. In the tests, a team that agrees with everything still cannot pay any of the 68 risky invoices without a person.

**One reread, not many.** Reading until two answers agree would make the check meaningless.

**Tools are chosen through structured output, not a provider's tool-calling API.** Any model that can return JSON works, and the loop and its limits stay in our code. *Cost:* one tool per turn.

**Limits are checked before each call.** A case can go over by at most one call, and then goes to a person.

**The decision is saved first, and the graph resumes second.** If the server dies in between, startup finds the saved approval and carries on. A test kills a separate process after it pauses, then approves two days later. Another dies right after paying, and nothing is paid twice.

**One database lock per case.** It disappears by itself if a worker dies, so no case stays locked. *Cost:* it holds one database connection while a case runs.

**Questions do not use up the case's budget.** Each has a small allowance of its own, up to five per case, so a person can always ask before deciding.

**The three setups are measured on the same invoices.** The single agent gets the same policy, in its prompt, and the same records. It has no gate, because that is how most agents are built. So a difference between it and the full team comes from the gate and the team together. The no-reviewer setup shows what the Reviewer adds.

**The demo is scripted without a key, and says so.** A working demo that is honest about its AI is more useful than one that breaks when a quota runs out.

**Server-Sent Events, not WebSockets.** Updates only go one way. The browser reads the audit log as it grows, so the live view and the replay use the same record.

## Known limits

- A PDF can hide text that a person cannot see, and the page check would accept it. The payment still goes to the account on file.
- Dates such as 03/04/2026 are read day first.

- Duplicates are found by the same vendor tax ID plus either the same number, or the same order and total within 30 days. A duplicate sent under a different tax ID is caught only by the other rules.
- An order billed in several partial invoices is not tracked across invoices yet.
- Tax is a flat 18%, and there is one currency.
- There is no login, so every decision is recorded as "demo visitor". A real version needs accounts, and a second approver for critical actions.
- Emails to vendors are not followed up. A case stays "asked the vendor".
