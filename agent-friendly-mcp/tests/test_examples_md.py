"""Worked examples in references/examples.md must obey the checklist rules they illustrate."""

import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

EXAMPLES = Path(__file__).resolve().parent.parent / "references" / "examples.md"
# Known positives: an instrument that parsed nothing would pass every other test vacuously.
MIN_JSON_BLOCKS = 38
MIN_TOOL_DEFINITIONS = 5


class ExampleBlockError(ValueError):
    """A ```json fence in examples.md that does not hold one complete JSON value."""


def json_fence_lines(text: str) -> list[int]:
    """1-based lines of every ```json opening fence, counted without parsing anything."""
    return [n for n, line in enumerate(text.splitlines(), start=1) if line.strip() == "```json"]


def _reject_constant(name: str) -> object:
    raise ValueError(f"{name} is not a JSON value")


def json_blocks(text: str, source: str = EXAMPLES.name) -> list[tuple[int, object]]:
    """Return (1-based opening-fence line, parsed value) for every ```json block.

    A block that does not parse, or a fence that is never closed, raises ExampleBlockError
    naming `source` and the opening line: a worked example must never drop out of the checks
    silently. NaN and Infinity, which Python parses and JSON forbids, are rejected the same way.
    """
    blocks: list[tuple[int, object]] = []
    start: int | None = None
    body: list[str] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if start is None:
            if stripped == "```json":
                start, body = lineno, []
        elif stripped == "```":
            try:
                value = json.loads("\n".join(body), parse_constant=_reject_constant)
            except ValueError as exc:  # JSONDecodeError is a ValueError
                raise ExampleBlockError(
                    f"{source}:{start}: ```json block does not parse: {exc}"
                ) from exc
            blocks.append((start, value))
            start = None
        else:
            body.append(line)
    if start is not None:
        raise ExampleBlockError(f"{source}:{start}: ```json fence is never closed")
    return blocks


def payload_after_tool(blocks: list[tuple[int, object]], name: str) -> tuple[dict, int, object]:
    """(outputSchema, payload line, payload) for the block that follows tool `name`'s definition."""
    for index, (_, block) in enumerate(blocks):
        if isinstance(block, dict) and block.get("name") == name and "outputSchema" in block:
            assert index + 1 < len(blocks), f"no block follows the {name} definition"
            line, payload = blocks[index + 1]
            return block["outputSchema"], line, payload
    raise AssertionError(f"no tool definition named {name} with an outputSchema")


def _drop_line(text: str, lineno: int) -> str:
    lines = text.splitlines()
    del lines[lineno - 1]
    return "\n".join(lines) + "\n"


def _closing_fence_line(text: str, opening: int) -> int:
    lines = text.splitlines()
    return next(n for n in range(opening + 1, len(lines) + 1) if lines[n - 1].strip() == "```")


def _walk(value: object):
    yield value
    if isinstance(value, dict):
        for child in value.values():
            yield from _walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk(child)


def tool_definitions(blocks: list[tuple[int, object]]) -> list[dict]:
    """Every dict, at any nesting depth, that has both `name` and `inputSchema`."""
    return [
        node
        for _, block in blocks
        for node in _walk(block)
        if isinstance(node, dict) and "name" in node and "inputSchema" in node
    ]


def _json_equal(a: object, b: object) -> bool:
    # Compare by JSON type: Python's True == 1 must not pass.
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        assert isinstance(b, dict)
        return a.keys() == b.keys() and all(_json_equal(a[k], b[k]) for k in a)
    if isinstance(a, list):
        assert isinstance(b, list)
        return len(a) == len(b) and all(_json_equal(x, y) for x, y in zip(a, b, strict=True))
    return a == b


def fallback_comparisons(blocks: list[tuple[int, object]]) -> list[tuple[int, bool]]:
    """(opening-fence line, equal?) for each serialized text copy compared to structuredContent."""
    compared: list[tuple[int, bool]] = []
    for line, block in blocks:
        for node in _walk(block):
            if not (
                isinstance(node, dict)
                and "structuredContent" in node
                and isinstance(node.get("content"), list)
            ):
                continue
            for item in node["content"]:
                if not (isinstance(item, dict) and item.get("type") == "text"):
                    continue
                try:
                    parsed = json.loads(item.get("text", ""))
                except (json.JSONDecodeError, TypeError):
                    continue
                if not isinstance(parsed, (dict, list)):
                    continue  # a scalar is prose, not a serialized copy
                compared.append((line, _json_equal(parsed, node["structuredContent"])))
    return compared


def fallback_mismatches(blocks: list[tuple[int, object]]) -> list[int]:
    """Opening-fence lines of blocks whose serialized text copy differs from structuredContent."""
    return sorted({line for line, equal in fallback_comparisons(blocks) if not equal})


def test_block_inventory_is_not_empty():
    text = EXAMPLES.read_text()
    blocks = json_blocks(text)
    assert len(blocks) >= MIN_JSON_BLOCKS
    assert len(tool_definitions(blocks)) >= MIN_TOOL_DEFINITIONS
    # every opening fence yields exactly one parsed block, counted independently of the parser
    assert [line for line, _ in blocks] == json_fence_lines(text)


def test_malformed_json_block_fails_with_its_opening_line():
    # mutation: remove the closing brace of the warehouse success payload (ex§12)
    text = EXAMPLES.read_text()
    _, opening, _ = payload_after_tool(json_blocks(text), "warehouse_query")
    closing = _closing_fence_line(text, opening)
    assert text.splitlines()[closing - 2] == "}"
    with pytest.raises(ExampleBlockError, match=rf":{opening}: .*does not parse"):
        json_blocks(_drop_line(text, closing - 1))


def test_unclosed_json_fence_fails_with_its_opening_line():
    text = EXAMPLES.read_text()
    last = json_fence_lines(text)[-1]
    with pytest.raises(ExampleBlockError, match=rf":{last}: .*never closed"):
        json_blocks(_drop_line(text, _closing_fence_line(text, last)))
    # mid-file: the swallowed next fence makes the body unparseable, reported at the same opening
    first = json_fence_lines(text)[0]
    with pytest.raises(ExampleBlockError, match=rf":{first}: "):
        json_blocks(_drop_line(text, _closing_fence_line(text, first)))


def test_nonfinite_constant_fails_and_names_its_source():
    for constant in ("NaN", "Infinity", "-Infinity"):
        with pytest.raises(ExampleBlockError, match=r"^other\.md:2: .*does not parse"):
            json_blocks(f'prose\n```json\n{{"x": {constant}}}\n```\n', source="other.md")


def test_warehouse_success_payload_conforms_to_its_output_schema():
    # ex§12 shows the structuredContent payload alone, right after the tool that declares it
    schema, _, payload = payload_after_tool(json_blocks(EXAMPLES.read_text()), "warehouse_query")
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    assert list(validator.iter_errors(payload)) == []
    # known positives: the same instrument rejects a payload the schema forbids
    assert isinstance(payload, dict)
    missing = {k: v for k, v in payload.items() if k != "row_count"}
    assert list(validator.iter_errors(missing))
    assert list(validator.iter_errors({**payload, "unexpected": 1}))


def test_every_tool_definition_publishes_an_output_schema():
    missing = [
        d["name"]
        for d in tool_definitions(json_blocks(EXAMPLES.read_text()))
        if "outputSchema" not in d
    ]
    assert missing == []


def test_serialized_text_fallback_equals_structured_content():
    # any dict holding both `structuredContent` and a `content` list: each text block that
    # parses as a JSON object or array must equal structuredContent ([3.content-types])
    blocks = json_blocks(EXAMPLES.read_text())
    assert fallback_comparisons(blocks), "no text block was compared; the check is vacuous"
    assert fallback_mismatches(blocks) == []


def test_fallback_status_tool_mirrors_expiry_and_result_location():
    statuses = [
        b["status"]
        for _, b in json_blocks(EXAMPLES.read_text())
        if isinstance(b, dict)
        and isinstance(b.get("status"), dict)
        and b["status"].get("tool") == "slack_get_export_status"
    ]
    assert all("expires_at" in s for s in statuses)
    assert any(s.get("terminal") is True and "result_uri" in s for s in statuses)
    assert any(s.get("terminal") is False for s in statuses)


def test_listen_example_acknowledges_before_notifying():
    messages = [
        (line, b)
        for line, b in json_blocks(EXAMPLES.read_text())
        if isinstance(b, dict) and "method" in b
    ]
    listen = [b for _, b in messages if b["method"] == "subscriptions/listen"]
    assert len(listen) == 1
    listen_id = listen[0]["id"]
    ack = [
        (line, b)
        for line, b in messages
        if b["method"] == "notifications/subscriptions/acknowledged"
    ]
    upd = [(line, b) for line, b in messages if b["method"] == "notifications/resources/updated"]
    assert len(ack) == 1
    assert upd
    assert ack[0][0] < upd[0][0]
    sub_id = "io.modelcontextprotocol/subscriptionId"
    assert _json_equal(ack[0][1]["params"]["_meta"][sub_id], listen_id)
    assert _json_equal(upd[0][1]["params"]["_meta"][sub_id], listen_id)
    assert ack[0][1]["params"]["notifications"] == {
        "resourcesListChanged": True,
        "resourceSubscriptions": ["slack://workspace/T0123/flags"],
    }


def oversized_field_example(blocks: list[tuple[int, object]]) -> tuple[dict, dict]:
    """(outputSchema fragment, payload) of ex§2b: the fragment block and the block after it."""
    for index, (_, block) in enumerate(blocks):
        if isinstance(block, dict) and "text_truncated" in block and "messages" not in block:
            assert index + 1 < len(blocks), "no payload follows the ex§2b schema fragment"
            payload = blocks[index + 1][1]
            assert isinstance(payload, dict)
            return block, payload
    raise AssertionError("no ex§2b schema fragment declaring text_truncated")


def field_bound_violations(fragment: dict, payload: dict) -> list[str]:
    """Ways the ex§2b pair breaks `[8.field-bounds]` or `[8.follow-on-ids]`."""
    found: list[str] = []
    limit = fragment.get("text", {}).get("maxLength")
    if isinstance(limit, bool) or not isinstance(limit, int):
        return ["text declares no maxLength"]
    if "truncated" in payload or "text_truncated" in payload:
        found.append("a cut field is signalled on the envelope")
    cut = [m for m in payload.get("messages", []) if m.get("text_truncated") is True]
    if not cut:
        found.append("no item carries text_truncated: true")
    validator = Draft202012Validator({"type": "object", "properties": fragment})
    for item in payload.get("messages", []):
        found += [f"item breaks the fragment: {e.message}" for e in validator.iter_errors(item)]
        found += [f"item lacks {key}" for key in ("channel_id", "ts") if key not in item]
    for item in cut:
        size = item.get("text_chars")
        if isinstance(size, bool) or not isinstance(size, int) or size <= limit:
            found.append("a cut item does not report a whole size above the maximum")
    return found


def test_oversized_field_example_bounds_marks_and_keeps_ids():
    fragment, payload = oversized_field_example(json_blocks(EXAMPLES.read_text()))
    assert field_bound_violations(fragment, payload) == []
    # known positives: each property the example teaches, removed, is reported
    item = payload["messages"][0]
    limit = fragment["text"]["maxLength"]

    def with_item(**changes: object) -> dict:
        return {**payload, "messages": [{**item, **changes}]}

    def without(key: str) -> dict:
        return {**payload, "messages": [{k: v for k, v in item.items() if k != key}]}

    unbounded = {
        **fragment,
        "text": {k: v for k, v in fragment["text"].items() if k != "maxLength"},
    }
    assert field_bound_violations(unbounded, payload) == ["text declares no maxLength"]
    assert field_bound_violations(fragment, with_item(text="x" * (limit + 1)))
    assert field_bound_violations(fragment, {**without("text_truncated"), "truncated": True})
    assert field_bound_violations(fragment, without("text_truncated"))
    assert field_bound_violations(fragment, without("channel_id"))
    assert field_bound_violations(fragment, without("ts"))
    assert field_bound_violations(fragment, with_item(text_chars=limit))


def test_concise_message_rows_keep_the_channel_id():
    # ex§2: the concise rows are the `messages` items with a `preview` and no `text`
    rows = [
        m
        for _, block in json_blocks(EXAMPLES.read_text())
        if isinstance(block, dict)
        for m in block.get("messages", [])
        if "preview" in m and "text" not in m
    ]
    assert rows, "no concise message row was found; the check is vacuous"
    assert all("channel_id" in m and "ts" in m for m in rows)
