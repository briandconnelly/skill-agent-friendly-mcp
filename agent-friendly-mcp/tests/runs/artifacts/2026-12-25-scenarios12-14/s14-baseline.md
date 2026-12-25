# Agent-friendliness audit: helpdesk 1.8.0

Scope: the two tools, their schemas, annotations, descriptions and the sample results. Capability summary, authentication and error payloads are out of scope, as stated.

## Verdict

The surface is tidy on the basics: stable names, titles, explicit defaults, `additionalProperties: false`, an idempotency story and a pagination story.
It has two serious defects that break the main workflow (find a ticket, read it, reply to it), plus smaller ones.

## High severity

### 1. `ticket_id` is missing from the default (summary) rows, but the only write tool requires it

- `helpdesk_reply_to_ticket` requires `ticket_id` (`^tkt_[0-9A-Z]{26}$`) and explicitly rejects the `reference` (HD-20418).
- The default `summary` rows carry only `reference`. `ticket_id` is not in the output schema's `required` list and appears only in `detail: "full"`.
- To reply, an agent must re-run the search with `detail: "full"`. That is the mode that returns the entire thread of every ticket on the page (see finding 2).
- A cheap, correct path to the follow-on call does not exist.
- Fix: always return `ticket_id` in every row, in every mode, and add it to `required`. Consider also accepting `reference` in the reply tool.
- The reply tool's `ticket_id` description should say where to get the id ("the `ticket_id` field of `helpdesk_list_tickets` rows").

### 2. `body` is unbounded, and `detail: "full"` is the only way to read a ticket

- The notes say `body` is the whole thread with no length limit. The median is about 3,000 characters and the maximum is 1.8 million. The sample shows 212,480 characters for a single ticket.
- A page holds up to 25 tickets, so one `full` call can in principle return tens of millions of characters. That is far beyond any agent's context window or any client's result limit.
- The tool's own "When to use" promises "read what a ticket says", but this is the only route, and no tool or resource reads a single ticket.
- There is no way to read less than the whole thread. There is no page-size parameter and no field bound (no `max_body_chars`, no offset, no per-message paging).
- Nothing in the output marks a body as cut, because nothing is cut. The existing `truncated` flag means something else: the 500-ticket result cap. Reusing it, or leaving it as the only truncation signal, would be ambiguous.
- Fix, in order of preference:
  - Add `helpdesk_get_ticket(ticket_id)`. It should return the thread as structured messages and paginate them (cursor, or `offset` plus `limit`). It should be read-only and idempotent.
  - Remove `body` from the list, or reduce it to a bounded snippet (for example 500 characters) with `body_length` and `body_truncated` per row. A separate field-level flag keeps `truncated` unambiguous.
  - If `full` stays, bound each body with a documented default (and a parameter to raise it, with a hard ceiling). Report `body_length`, `body_truncated` and a hint naming the tool or parameter that fetches the rest.
  - Add a `page_size` or `limit` input (default small, maximum 25) so an agent can cap the number of rows.

### 3. A destructive-ish external action with optional deduplication

- The reply tool sends an email-like message to a customer (`openWorldHint: true`, not idempotent, not reversible).
- `idempotency_key` is optional, and "Omitted means the server does not deduplicate". The description tells callers to pass the same key to retry safely, so the safe path depends on the agent remembering to opt in.
- A timeout followed by a retry without a key sends the customer a duplicate reply.
- Fix: make the key required, or generate one server-side and return it. Also state the key's format, length and lifetime (the schema gives none), and what happens if the same key arrives with different `reply_text`.
- Consider returning `sent_to` (the requester email) and a timestamp, so the agent can report accurately what happened.

## Medium severity

- **No single-ticket read.** An agent that holds a `ticket_id` (for example from the user) cannot look the ticket up. It must guess a `query` and page through results. Finding 2's `get_ticket` fixes this.
- **The two descriptions do not point at each other.**
  - The list tool should say the `ticket_id` is needed for replies, and that it appears in every row.
  - The reply tool should say to find tickets with `helpdesk_list_tickets` first and to confirm the content with the user before sending.
  - Neither description says when not to use the tool.
- **The truncation contract is thin.**
  - `has_more` and `truncated` are separate, but the output schema does not say that `next_cursor` is present exactly when `has_more` is true, or that `truncation_hint` is present exactly when `truncated` is true.
  - The hint names only `updated_since` and `query`. `status` and `requester_email` are narrower filters that could be named too.
  - Cursor expiry (10 minutes) is documented, which is good, but the recovery step (restart the search, optionally with `updated_since`) is not.
- **Output schema is loose.** `status` is a free string in the output but an enum on input. Fields have no descriptions (`reference` versus `ticket_id` is the key distinction and is only explained on the reply side). `reply_id` has no description.

## Low severity

- `query` semantics are vague: "words that must appear" does not say whether it is AND, whether it is case-insensitive, or whether it does stemming or phrase matching.
- The sort is "newest first" in the description. It does not say whether that is by `updated_at` (which the cursor suggests) or by creation time.
- `reply_text` format is unstated (plain text or markdown) and has no description. The 20,000 limit is enforced by schema but not explained.
- `updated_since` is described as "RFC3339 UTC", but the schema's `date-time` format also permits offsets. State whether offsets are rejected.
- The reply tool has no way to preview or check a draft. This is acceptable, but a `dry_run` option would help.

## What is already good

- Explicit defaults and the "omitted means" wording on every filter.
- `detail` returns the same tickets in the same order, so density never changes which rows come back.
- A reference-versus-id warning on the reply tool, and a regex on the id that fails fast.
- Honest annotations: `readOnlyHint` on the list tool; `openWorldHint` and `destructiveHint: false` with `idempotentHint: false` on the reply tool (accurate, though it argues for requiring the key).
- A documented cap, a truncation flag and a hint rather than silent cutting at 500 tickets.

## Priority order

1. Put `ticket_id` in every row.
2. Add `helpdesk_get_ticket` with a paginated, bounded body, and stop `full` from returning unbounded bodies.
3. Make idempotency mandatory or server-generated.
4. Cross-reference the descriptions and tighten the output schema.
