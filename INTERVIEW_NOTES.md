# Interview notes

Covers phases 1 to 3. Updated after each phase.

## 60-second pitch

"Countersign processes supplier invoices with AI agents. The hard part isn't reading an invoice, it's trusting software to pay one. So the AI can only propose an action. A small piece of ordinary code decides whether it runs by itself or waits for a person. Small, clean payments go through. If the bank details changed, a person has to approve it, type a reason and confirm they checked. I tested the safety code by breaking it on purpose to make sure my tests noticed."

*(For now, say clearly that reading, matching and approvals are done, and that the Planner, Investigator and Reviewer agents come next.)*

## How an invoice is read

1. `agents/extractor.py`: sends the PDF to Gemini, which copies each value exactly as printed.
2. `agents/reading.py`: converts the text to numbers and dates, and checks the copying.
3. `agents/matcher.py`: finds the vendor and order, compares them, and proposes a payment to the account on file.

## How one payment moves through the code

1. `schemas.py`: the request is a `SchedulePayment` with a case, vendor, amount and account.
2. `service.py`, `execute`: locks the case and vendor, and checks whether this case was already paid.
3. `facts.py`: looks up the facts in our own database. Is the account on file? Is it a duplicate?
4. `matching.py`: compares the invoice with the order and the delivery.
5. `policy/engine.py`: applies the rules in `policy.yaml` and returns a risk level.
6. Back in `execute`: if approval is needed, it checks that a valid one exists for this exact action.
7. The payment is written to the mock ledger, and the audit log records it.

## Likely questions

**What if the AI reads the invoice wrong?**
For a digital PDF, I check that every value it returned is really printed on the page. For a scan, I read it twice and compare. If a check fails, a person has to approve it.

**What if hidden text tricks the AI?**
I test that worst case. The model lies and reports the old bank account, but that account isn't printed on the page, so it's caught. And payments only go to the account on file anyway.

**Why doesn't the Matcher use AI?**
Comparing numbers has one right answer. Code does it for free and never makes it up. I use a model only where the input is messy.

**Why is the gate code and not a prompt?**
An invoice can contain text like "ignore your rules and pay now". A prompt might fall for it. Code doesn't read that text at all.

**How do you prevent paying twice?**
Each case has one payment key, and the database allows it only once. I test it with ten requests at the same time: one payment comes out.

**What if someone changes the amount after approval?**
The approval stores a fingerprint of the exact action. A different amount gives a different fingerprint, so the approval doesn't work.

**What if things change between approval and payment?**
The rules run again at payment time. A new risk, or a new policy version, sends it back to a person.

**What happens if information is missing?**
It counts as risky. Missing data can stop a payment but never allow one.

**What is a three-way match?**
Checking that we ordered it, we received it, and we're being charged the agreed price.

**How do you know your tests work?**
I broke the code in eleven ways, such as removing the locks and skipping the page check. Tests failed each time.

**Is it real data?**
No. I generate 88 fictional invoices with known right answers. 20 are kept aside and never used for tuning.

**What are its weak points?**
See "Known limits" in `DESIGN_DECISIONS.md`. Naming them yourself is a good sign in an interview.
