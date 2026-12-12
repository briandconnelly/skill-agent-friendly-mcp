- When writing markdown, use one sentence per line for easy diffs
- Commit messages follow conventional commits
- Branch from `dev` and open pull requests against `dev` (`gh pr create --base dev`).
  `main` is the runtime tree that `.github/workflows/publish-runtime.yml` builds from `dev` with `scripts/build-release-tree.py`; never commit to it or target it.
  GitHub closes issues from `Fixes #N` only on merges into the default branch, which is `main`, so close an issue by hand once its fix merges into `dev`
- An issue or pull request number written before 2026-12-12, in a commit message or a file, belongs to another repository, which the README's Development section names; never look one up or cite it as this repository's
- `ALLOW` and `SKILL_SUBTREES` in `scripts/build-release-tree.py` define what ships to `main`; add a new shipped path there.
  A link in a shipped file must not point at a path that does not ship; link to `https://github.com/briandconnelly/skill-agent-friendly-mcp/blob/dev/...` instead.
  `test_shipped_relative_links_resolve` in `scripts/tests/test_build_release_tree.py` checks relative links only, so check an absolute URL by hand
- `CHANGELOG.md` records every user-visible change under `## [Unreleased]`, in the pull request that makes it; dev-only changes (tests, scripts, evidence) stay out of it
- A normative rule has exactly one home, whether it is a rule the skill teaches or a process rule in this file.
  Every other file points at it and does not paraphrase it — two statements of one rule diverge silently, and nothing fails when they do
- `agent-friendly-mcp/tests/scenarios.md` is the home for how the skill's behaviour is tested and scored.
  Files in `agent-friendly-mcp/tests/runs/` are recorded evidence; edit one only as the Results section of `scenarios.md` allows
- `agent-friendly-mcp/decisions/` holds numbered records of design questions already settled; read the relevant record before reopening its question
- Run every check with `prek run --all-files`, which needs `uv` and `shellcheck` on `PATH`.
  `ruff-check --fix` rewrites files, so run it again after a failure that changed any
- Agents never merge pull requests, approve them, or create tags or releases; a human maintainer does all three
