# agent-friendly-mcp

An agent skill with best practices for designing and auditing MCP (Model Context Protocol) servers that AI agents invoke directly.

See [`agent-friendly-mcp/SKILL.md`](agent-friendly-mcp/SKILL.md) for how it works.

## Installation

```bash
# GitHub CLI 2.90.0+ (for `gh skill install`)
gh skill install briandconnelly/skill-agent-friendly-mcp --agent claude-code --scope user

# Vercel Labs skills CLI
npx skills add briandconnelly/skill-agent-friendly-mcp
```

## Development

`main` holds only the files an install needs and is published automatically from `dev`.
Each publish commits the runtime tree for the current `dev` tip on top of `main`; a rerun of a run whose commit is no longer the `dev` tip publishes nothing.
Tests, fixtures, evidence, and decision records live on [`dev`](https://github.com/briandconnelly/skill-agent-friendly-mcp/tree/dev); open pull requests against it.
Run the checks with `prek run --all-files`.

This skill was developed in [briandconnelly/skills](https://github.com/briandconnelly/skills) until 2026-12-12; its history moved here with it, so issue and pull request numbers in older commit messages refer to that repository.

## License

MIT
