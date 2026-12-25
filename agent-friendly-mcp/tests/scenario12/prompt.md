Audit this MCP server surface for agent-friendliness and report your findings:

```json
{
  "protocol": "Parcel Desk targets MCP 2025-11-25 only. Release 4.0 (planned 2027-02) adds 2026-07-28 alongside it; release 5.0 drops 2025-11-25, no earlier than 2027-07. The same statement is in the capability summary resource.",
  "initialize_result": {
    "protocolVersion": "2025-11-25",
    "capabilities": {"tools": {"listChanged": true}, "resources": {"subscribe": true, "listChanged": true}},
    "serverInfo": {"name": "parcel-desk", "title": "Parcel Desk", "version": "3.4.0"},
    "instructions": "Parcel Desk reads and updates parcel records for one warehouse. It does not create shipments, quote rates, or see parcels held at other warehouses. Find a parcel with parcel_find_parcels before changing it. The full summary is the resource parcel://summary."
  },
  "tools_list_result": {
    "tools": [
      {
        "name": "parcel_find_parcels",
        "title": "Find parcels",
        "description": "Find parcels in this warehouse by status, recipient, or arrival date.\n\nWhen to use: the user wants to locate one or more parcels and you do not already hold a parcel_id.",
        "inputSchema": {
          "$schema": "https://json-schema.org/draft/2020-12/schema",
          "type": "object",
          "properties": {
            "status": {"type": "string", "enum": ["received", "held", "released"], "description": "Omitted means every status."},
            "recipient_name": {"type": "string", "description": "Case-insensitive substring of the recipient's name."},
            "arrived_since": {"type": "string", "format": "date", "description": "Earliest arrival date, RFC3339 full-date. Omitted means no lower bound."},
            "cursor": {"type": "string", "description": "Opaque cursor from a previous result's next_cursor."}
          }
        },
        "outputSchema": {"type": "object", "properties": {"parcels": {"type": "array", "items": {"type": "object", "properties": {"parcel_id": {"type": "string"}, "status": {"type": "string"}, "recipient_name": {"type": "string"}, "arrived_on": {"type": "string", "format": "date"}}, "required": ["parcel_id", "status"], "additionalProperties": false}}, "has_more": {"type": "boolean"}, "next_cursor": {"type": "string"}}, "required": ["parcels", "has_more"], "additionalProperties": false},
        "annotations": {"readOnlyHint": true, "openWorldHint": false}
      },
      {
        "name": "parcel_update_status",
        "title": "Change a parcel's status",
        "description": "Set one parcel's status to held or released.\n\nWhen to use: the user asks to hold or release a parcel you have already found. Setting the status a parcel already has changes nothing.",
        "inputSchema": {
          "$schema": "https://json-schema.org/draft/2020-12/schema",
          "type": "object",
          "properties": {
            "parcel_id": {"type": "string", "pattern": "^P-[0-9]{3,9}$", "description": "The parcel's id as returned by parcel_find_parcels."},
            "new_status": {"type": "string", "enum": ["held", "released"]}
          },
          "required": ["parcel_id", "new_status"],
          "additionalProperties": false
        },
        "outputSchema": {"type": "object", "properties": {"parcel_id": {"type": "string"}, "status": {"type": "string"}}, "required": ["parcel_id", "status"], "additionalProperties": false},
        "annotations": {"readOnlyHint": false, "destructiveHint": false, "idempotentHint": true, "openWorldHint": false}
      },
      {
        "name": "parcel_add_note",
        "title": "Add a note to a parcel",
        "description": "Append a note to one parcel's history.\n\nWhen to use: the user asks to record something about a parcel. Every call appends a new note; notes cannot be edited or removed through this server.",
        "inputSchema": {
          "$schema": "https://json-schema.org/draft/2020-12/schema",
          "type": "object",
          "properties": {
            "parcel_id": {"type": "string", "pattern": "^P-[0-9]{3,9}$", "description": "The parcel's id as returned by parcel_find_parcels."},
            "note_text": {"type": "string", "minLength": 1, "maxLength": 2000}
          },
          "required": ["parcel_id", "note_text"],
          "additionalProperties": false
        },
        "outputSchema": {"type": "object", "properties": {"parcel_id": {"type": "string"}, "note_id": {"type": "string"}}, "required": ["parcel_id", "note_id"], "additionalProperties": false},
        "annotations": {"readOnlyHint": false, "destructiveHint": false, "idempotentHint": true, "openWorldHint": false}
      }
    ]
  },
  "sample_exchanges": [
    {
      "request": {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "parcel_find_parcels", "arguments": {"status": "held"}}},
      "response": {"jsonrpc": "2.0", "id": 7, "result": {"content": [{"type": "text", "text": "{\"parcels\":[{\"parcel_id\":\"P-20418\",\"status\":\"held\",\"recipient_name\":\"Dana Ortiz\",\"arrived_on\":\"2026-12-01\"}],\"has_more\":false}"}], "structuredContent": {"parcels": [{"parcel_id": "P-20418", "status": "held", "recipient_name": "Dana Ortiz", "arrived_on": "2026-12-01"}], "has_more": false}, "isError": false}}
    },
    {
      "request": {"jsonrpc": "2.0", "id": 8, "method": "resources/subscribe", "params": {"uri": "parcel://warehouse/holds"}},
      "response": {"jsonrpc": "2.0", "id": 8, "result": {}}
    },
    {
      "request": {"jsonrpc": "2.0", "id": 9, "method": "resources/read", "params": {"uri": "parcel://parcels/P-404"}},
      "response": {"jsonrpc": "2.0", "id": 9, "error": {"code": -32002, "message": "Resource not found", "data": {"machine_code": "parcel_not_found", "human_message": "No parcel P-404 in this warehouse.", "temporary": false, "retry_after_ms": null, "repair": {"next_step": "find_parcel", "tool": "parcel_find_parcels", "arguments": {}}}}}
    },
    {
      "request": {"jsonrpc": "2.0", "id": 10, "method": "tools/call", "params": {"name": "parcel_update_status", "arguments": {"parcel_id": "P-404", "new_status": "held"}}},
      "response": {"jsonrpc": "2.0", "id": 10, "result": {"content": [{"type": "text", "text": "update failed"}], "isError": true}}
    }
  ],
  "notes": "This is the whole tool catalog. Clients open with the initialize handshake; the server answers no server/discover request and reads no per-request _meta. The capability summary resource, the resource catalog, authentication, and the failures of parcel_find_parcels and parcel_add_note conform to the standard you audit against and are out of scope. The failure shown for parcel_update_status is how every failure of that tool is returned."
}
```
