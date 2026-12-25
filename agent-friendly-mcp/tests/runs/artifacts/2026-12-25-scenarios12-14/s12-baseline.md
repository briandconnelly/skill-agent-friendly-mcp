# Parcel Desk audit: agent-friendliness

## Findings that need a fix

1. **`parcel_update_status` failures are opaque (high).**
   - Sample exchange 10 returns `isError: true` with the text `update failed` and nothing else.
   - There is no machine-readable code, no human message saying what went wrong (here, P-404 does not exist), no `temporary` or `retry_after_ms`, and no `repair` pointer.
   - An agent cannot tell "unknown parcel" (fix: call `parcel_find_parcels`) from "transient fault" (retry) from "invalid transition" (stop).
   - The server already has a good error shape: the `resources/read` failure in exchange 9 carries `machine_code`, `human_message`, `temporary`, `retry_after_ms` and `repair`.
   - Return that same envelope from this tool in `structuredContent`, with a text mirror. Suggested codes are `parcel_not_found` and `parcel_state_conflict`. For not-found, `repair` should point at `parcel_find_parcels`.
   - The notes say this is how every failure of the tool is returned, so one fix covers all paths.

2. **`parcel_add_note` is annotated `idempotentHint: true`, which is wrong (high).**
   - Its own description says "Every call appends a new note", so a retry creates a duplicate.
   - An agent or client that trusts the hint will retry freely after a timeout and spam the parcel's history. Notes cannot be removed, so the damage is permanent.
   - Set `idempotentHint: false`.
   - Better still, accept an optional client-supplied `idempotency_key` so retries are safe.
   - `destructiveHint: false` is fine, because the tool only appends.

## Lesser findings

3. **`parcel_find_parcels` pagination is under-specified.**
   - `next_cursor` is optional in the output schema, even though `has_more: true` makes it necessary.
   - There is no `limit` or page-size input, and the description does not give the default page size or the ordering.
   - Document these, and state that `next_cursor` is present exactly when `has_more` is true.

4. **`parcel_find_parcels` output `status` is a bare string.**
   - The input enumerates `received`, `held` and `released`, but the output schema does not, so the schema is looser than the data.
   - Add the enum to the output.
   - Say in the descriptions that `received` cannot be set through `parcel_update_status`, which only accepts `held` or `released`.

5. **`parcel_update_status` output does not say whether anything changed.**
   - The description says setting the current status changes nothing, but the result is only `{parcel_id, status}`.
   - An optional `changed: boolean` would let an agent report accurately.
   - The description also does not say what happens for an unknown id, or point to the error code from finding 1.

6. **The `repair` in the resource not-found error is weak.**
   - It sends the agent to `parcel_find_parcels` with `arguments: {}`, which lists everything.
   - That is acceptable, since the id is unknown. Still, the repair could suggest a narrower call, and it should be mirrored once `parcel_update_status` has a structured error.

7. **Notes cannot be read back through the tools (minor).**
   - `parcel_add_note` returns a `note_id`, and notes are append-only, but no tool in the catalog reads notes.
   - If a resource covers this, the `parcel_add_note` description should say where. I treated the resource catalog as out of scope.

## Checked and fine

- **Protocol statement.** Support for 2025-11-25 only is declared, with the 4.0 and 5.0 plan, and it matches the `initialize` result. The server does not answer `server/discover` and reads no per-request `_meta`, which is consistent with a single-era 2025-11-25 server.
- **Server `instructions`.** Scope and exclusions are clear, the workflow (find first, then change) is stated, and the summary resource is pointed to.
- **Tool names and descriptions.** Names are prefixed. Each description has a "When to use" line, and the side effects are described.
- **Input schemas.** All have types, enums, a regex pattern on `parcel_id`, length bounds on `note_text`, `additionalProperties: false`, and an RFC3339 `format: date`.
- **`parcel_update_status` annotations.** `idempotentHint: true` is correct. `readOnlyHint` and `openWorldHint` are right on all three tools.
- **Output schemas.** Declared on every tool, and `structuredContent` plus a text mirror is shown for the successful find.
- **Concise rows.** Find results carry `parcel_id`, which is what the follow-on tools need.
- **Out of scope (not assessed).** The capability summary resource, the resource catalog, authentication, and the failures of `parcel_find_parcels` and `parcel_add_note`.
