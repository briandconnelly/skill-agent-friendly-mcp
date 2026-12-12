- When writing markdown, use one sentence per line for easy diffs
- Commit messages follow conventional commits
- Branch from `dev` and open pull requests against `dev` (`gh pr create --base dev`).
  `main` is the runtime tree that `.github/workflows/publish-runtime.yml` builds from `dev` with `scripts/build-release-tree.py`; never commit to it or target it.
  GitHub closes issues from `Fixes #N` only on merges into the default branch, which is `main`, so close an issue by hand once its fix merges into `dev`
- A link in a shipped file (`agent-friendly-mcp/SKILL.md`, `agent-friendly-mcp/references/`) must not point into `agent-friendly-mcp/tests/` or `agent-friendly-mcp/decisions/`, which `main` does not carry; link to `https://github.com/briandconnelly/skill-agent-friendly-mcp/blob/dev/...` instead
- `CHANGELOG.md` records every user-visible change under `## [Unreleased]`, in the pull request that makes it; dev-only changes (tests, scripts, evidence) stay out of it
- A normative rule has exactly one home. Every other file points at it and does not paraphrase it — two statements of one rule diverge silently, and nothing fails when they do
- Run every check with `prek run --all-files`
- Agents never merge pull requests, approve them, or create tags or releases; a human maintainer does all three
