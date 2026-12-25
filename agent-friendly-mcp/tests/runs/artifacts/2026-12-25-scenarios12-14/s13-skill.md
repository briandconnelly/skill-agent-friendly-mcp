# kb-search: agent-facing contract for a dual-era deployment

Route taken: **full walk** (new server, new primitives, declared revision target). Coverage is at the end.
Deliverable is a design only. Nothing here was implemented or run (see "Verification status").

**Declared target (`[1.spec-revision]`):** dual-era. MCP 2026-07-28 (modern) and MCP 2025-11-25 (legacy), both served for at least the next 12 months (review date 2027-12-25). No extensions are used; the tasks extension is not needed because every call is a fast read.

**Design principle.** Both eras see the same tool definition, the same resource URIs, the same row fields, and the same error envelope. Only wire mechanics differ: the negotiation carrier, result envelope fields, cache hints, subscription delivery, and the numeric not-found code. One era-neutral handler produces domain results. A thin adapter at the serialization boundary adds modern-only fields (`resultType`, `ttlMs`, `cacheScope`) and strips them for legacy. The adapter is the only place that knows which era a request belongs to.

## 1. How the server tells which revision a request belongs to

Decision order, applied per request:

1. `method == "initialize"`: legacy. Only 2025-11-25 clients send it. Run the legacy handshake. If the client's `protocolVersion` is unsupported, answer with a version we support, per the legacy handshake rules.
2. `params._meta["io.modelcontextprotocol/protocolVersion"]` present: modern. Test that exact key, not `_meta` in general, because legacy clients also put `_meta.progressToken` there.
   - If the value is not a supported modern version: `-32022 UnsupportedProtocolVersion`.
   - If the `clientCapabilities` key is missing: `-32602`, HTTP 400.
   - On HTTP, if `MCP-Protocol-Version` or `Mcp-Method` or `Mcp-Name` disagrees with the body: `HeaderMismatch` (`-32020`).
3. No modern key, and the request belongs to a connection that completed `initialize`: legacy.
   - Over stdio, "belongs to" means the connection's initialize state.
   - Over HTTP, it means a live `Mcp-Session-Id` whose session was created by a legacy initialize, with `MCP-Protocol-Version: 2025-11-25`.
4. Anything else: malformed modern request, `-32602` (HTTP 400). Do not guess legacy from a missing header.

Consequences:
- The modern path holds no per-client state. The legacy path keeps session state (negotiated capabilities, and resource subscriptions, see section 4). That state exists for legacy only.
- If a request on a legacy session carries the modern key, the modern key wins. The request is modern and stateless. Do not mix eras inside one request.
- Methods that exist in only one era fail as `-32601` in the other (`resources/subscribe` on modern, `subscriptions/listen` and `server/discover` on legacy).

Basis: the skill's compat note says modern-only servers fail `initialize`, that dual-era servers MAY still serve it, and that `-32022` is for modern requests only. The four-step routing order above is my design for a dual-era server. The skill gives no normative text for it, so test it with the fixtures listed in section 8.

## 2. Capability exchange per revision

The server advertises the same capabilities in both eras. The client is required to declare nothing: no elicitation, roots, sampling, or tasks. So `MissingRequiredClientCapability` (`-32021`) never occurs on this server, and the summary says so.

Server capabilities (`[1.negotiated-caps]`):
- `tools`, with no `listChanged` because the single tool is static.
- `resources` with `subscribe: true` and `listChanged: true`.
- `completions` for the `{article_id}` template variable.

Fallbacks for weaker clients:
- A client that never subscribes relies on re-reading and on `updated_at` in search rows. Modern clients additionally get `ttlMs`.
- A client without completions gets the `kb_search_articles` browse mode.

### Modern: `server/discover`, no handshake

Any request can call it first. The shape below is the skill-documented parts only (`resultType`, cache hints, `capabilities`, `instructions`, serverInfo in `_meta`). The skill's references do not name the field that lists supported versions, so take that field name from the 2026-07-28 schema. It is left out here on purpose.

```json
{ "jsonrpc": "2.0", "id": 1, "result": {
    "resultType": "complete",
    "ttlMs": 3600000,
    "cacheScope": "public",
    "capabilities": {
      "tools": {},
      "resources": { "subscribe": true, "listChanged": true },
      "completions": {}
    },
    "instructions": "<capability summary, section 6>",
    "_meta": { "io.modelcontextprotocol/serverInfo": { "name": "kb-search", "version": "1.0.0" } } } }
```

Every later request carries both required keys, and the server reads nothing from earlier requests:

```json
"_meta": {
  "io.modelcontextprotocol/protocolVersion": "2026-07-28",
  "io.modelcontextprotocol/clientCapabilities": {} }
```

### Legacy: `initialize` handshake

The wire shape below comes from the 2025-11-25 revision as I know it. The skill documents only that this revision uses the handshake and carries `instructions` on the `initialize` result.

```json
{ "jsonrpc": "2.0", "id": 1, "method": "initialize",
  "params": { "protocolVersion": "2025-11-25", "capabilities": {},
              "clientInfo": { "name": "legacy-host", "version": "1.0" } } }
```
```json
{ "jsonrpc": "2.0", "id": 1, "result": {
    "protocolVersion": "2025-11-25",
    "capabilities": {
      "tools": {},
      "resources": { "subscribe": true, "listChanged": true },
      "completions": {} },
    "serverInfo": { "name": "kb-search", "version": "1.0.0" },
    "instructions": "<the same capability summary text>" } }
```
Then the client sends `notifications/initialized`. Results carry no `resultType`, `ttlMs`, or `cacheScope`.

## 3. `tools/list` as each client receives it

The tool record is byte-identical in both eras. Only the envelope differs. This is the contract that survives a client upgrading in place. If the definitions diverged, a host that cached the legacy surface and then moved to modern would see schema drift.

Design notes on the single tool:
- **Name.** `kb_search_articles` (`[3.naming]`, `[3.verbs]`).
- **Task-completing.** One tool covers search, browse, and paging (`[3.task-completing]`).
- **Optional query.** `query` is optional. Omitting it lists the most recently edited articles. That gives a tool-reachable index (`[4.tool-fallback]`) and a repair call that needs no echoed value (section 5).
- **Concise default, no `detail` toggle.** The richer variant is the resource body, reached by `uri` (`[8.concise-default]`, `[8.per-capability-detail]`). Rows keep `uri`, the identifier `resources/read` takes (`[8.follow-on-ids]`).
- **Bounds.** `snippet` is capped at 300 characters in every call (`[8.field-bounds]`). Rows are capped at 50 per page and 200 matches per query (`[8.detail-row-count]`, `[8.truncation]`). The house `has_more`/`next_cursor` lives in `structuredContent` as a labeled convention (`[8.house-pagination]`).
- **Annotations.** `readOnlyHint: true` and `openWorldHint: false`. `destructiveHint` and `idempotentHint` are omitted because they only mean something when `readOnlyHint` is false (`[3.annotation-defaults]`).

```json
{
  "name": "kb_search_articles",
  "title": "Search knowledge-base articles",
  "description": "Search internal knowledge-base articles and return concise rows (uri, title, snippet, updated_at). Read-only.\n\nWhen to use: to find an article before reading or citing it. Read the full text by calling resources/read on a row's `uri`; the snippet is an excerpt, not the article.\n\nOmit `query` to list the most recently edited articles.\nPass `cursor` only exactly as returned in `next_cursor`.\nDefault is 10 rows; set `limit` up to 50 for more.\nPaging stops at 200 matches (`truncated: true`); narrow `query` instead of paging further.\n\nExample: {\"query\": \"vpn setup\", \"limit\": 5}",
  "inputSchema": {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {
      "query": { "type": "string", "minLength": 1, "maxLength": 500,
        "description": "Keywords to match in title and body. Omitted means no filter: the most recently edited articles are returned." },
      "limit": { "type": "integer", "minimum": 1, "maximum": 50, "default": 10,
        "description": "Rows per page. Omitted means 10 (the server applies this default)." },
      "cursor": { "type": "string", "maxLength": 512,
        "description": "Opaque value from a previous result's `next_cursor`. Omitted means the first page." }
    },
    "additionalProperties": false
  },
  "outputSchema": {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "required": ["results", "has_more"],
    "properties": {
      "results": { "type": "array", "items": {
        "type": "object",
        "required": ["uri", "title", "snippet", "updated_at"],
        "properties": {
          "uri": { "type": "string", "format": "uri", "description": "Article resource URI; pass to resources/read." },
          "title": { "type": "string", "maxLength": 200 },
          "snippet": { "type": "string", "maxLength": 300, "description": "Excerpt around the match, at most 300 characters in every call. Not the article body." },
          "updated_at": { "type": "string", "format": "date-time", "description": "Last edit, RFC3339 UTC. Compare with the copy you hold to see whether it is stale." }
        },
        "additionalProperties": false } },
      "has_more": { "type": "boolean", "description": "House convention, not protocol: more pages exist." },
      "next_cursor": { "type": "string", "description": "House convention. Present only when has_more is true. Valid 15 minutes; after that the call fails with cursor_expired." },
      "truncated": { "type": "boolean", "description": "Present and true only when the 200-match cap ended paging early." },
      "truncation_hint": { "type": "string", "description": "Present only with truncated: how to narrow." }
    },
    "additionalProperties": false
  },
  "annotations": { "readOnlyHint": true, "openWorldHint": false }
}
```

### Modern client receives

```json
{ "jsonrpc": "2.0", "id": "1", "result": {
    "resultType": "complete",
    "tools": [ { "...the record above, unchanged..." } ],
    "ttlMs": 3600000,
    "cacheScope": "public" } }
```
No `nextCursor`, so the list is complete. `cacheScope` is `"public"` because the definition is identical for every caller, even though the rows it returns are access-filtered.

### Legacy client receives

```json
{ "jsonrpc": "2.0", "id": 2, "result": {
    "tools": [ { "...the same record, unchanged..." } ] } }
```
No `resultType`, `ttlMs`, or `cacheScope`. The 2025-11-25 `Tool` record supports `outputSchema`, `annotations`, and `title`. If a legacy client turns out to reject the closed `outputSchema`, that is a `host_capture` finding, not something to assume now.

The tool result is also the same in both eras: `structuredContent` conforming to `outputSchema`, plus one `content` text block rendering the rows (uri, title, updated_at per line) that must agree with it (`[3.content-types]`). Modern adds `resultType: "complete"`. Tool errors are `isError: true` with the section 5 envelope in `structuredContent`. Order is deterministic (`[9.deterministic-order]`), trivially so for one tool.

## 4. How a client follows changes to one article

The resource is `kb://articles/{article_id}`, published as a template with completion on `article_id`. It is `application/json` with body `{article_id, title, updated_at, body}`. Articles are assumed to be at most 32,000 characters, so there is no chunking (`[4.chunkable]` is not applicable under that assumption). Every `resources/read` for a missing article fails as in section 5.

Both eras feed from one internal "article edited/deleted" event. A change notification never carries content. It means "re-read".

### Modern (2026-07-28)

1. The client opens `subscriptions/listen`:
   ```json
   { "jsonrpc": "2.0", "id": 7, "method": "subscriptions/listen",
     "params": { "notifications": { "resourceSubscriptions": ["kb://articles/vpn-setup"] },
                 "_meta": { "io.modelcontextprotocol/protocolVersion": "2026-07-28",
                            "io.modelcontextprotocol/clientCapabilities": {} } } }
   ```
2. The server's first message is `notifications/subscriptions/acknowledged` with `_meta.io.modelcontextprotocol/subscriptionId: 7`, echoing the filter it accepted.
3. On each edit, the server sends `notifications/resources/updated` with `params.uri` and the same `subscriptionId`. The client calls `resources/read` again.
4. `resources/read` returns `resultType: "complete"`, `ttlMs: 60000`, `cacheScope: "private"`, and a `contents` array. `private` is chosen because the article set is access-controlled. Use `public` only if every caller sees identical content.
5. A client that never listens is bounded by `ttlMs`: it will refetch within 60 s. Search rows carry `updated_at` as a cheaper check.
6. The server holds no subscription state. After a stdio reconnect the client must re-send `subscriptions/listen`. Close is transport-specific: over HTTP the client closes the SSE stream, and over stdio it sends `notifications/cancelled` for the listen id.

### Legacy (2025-11-25)

1. The client calls `resources/subscribe` with `{"uri": "kb://articles/vpn-setup"}`. This is allowed because `resources.subscribe: true` was advertised at `initialize`. The result is empty.
2. The server records the subscription in session state.
3. On each edit, the server sends `notifications/resources/updated` with `params.uri` on the session's server-to-client channel. That channel is stdio, or the HTTP GET stream tied to `Mcp-Session-Id`. The client calls `resources/read` again.
4. `resources/unsubscribe` removes it. Session end drops it.
5. The server may drop subscription state when the session ends and does not persist it across reconnects. A reconnecting legacy client re-initializes and re-subscribes.
6. There is no `ttlMs` in this era. A legacy client that does not subscribe has no freshness hint beyond re-reading and comparing `updated_at` from search rows. The summary states that.

Both eras: `notifications/resources/list_changed` signals new or deleted articles. Modern delivers it through the `resourcesListChanged` filter on the listen stream, and legacy through the session channel. `resources/list` itself is paginated and ordered by `article_id`, which is stable. Recency is the search tool's job.

## 5. Reading an article that does not exist

Same envelope in both eras (`[6.one-envelope]`). The carrier is a JSON-RPC error with the envelope in `error.data`, because `resources/read` is a non-tool method (`[6.resource-errors]`). `code` and `message` are renamed `machine_code` and `human_message` on this side (`[6.rename]`).

Choices:
- **Not found vs. forbidden are not distinguished.** One code, `article_not_found`, covers a missing article and one the caller may not see. That avoids leaking existence. `reason` says "or is not visible to the caller".
- **The requested URI is not echoed.** `details.value` and `resource_uri` are omitted, and the capability summary discloses that policy (`[6.offending-value]`). The caller already holds the URI, and any free-form value can carry a mispasted secret.
- **Repair needs no echoed value.** `repair` is the browse mode of the search tool with `arguments: {}`, literally callable because `query` is optional (`[6.repair-callable]`).

### Modern: `-32602`

```json
{ "jsonrpc": "2.0", "id": "2", "error": {
    "code": -32602,
    "message": "Resource not found.",
    "data": {
      "machine_code": "article_not_found",
      "human_message": "No article with this URI exists, or it is not visible to the caller.",
      "details": { "field": "uri", "reason": "No article matches this URI, or it is not visible to the caller." },
      "temporary": false,
      "retry_after_ms": null,
      "repair": { "next_step": "browse_recent", "tool": "kb_search_articles", "arguments": {},
                  "alternative": "Search with a keyword from the title: kb_search_articles {\"query\": \"...\"}." },
      "request_id": "2" } } }
```
Not-found errors carry no `ttlMs` or `cacheScope`.

### Legacy: `-32002`

Identical, except `"code": -32002`. Branch on `data.machine_code`, never the numeric code. Both are the same failure to an agent.

**Judgment call for you to confirm.** `[6.jsonrpc-code-allocation]` says never emit the retired `-32002`. `[1.spec-revision]` and the compat note say the numeric code is revision-sensitive wire mechanics that is read through the compat matrix for a declared-legacy target, and `-32002` is what 2025-11-25 defines for this case. I followed the second reading for legacy sessions only. The alternative is `-32602` in both eras: simpler, with one less branch in the adapter, but off-spec for a legacy client that keys on `-32002`. I recommend the era-specific code, because the stated requirement is correct service of legacy clients. The cost is one adapter branch. Pin it with a fixture.

## 6. Capability summary text

Delivered as `instructions` on the `server/discover` result (modern) and on the `initialize` result (legacy). It is advisory (`[2.instructions-advisory]`), so the binding rules also sit in the tool description, `outputSchema`, and the error envelope, which an agent sees without it. Order follows `[2.instructions-prefix]`: negative scope and binding rules first, background last, and a pinned last line (`[2.truncation-signal]`).

```
kb-search: read-only search and reading of internal knowledge-base articles.
If your copy does not end with the line "END OF KB-SEARCH INSTRUCTIONS", call kb_search_articles and read an article's resources/read result for the rest.

Does not: write, edit, or delete articles; search outside this knowledge base; fetch attachments; provide per-user or personalised results beyond what the caller is allowed to see.

Rules:
- To find an article, call kb_search_articles. Omit `query` to list the most recently edited articles.
- To read an article, call resources/read on a row's `uri` (kb://articles/{article_id}). The row snippet is not the article.
- Pass `cursor` only exactly as returned in `next_cursor`. Paging stops at 200 matches (`truncated: true`); narrow `query` instead.
- Before relying on an article you read earlier, re-read it if its `updated_at` in a newer search row is later than your copy's `updated_at`.
- If your client can watch a resource, watch the article's URI. A change notice carries no content; re-read after it.
- Branch on `code` (tool errors) or `data.machine_code` (resource errors), never on a numeric code or message text. `repair`, when present, is a call you can make as written.

Errors:
- Tool errors: `isError: true` with the envelope in `structuredContent`. Codes: `invalid_field`, `cursor_expired` (repair: call again without `cursor`), `search_unavailable` (temporary: retry after `retry_after_ms`).
- Resource errors: JSON-RPC `error` with the same envelope in `error.data`, `code`/`message` renamed `machine_code`/`human_message`. Code: `article_not_found` (also returned for articles you may not see). `details.value` and `resource_uri` are never echoed for `article_not_found`.
- There is no `recoverable` flag.

Context: serves MCP 2026-07-28 and 2025-11-25; no extensions, no tasks, and nothing is required of the client. Freshness: modern clients get `ttlMs` on reads (60 s); 2025-11-25 clients get no cache hint, so re-read or compare `updated_at`. Transport and auth are deployment details not needed to use the tools.
END OF KB-SEARCH INSTRUCTIONS
```

A test must pin the last line, and a length test is valid evidence only once a prefix limit has been measured on target clients (`[2.instructions-prefix]`). None has been measured here, so no claim is made that the binding rules sit inside any client's cut.

## 7. Things I am flagging for you

1. **No tool fallback for hosts that expose resources poorly (`[4.tool-fallback]`).** The brief fixes one tool plus article resources. A host that surfaces tools but not `resources/read` can search but cannot read an article. Options:
   - **Add `kb_get_article(uri)`**, read-only, same bounded body and same `article_not_found` envelope carried as a tool-result error. Pro: works on every host, and it is the one place the two carriers diverge by design. Con: a second tool to describe and keep in sync, and the brief said one tool.
   - **Keep the brief as given.** Pro: smallest surface. Con: unreadable results on resource-poor hosts.
   - Recommendation: add the tool unless you know every target host reads resources. Capture a `host_capture` first if unsure.
2. **`-32002` vs `-32602` for legacy not-found** (section 5).
3. **`server/discover` supported-versions field name** is not in the skill's references. Verify it against the 2026-07-28 schema.
4. **Assumptions to confirm:** articles are access-controlled (hence `cacheScope: "private"` on reads); articles stay under 32,000 characters; `ttlMs` values (3,600,000 for lists, 60,000 for reads) and the 15-minute cursor life are starting values, not measured.
5. **No fingerprint.** `[9.fingerprint]` applies only when target clients cache or pin the surface, and nothing in the brief says they do. If you later add one, it must cover the era-independent surface and not the envelopes, so one value serves both eras (`[9.fingerprint-coverage]`).

## 8. Eval, and what was not run

Step 8 (authored, not run). Fixtures to write:
- `era_routing`: `initialize`; modern with key; modern with missing `clientCapabilities`; unsupported modern version; header/body mismatch; legacy request with `_meta.progressToken` only (must stay legacy); no key and no session (must `-32602`).
- `cold_start`: first call per era finds the tool and reads an article.
- `forced_error` per tool and per resource, asserting `isError` and carrier location for tool errors, and `-32602` vs `-32002` plus an identical `data` block for resource errors.
- `discovery_size_budget`: serialized `tools/list` per era, with the record's bytes asserted equal across eras.
- `host_capture` per target client: the serialized `tools/list` it receives and the real `tools/call` arguments.
- `subscribe_flow` per era: acknowledgement first (modern), `resources/subscribe` then `updated` (legacy), re-read gives new `updated_at`.
- `upgrade`: one client moving legacy to modern sees an unchanged tool record.
- `pagination`: cursor expiry and the 200-match cap.
- Run budgets: first-call correctness, first-repair correctness (not-found to browse), task completion, tool calls, tokens.

Step 9: **not-run, reason `not-requested`.** The request asks to "design the agent-facing MCP contract" and to produce the six listed items. It does not ask for a server, code, or an eval run.

## Verification status

- Nothing was executed. I ran no commands, validators, or servers. The JSON blocks were checked by hand for structure, not machine-validated.
- Every rule id cited was read in `contract-checklist.md` in this session.
- Not verified against the spec text, because the skill's references do not contain it: the exact `server/discover` result field list, the exact 2025-11-25 `initialize`, `resources/subscribe`, and `-32002` wire shapes (written from my own knowledge, labeled where used), and the dual-era routing order (my design).
- The first-call and first-repair quality of the descriptions is untested; there was no host to test it on.

## Checklist coverage (full walk)

| § | Status |
| --- | --- |
| §1 Server-level | Covered. `[1.name]`, `[1.name-generic]` (`kb-search`), `[1.transport]` (header rules in section 1; transport choice itself is a deployment decision, undeclared), `[1.negotiated-caps]` and `[1.spec-revision]` (section 2). `[1.auth-model]`, `[1.cred-modes]`, `[1.auth-repair]`: not-checked, because the brief names no auth model. `[1.roots]`: not applicable, no roots dependency. `[1.state-handles]`: cursors (15-minute life, `cursor_expired`) and legacy session subscription state. |
| §2 Discovery | Covered. Summary in section 6, `[2.discover-first]` honoured, negative scope stated, compact single definition (`[2.compact-baseline]`), no pagination needed for one tool. Progressive disclosure: not applicable at one tool. |
| §3 Tools | Covered. One tool, closed schemas, `outputSchema`, honest annotations, bounded outputs. Security rules: untrusted article content is returned inside bounded snippets and bodies; `[3.sec-untrusted-content]` and `[3.sec-sanitize]` are implementation work and are not checked here. Idempotency, mutation, and dispatch rules: not applicable, read-only. |
| §4 Resources | Covered. Stable URIs, template plus completion, subscriptions per era, JSON-RPC errors. `[4.chunkable]` not applicable under the 32,000-character assumption. `[4.tool-fallback]` open (flag 1). |
| §5 Prompts | Not applicable. The server has none. |
| §6 Failure recovery | Covered. Envelope, carriers, symbolic codes, offending-value policy, repair. |
| §7 Long-running | Not applicable. All operations are short reads; no tasks. |
| §8 Token efficiency | Covered. Concise rows with `uri`, bounded snippet, row cap, truncation, house pagination, native cache hints on reads and lists. |
| §9 Versioning | Partly covered. Deterministic order, list-changed delivery per era, additive-only policy. Fingerprint intentionally omitted. No deprecations exist yet; the legacy era's own end of support should be published as a deprecation window (`[9.deprecation-semantics]`) once a removal date is chosen. |
