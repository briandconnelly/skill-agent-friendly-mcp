# Changelog

All notable user-visible changes to this skill are recorded here.

## [Unreleased]

### Added

- `[8.field-bounds]`: a single field that can grow without limit gets a declared maximum in every detail mode, a marker on the item when it is cut, and a callable that returns the rest; worked in the new `examples.md` ex§2b.
- `[8.follow-on-ids]`: concise responses keep the identifiers that follow-on calls take as arguments.

### Changed

- The skill moved from [briandconnelly/skills](https://github.com/briandconnelly/skills) to its own repository; install it from `briandconnelly/skill-agent-friendly-mcp`.
- Mentions of test and decision files now link to the `dev` branch, since installs no longer carry them.
- `examples.md` ex§2 now returns `channel_id` in its concise rows, which the reply path in ex§1 needs.
- `mcp-vs-cli.md` points at an agent-friendly-cli skill only where one is available.
