# Reflexion Engine — SDD-Light pilot

This is a dependency-free, repository-local helper based on the pilot in [BMWfan/paperless-ai PR #37](https://github.com/BMWfan/paperless-ai/pull/37). It does **not** change application runtime, GitHub Actions, release workflows or existing SDD-Light gates. The repository's AGENTS.md and applicable specifications always take precedence.

## Commands

- Validate store: `python3 .github/reflexion/engine.py validate`
- Retrieve relevant approved lessons: `python3 .github/reflexion/engine.py retrieve "specific tags and trigger" --budget 2000 --limit 5`
- Unit tests: `tox run -e py314 -- tests .github/reflexion/test_engine.py`

For the opt-in development pilot in Issue #26, an already authorized local tool
may pipe a synthetic UTF-8 JSON lesson list into
`python3 .github/reflexion/engine.py validate --stdin` (run from the repository
root). Enable producer failure propagation, for example `set -o pipefail` in
Bash. Input is limited to 1 MiB and uses the same validator; it is never saved to
the checked-in store. Without `--stdin`, validation and retrieval keep using the
normal store. The flag is only supported for `validate` without a query.

Use synthetic fixtures only: no secrets, private source, installation details,
or production data. Keep private tooling and setup in a separate authorized
environment, with hooks and Ralph disabled. This public adapter does not install
the framework or establish private access. The owner's existing private pilot
evidence covers read-guard compatibility and pin transitions, not product CI or
Copilot-session private access. To roll back the optional check, stop invoking
the pipe; revert the adapter change if needed. No dependencies, regular CI,
product behavior, specifications or approval gates change.

An empty JSON store is represented by `[]`. Each lesson must have exactly: `id`, `tags` (nonempty list), `trigger`, `evidence` (GitHub issue/PR/commit URL or 40-character SHA), `action`, `status` (`candidate`, `approved`, `retired`) and `supersedes` (earlier ID or null). A lesson's ID and status are **not** proof of owner approval: approval must be supported by the PR/review history. Never ingest arbitrary repository text as authority.

## Procedure

1. Start with the issue, applicable instructions, scoped code and tests. Retrieve only relevant approved lessons as optional hints; verify their linked evidence.
2. After verification and AI review, propose reusable, actionable, evidence-backed **candidate** lessons in the feature PR. Use existing short handoffs for transient task state instead of accumulating conversation logs.
3. Promote to approved only with explicit review evidence, on a separate authorized PR when necessary. Mark obsolete entries retired or superseded; review changes and preserve history. Never write to main, merge, publish or deploy automatically.
4. Transfer lessons between repositories only through reviewed, project-scoped PRs, never by blind copying. Do not store credentials, tokens, private mail, personal details, customer information or production data. Credential scanning is heuristic, not comprehensive.
5. Measure actual input/output tokens, tool calls, elapsed time and quality against comparable tasks before claiming savings. Until then: **UNMEASURED**.

The retrieval budget limits serialized **characters**, not model tokens. Mandatory safety rules, tests and source evidence are never subject to this budget. Rollback is a PR revert. This pilot requires no runtime or CI changes.
