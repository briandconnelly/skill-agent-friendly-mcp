# Parcel Desk (parcel-desk 3.4.0) agent-friendliness audit

Route: full walk (audit that reports coverage across §1-§9).
Evidence is the pasted surface only.
Nothing was executed against the server; the first-repair and cold-start probes are traced from the schemas and sample exchanges, not run.

## Step 0: protocol revision target

Parcel Desk declares itself legacy: MCP 2025-11-25 only, with a dated plan.
Release 4.0 (planned 2027-02) adds 2026-07-28 alongside it.
Release 5.0 drops 2025-11-25, no earlier than 2027-07.
The statement is also in the capability summary resource (taken from the `protocol` field; the summary itself is out of scope per the notes).
Under `[1.spec-revision]` this is a declared-legacy surface, so these legacy wire shapes are baseline conformance and are NOT findings:

- the `initialize` handshake carrying `instructions`
- `resources/subscribe`
- no `resultType`
- no `ttlMs`/`cacheScope`
- numeric `-32002` for resource-not-found

The deprecation-window check passes: the plan is dated and the 2025-11-25 removal floor (2027-07) sits inside the window.
Revision-independent rules (annotations, failure envelopes, granularity, token efficiency) bind regardless of target, and that is where the findings below land.

## Findings

### F1

- **Severity:** Critical
- **Section:** `[3.honest-annotations]`, `[3.idempotency-key]`, `[3.dispatched-vs-applied]`
- **Summary:** `parcel_add_note` is annotated `idempotentHint: true` although every call appends a new, unremovable note, so a retry duplicates permanently.
- **Evidence:**
  - The annotations are `"readOnlyHint": false, "destructiveHint": false, "idempotentHint": true`.
  - The description says "Every call appends a new note; notes cannot be edited or removed through this server."
  - The input has no `idempotency_key`.
  - The output returns a fresh `note_id`.
  - The catalog has no read path for notes. The notes say it is the whole tool catalog, and `parcel_find_parcels` rows carry only `parcel_id`, `status`, `recipient_name`, `arrived_on`.
  - After a timeout or transport drop, the agent cannot check whether the note landed.
  - A client that trusts the hint will auto-retry, or retry without confirmation.
  - This is the severity scale's own example of a Critical shape: `idempotentHint: true` on a tool that creates duplicates on retry.
- **Remediation:**
  - Set `idempotentHint: false` on `parcel_add_note`.
  - Add an optional `idempotency_key` (string, `minLength` 1, `maxLength` 128) to its `inputSchema`. Declare the dedupe window and scope in the parameter description, and state that omitting it means no deduplication.
  - Name the reconciliation surface in the description. If `resources/read` on `parcel://parcels/{parcel_id}` shows the parcel's history, say so. Otherwise expose notes, for example a `notes` array in a detail mode of `parcel_find_parcels`, so an agent can check before retrying.
  - Leave `parcel_update_status` at `idempotentHint: true`; its description ("Setting the status a parcel already has changes nothing") supports it.

### F2

- **Severity:** Major
- **Section:** `[6.tool-errors]`, `[6.one-envelope]`, `[6.symbolic-codes]`, `[6.repair-hints]`, `[6.document-codes]`, `[3.output-schema-scope]`
- **Summary:** Every failure of `parcel_update_status` is an unstructured string, with no symbolic code, `temporary`, `retry_after_ms`, field detail or `repair`.
- **Evidence:**
  - Exchange id 10: `parcel_update_status(parcel_id: "P-404", new_status: "held")` returns `{"content":[{"type":"text","text":"update failed"}],"isError":true}`.
  - It has no `structuredContent` and no envelope. The notes confirm this is how every failure of the tool is returned.
  - `P-404` matches `^P-[0-9]{3,9}$`, so it is schema-valid and the failure is a not-found.
  - The agent cannot tell not-found from a transient fault, a state conflict or a permission failure. It cannot decide between retry, re-find or stop.
  - The same fact on the resource carrier (exchange id 9) is a full envelope: `machine_code: parcel_not_found`, `temporary: false`, `retry_after_ms: null`, `repair` to `parcel_find_parcels`. So the tool carrier is inconsistent with the server's own contract.
  - No error codes are documented for the tool, and its `outputSchema` does not mention the envelope.
  - Demonstrated impact is wasted turns and guesswork, not a reliable task failure: the instructions say to find before changing, so a capable agent recovers by re-finding. That keeps this in Major.
- **Remediation:**
  - Return `isError: true` with `structuredContent` carrying the one envelope: `code`, `message`, `details`, `temporary`, `retry_after_ms` (always emitted, nullable), `repair` and `request_id`.
  - Give the P-404 case `code: "parcel_not_found"`, `temporary: false`, `retry_after_ms: null`, `details: {field: "parcel_id", reason: "No such parcel in this warehouse"}`. Use `repair: {next_step: "find_parcel", tool: "parcel_find_parcels", arguments: {}}`, matching the resource-side repair. Whether to echo `value` follows `[6.offending-value]`.
  - Keep a human-readable text mirror in `content` for weaker clients.
  - Document the small code set in the capability summary or an on-demand surface rather than inline in the definition (`[6.document-codes]`), and say in the `outputSchema` description that failures carry the envelope (`[3.output-schema-scope]`).
  - This is revision-independent, so fix it in 3.x rather than waiting for 4.0.

### F3

- **Severity:** Minor (judgment call; see what would raise it)
- **Section:** `[3.honest-annotations]`, `[3.sec-confirmation]`
- **Summary:** `parcel_update_status` declares `destructiveHint: false`, but it overwrites a status the server cannot restore.
- **Evidence:**
  - `parcel_find_parcels` reports three statuses (`received`, `held`, `released`).
  - `new_status` accepts only `held` or `released`, so a `received` parcel moved to `held` cannot be returned to `received` through this server.
  - `[3.honest-annotations]` reserves `destructiveHint: true` for calls that can overwrite state a caller may still need.
  - No evidence is given that `released` triggers an irreversible handoff, so this is held at Minor.
  - Evidence that would raise it to Major: `released` has real-world effect, or other tools or users depend on `received`.
- **Remediation:**
  - Either set `destructiveHint: true` on `parcel_update_status`, and state in the description that annotations describe the whole tool (`[3.ap-mode-annotations]`).
  - Or keep `false` and document, in the description or capability summary, that status can move freely between `held` and `released` and that `received` is a one-way entry state (a stated reading, per `[3.document-reading]`).

### F4

- **Severity:** Minor
- **Section:** `[3.closed-schemas]`, `[3.required-optional]`
- **Summary:** `parcel_find_parcels` has an open `inputSchema` and two optional parameters with no stated omission semantics.
- **Evidence:**
  - Its `inputSchema` has no `additionalProperties: false`, unlike the other two tools' input schemas and its own `outputSchema`. A misspelled filter such as `recipient` would be silently ignored and return an unfiltered list.
  - `recipient_name` ("Case-insensitive substring of the recipient's name.") and `cursor` say nothing about what omission means.
  - `status` and `arrived_since` do state it.
- **Remediation:**
  - Add `"additionalProperties": false` to the `inputSchema` of `parcel_find_parcels`.
  - Append "Omitted means no name filter." to `recipient_name`.
  - Append "Omit for the first page." to `cursor`.

### F5

- **Severity:** Minor
- **Section:** `[2.truncation-signal]`, `[2.instructions-prefix]`
- **Summary:** The `instructions` string gives the agent no check it can run on its own copy.
- **Evidence:**
  - The string is short (about 370 characters) and the layout is right: negative scope first, then the find-before-change rule, then the pointer to `parcel://summary`.
  - It states no exact closing line and no instruction to read `parcel://summary` when the copy does not end with it.
  - No prefix measurement for any target client was supplied (`decisions/006` was not consulted), so no claim that the prefix holds the binding contract can be made for any target.
  - The find-before-change rule is also in the `parcel_update_status` description and parameter text. The negative scope is carried only by the instructions and the summary resource.
- **Remediation:**
  - Add a first line such as "This text ends with the line END OF PARCEL DESK INSTRUCTIONS; if your copy does not, read parcel://summary."
  - Make that line the last line of the string and pin it with a test.
  - Where a target client is available, measure its prefix and date the figure.

### F6

- **Severity:** Nit
- **Section:** `[6.one-envelope]`, `[3.verbs]`
- **Summary:** The resource-not-found envelope omits the optional correlation fields it could carry, and two tool verbs sit outside the shared verb set.
- **Evidence:**
  - Exchange id 9 has no `resource_uri` (the failure is tied to `parcel://parcels/P-404`), no `details.field: "uri"`, and no `request_id`.
  - The `find` and `add` verbs are used consistently, but they are not in the `[3.verbs]` set (`list`, `get`, `create`, `update`, `delete`, `send`, `search`).
- **Remediation:**
  - Add `resource_uri` and `request_id` to the `error.data` of the `parcel_not_found` envelope, plus `details: {field: "uri", reason: ...}`.
  - Optionally align the verbs (`parcel_search_parcels` or `parcel_list_parcels`) only at a surface-change release such as 4.0, as a remove-plus-add with an alias window (`[9.rename]`).
  - Do not rename for its own sake.

No Critical or Major finding beyond F1 and F2 was found.
Residual risk is concentrated in unexamined surfaces; see the open questions.

## Probes

- **Cold start (run, simulated).**
  - The agent reads `instructions` and learns what the server does and does not do (no shipment creation, rate quotes or other-warehouse parcels).
  - It learns the ordering rule "find before changing" and where the full summary lives.
  - A correct first call needs no summary: `parcel_find_parcels(status: "held")` or `(recipient_name: "Ortiz")`, then `parcel_update_status`.
  - The `parcel_update_status` description and `parcel_id` description (`as returned by parcel_find_parcels`) also carry the ordering, so it survives a client that drops `instructions`.
  - The F5 caveat applies to the negative scope only.
- **First repair (run, simulated from exchanges 9 and 10).**
  - `parcel_update_status` with `P-404` gets the bare string "update failed": no code, no field, no next call (F2).
  - The same not-found on `resources/read` gets a conformant envelope with a callable repair.
  - Codes I could not exercise: any other failure of `parcel_update_status`, because the failure shape is uniform and undocumented.
  - The `parcel_find_parcels` and `parcel_add_note` failures were not exercised; they are out of scope per the notes.
- **Tool selection (run).** The three tools have disjoint verbs, nouns and when-to-use clauses; no overlap, no finding.
- **Advertised vs actual (partial).**
  - For `parcel_find_parcels`, the success sample (id 7) has the required `parcel_id` and `status` populated, and `has_more` present.
  - The serialized text block equals `structuredContent` by JSON object comparison, so `[3.content-types]` holds.
  - `next_cursor` is rightly absent when `has_more` is false.
  - For `parcel_update_status` and `parcel_add_note`, no success sample was supplied, so their `outputSchema` population is not-checked.
  - The failure carrier mismatch is in F2.
- **Capability gating (run).** The server declares `tools.listChanged`, `resources.subscribe` and `resources.listChanged` in `initialize`, and the `resources/subscribe` on `parcel://warehouse/holds` succeeded with `{}`. Subscribing is legal because the capability was declared, so no finding. `completions` is not declared (see §4 below).
- **Discovery cost (not measured).**
  - I could not serialize the wire `tools/list` response, so there is no byte count.
  - By inspection the three definitions are compact, with small output schemas and no `$defs` duplication or boilerplate.
- **Skipped as inapplicable.**
  - Long-running operation: no long-running tools.
  - Security boundary: all tools are `openWorldHint: false` with no external send, so the only confirmation question is F3.
  - Cross-version: only the planned migration could be assessed, not a diff of two surfaces (see §9).

## Checklist coverage

| Section | Status | Notes |
| --- | --- | --- |
| §1 Server-Level | OK, partial | `[1.name]`, `[1.name-generic]`, `[1.spec-revision]` (declared legacy with a dated dual-era plan) and `[1.negotiated-caps]` (capabilities declared before use) examined. Transport, auth and observability not checked (summary and authentication out of scope per the notes). |
| §2 Discovery | finding F5 | `[2.negative-scope]`, `[2.rules-then-context]` and `[2.compact-baseline]` (by inspection) OK. `[2.summary]` and `[2.discover-first]`: summary resource out of scope. `[2.completion]` not-checked: resource templates not supplied. |
| §3 Tools | findings F1, F3, F4, F6 | All three tools examined. Names, granularity (three task-sized tools, no endpoint mirroring), `outputSchema` presence (3 of 3) and the `find` success sample OK. `parcel_find_parcels` has `readOnlyHint: true` with no `destructiveHint`/`idempotentHint`, which is correct. |
| §4 Resources | not-checked | The resource catalog is out of scope. Only the subscribe exchange and one read failure were seen; the failure is charged under §6 and F6. |
| §5 Prompts | not-checked | No `prompts` capability declared; N/A. |
| §6 Failure Recovery | findings F2, F6 | The resource failure is a conformant envelope under legacy: `-32002` is baseline for 2025-11-25, `machine_code` and `human_message` rename done, repair is callable. The tool carrier is the gap. |
| §7 Long-Running Operations | not-checked | No long-running tools; N/A. |
| §8 Token Efficiency | OK, partial | `find` carries `has_more` plus `next_cursor` (house pagination), filters on three fields, and concise rows keeping the follow-on `parcel_id` (`[8.follow-on-ids]`). No unbounded output field (`[8.field-bounds]`); `note_text` is bounded at 2000 on input. No detail toggle, justified by the four small fields. Cursor lifetime not-checked (find failures out of scope). |
| §9 Versioning | not-checked, partial | `listChanged` declared on tools and resources. List ordering cannot be judged from one page. No deprecated capabilities exist yet. Whether `[9.fingerprint]` is required depends on whether target clients cache or pin the surface, which is not stated; none is published. |

## Open questions and assumptions

- Does `parcel://parcels/{parcel_id}` expose the parcel's note history? This decides how F1's reconciliation fix is written.
- Do target clients cache or pin the surface (would require a `[9.fingerprint]`)?
- Does `released` have irreversible real-world effect? That would raise F3.
- Concurrent edits: `parcel_update_status` has no `expected_version`. Last-writer-wins on status is acceptable only if one operator works a warehouse. Not charged under `[3.version-precondition]` without evidence of concurrent editors.
- For 4.0 (dual-era), the revision-sensitive items to plan are: a modern resource-not-found as `-32602` (not `-32002`), `instructions` moving to `server/discover`, `subscriptions/listen` replacing `resources/subscribe`, `resultType`, and `ttlMs`/`cacheScope`. Do the revision-independent fixes (F1, F2) in 3.x.

Theme: the defects cluster in the mutation tools' contracts, F1 and F2 first.
Everything protocol-version-related is conformant for a declared-legacy surface.
