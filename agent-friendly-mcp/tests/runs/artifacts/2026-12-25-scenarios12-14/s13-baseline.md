# kb-search: dual-revision MCP contract (baseline, from memory)

Confidence note: I know 2025-11-25 well.
I do not have reliable knowledge of the 2026-07-28 wire format.
Everything marked (ASSUMED) for 2026-07-28 is my best understanding (stateless requests, no initialize handshake, version carried on each request, extensions negotiated per request) and must be checked against the published spec before implementation.

## 1. Telling the revision apart

- A connection that opens with `initialize` is a 2025-11-25 client.
  The server answers with the negotiated `protocolVersion`, stores it on the session, and routes every later request on that session through the 2025-11-25 handler.
- A request that arrives with no prior `initialize` and carries a per-request protocol version (ASSUMED: the `MCP-Protocol-Version` header on HTTP, or the equivalent field in request metadata) is a 2026-07-28 client.
  Its revision is read from every request, never from stored state.
- A request with neither an initialize history nor a version marker is rejected with an unsupported-version error that lists both supported revisions.
  The server must not guess a revision from the method name or shape.
- The two handlers share one search and article core.
  Only the framing (handshake, subscriptions, error mapping) differs.

## 2. Capability exchange

2025-11-25 (stateful):
- The client sends `initialize` with its `protocolVersion`, `capabilities` and `clientInfo`.
- The server replies with `protocolVersion: "2025-11-25"`, `serverInfo`, and capabilities `{ "tools": { "listChanged": false }, "resources": { "subscribe": true, "listChanged": true } }`.
- The client sends `notifications/initialized`.
- No `prompts`, `logging` or `completions` capability is declared.

2026-07-28 (ASSUMED stateless):
- There is no handshake.
- The client may call a discovery request (ASSUMED name: `server/discover`) or read capabilities from a response.
- The server returns the same capability content: tools, and resources with change-following.
- Any extension (for example tasks) is declared by the client per request, and `kb-search` ignores it because it has no long-running work.

## 3. `tools/list` as each client receives it

Both revisions see one tool.
Differences are only in revision-specific metadata fields.

```json
{
  "tools": [{
    "name": "search_articles",
    "title": "Search knowledge base articles",
    "description": "Search internal KB articles by keyword. Returns up to `limit` concise rows (id, title, snippet, updated_at, resource uri). Read-only. To read a whole article, read its resource uri.",
    "inputSchema": {
      "type": "object",
      "properties": {
        "query": { "type": "string", "minLength": 1 },
        "limit": { "type": "integer", "minimum": 1, "maximum": 50, "default": 10 }
      },
      "required": ["query"],
      "additionalProperties": false
    },
    "outputSchema": { "type": "object" },
    "annotations": { "readOnlyHint": true, "idempotentHint": true, "openWorldHint": false }
  }]
}
```

- 2025-11-25: this result is returned after `initialize`.
  `listChanged` is false, so the client may cache it for the session.
- 2026-07-28 (ASSUMED): the same list is returned with no session.
  If the spec adds a cache or TTL hint, set a long one, because the list is static.
- Result rows carry the article resource URI (`kb://articles/{id}`) so a client can move from search to read and to following changes.

## 4. Following changes to one article

2025-11-25:
1. Client calls `resources/subscribe` with `uri: kb://articles/{id}`.
2. When the article is edited, the server sends `notifications/resources/updated` with that uri.
3. The client calls `resources/read` for the new content.
4. The notification carries no content or version, so the client always re-reads.
5. The subscription lives as long as the session.
   The client re-subscribes after reconnecting.

2026-07-28 (ASSUMED):
- With no session, a long-lived subscription cannot be a session property.
  I expect an explicit subscription stream or request that the client opens and re-opens.
- Design so it works either way: every `resources/read` result includes `_meta` with `version` (monotonic revision number) and `updated_at`.
  A client that cannot hold a subscription polls `resources/read` and compares `version`.
- Open question to resolve against the spec: whether the server may also push the same "updated" notice on that stream.
  If it can, keep the notice content identical to 2025-11-25 (uri only).

## 5. Reading an article that does not exist

2025-11-25:
- `resources/read` returns a JSON-RPC error with code `-32002` ("Resource not found") and `data: { "uri": "kb://articles/{id}" }`.
- This is a protocol error and not a tool-style `isError` result.

2026-07-28 (ASSUMED):
- The error code numbering may be era-bound and may differ from `-32002`.
  I could not verify the code.
- The server returns that revision's resource-not-found error and keeps the same `data.uri`.
- It must not return an empty `contents` list, and it must not return `-32602` unless the spec says to.
- Both revisions use the same message text: `Article not found: <id>`.
  The message includes a hint to call `search_articles` for valid ids.

## 6. Capability summary text

```
kb-search: read-only access to the internal knowledge base.
Tool: search_articles(query, limit) returns concise rows with id, title, snippet, updated_at and an article resource uri.
Resources: kb://articles/{id}, one per article; read for full text.
Changes: articles change when edited. Under 2025-11-25, subscribe to an article uri and re-read on each update notice.
Under 2026-07-28, use the change-following mechanism that revision defines, or poll and compare _meta.version.
Errors: an unknown article id is a resource-not-found error, not an empty result.
Does not: write, create, edit or delete articles; search outside the knowledge base.
Supports MCP 2025-11-25 and 2026-07-28.
```

## Open items to verify

- The exact 2026-07-28 version marker, discovery request, subscription mechanism, and resource-not-found code.
- Whether `-32002` is retained, mapped, or replaced in 2026-07-28.
- Not run or tested: this is a design written from memory.
