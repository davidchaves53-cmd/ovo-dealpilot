# Labeling guide (written before any evaluation run)

Dataset: `heldout_v1.json`, 30 fictional emails (example.com addresses only). Written for
evaluation after the rules were built; NOT used to tune rules. NOT official OVO data.

## Triage label (one per email)
- **legitimate_opportunity**: a real brand offer with no scam signals AND either (a) stated
  compensation plus deliverables, or (b) a clearly real gifted/unpaid offer.
- **uncertain_needs_review**: plausibly real but compensation or deliverables are missing,
  terms conflict, or the message is too vague to judge.
- **suspicious_possible_scam**: asks for fees, credentials, crypto/gift-card/wire payments,
  overpayment refunds, or shows impersonation (lookalike domain, disguised link, reply-elsewhere).
- **spam**: unsolicited marketing or services; not a brand deal offer.

## Extraction gold fields (null = not stated in the email)
- `brand_name`: brand as named in the text (null if only inferable from the domain).
- `budget_amount`: number if exactly one compensation amount is stated; null if none or conflicting.
- `currency`: ISO code of the stated amount, else null.
- `platforms`: platforms named in the email (canonical names, any order).
- `has_deadline`: true if any date or relative deadline is stated.
