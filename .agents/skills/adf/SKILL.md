---
name: adf
description: Guide repository implementation tasks with the pinned Agentic Development Framework in the current coding session. Use for code changes, corrections and verification.
---

Read AGENTS.md, the active task and the acceptance checks. Use the existing
session and its actual permissions. Prefer the native runner for bounded edits.
Do not start a nested agent. Do not copy the framework into application code.

Reuse before build. Check the affected behavior against native support and
reviewed upstream options. Replace before duplicating only with evidence of
equivalence, safe licensing and rollback. For a small fix a local check suffices.

For shared or hard limits, first run the installed framework's offline
`python -IB -m agentic_development_framework.preflight` as described in
`docs/NATIVE-SESSIONS.md`. Include every required capability. Stop on blocked
or missing checks. Use only a host-confirmed remaining allocation, deduct
elapsed work, and pass the time, iteration and no-progress limits to the native command.
For the last iteration use `--max-iterations 1 --no-progress-limit 1`. Keep the
chosen model. A plan cannot authorize a switch, private review or external
memory. Never grant permissions by abbreviation.

1. Locate the project's verified launcher in scripts/check-framework.sh or
   scripts/check-framework-pilot.sh. Use the documented private source and pin.
   For framework development use the locked environment and
   `python -IB -m agentic_development_framework.native` directly.
2. Select the existing task list, exact editable paths, protected acceptance
   spec and a reviewed Python gate that tests the requested behavior. Use
   disposable task inputs for a bounded change without an existing task file.
   Record the outcome in the project's canonical issue or PR. Never weaken a
   test or add a permanent parallel tracker to satisfy this protocol.
3. Start the launcher with `--native-session --provider codex` (or copilot,
   claude, gemini, other). Keep stdin open in a persistent POSIX terminal.
   The direct Python invocation omits --native-session. Use --help for options.
   Review the gate script, its dependencies, the target root and side effects
   before asserting --authorize and --permissions-reviewed. The labels and
   flags grant no permissions. Use a fresh state and handover path per task list.

Example arguments after the provider, adapted to the approved files:

```sh
--root . --tasks specs/001/tasks.md --context src/example.py \
--state .specify/native/state.json --handover .specify/native/handover.json \
--protect specs/001/spec.md --protect tests/check.py \
--gate '{"name":"unit","argv":["@python","tests/check.py"],"task_ids":["T001"],"protected_paths":["tests/check.py"],"target_paths":["src/example.py"],"acceptance_paths":["specs/001/spec.md"]}'
```

4. Read the task_id in each task event. Edit only that task's targets. The
   prompt stays local. Send a single line to the same process using its fresh
   receipt, `verify RECEIPT`, `decision RECEIPT` or `stop RECEIPT`. Never
   change the checkboxes, protected inputs or checkpoint yourself.
5. Require a completed final report and exit zero. Inspect evidence and obtain
   the project's required review separately. Reconcile partial effects before
   resuming. Never automatically replay an interrupted pass. If the host lacks
   a persistent terminal, private access or suitable gates, record the missing
   native check and follow the project's regular review and test requirements.
   Never describe fallback as runner execution. Keep credentials, raw prompts
   and transcripts out of records.
