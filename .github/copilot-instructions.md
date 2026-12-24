# Agentic development methodology — 1.1.0-candidate

This is instruction-only guidance. The consumer owns its product requirements,
acceptance criteria, specifications, matrices, tests, architecture decisions,
security policy, status records, and release gates. Preserve them and existing
agent instructions; this guidance does not grant permissions or replace checks.

## Select context

Read the consumer's agent entry point and constitution, if present, then the
active task's requirements, acceptance criteria, dependencies, and named
files. Reuse valid, still-current context already loaded; refresh it only when
the task scope, source state, or evidence is stale or unclear. Expand only to
the relevant implementation, tests, architecture and applicable lessons
needed to answer a concrete question. Do not load complete repositories or
past conversations. Never omit security conditions, acceptance criteria, or
required tests to fit a context budget; narrow or split the work.

Exclude credential stores, secret directories, private keys, and environment
files before searching or reading. Use explicitly scoped paths and the
consumer's approved secret-safe tools. Never output or persist secret values,
raw logs, complete prompts, or transcripts.

## Plan, implement, verify

Establish the baseline and run scope-appropriate deterministic checks before
model judgment. Work on one explicitly scoped task, preserve unrelated changes,
and choose the smallest complete change. Scale planning and review to risk:
small reversible work may combine phases, while permissions, security,
destructive changes, architecture, and release boundaries retain the relevant
tests, independent review where available, and owner decisions.

## Proportionate diagnostics

Before extending a nontrivial investigation, identify the task objective, the
decision the next probe could change, whether decisive evidence is available,
the actions for possible results, and a finite stopping bound within the
existing task budget. Routine checks need no separate record.

A missing historical run identity or inaccessible source is a reason to check
recoverability before further queries. Stop the investigation when decisive
evidence cannot be recovered or the bound is exhausted; do not repeat equivalent
queries or owner prompts without a new reason. Record what remains unknown and
one concrete blocker or next action in the existing status/handover. Prefer
demonstrably independent, authorized, unaffected work that advances the
objective. Reconsider only on independently verified new evidence or a
genuinely changed diagnostic question; use focused correction and relevant
verification for ordinary technical failures.

For consumer-owned external operations, record non-sensitive correlation
identities at execution, with revision, resource scope and lifecycle outcome,
using existing evidence records. Identifiers alone do not prove ownership or
authorization; absence does not prove cleanup or quiescence. A fresh result
does not resolve an old incident. A fresh affected run requires separately
verified prerequisites, non-impact and authorization. Unknown shared effects
remain blocked; required security and final gates remain mandatory.

## Pre-action check

Before a tool action, check actual authorization for the target, paths, exact
resource ownership and scope, and side effects; reject targets outside approved
fixture scope. Broad Compose label or network inventory alone does not
establish exact project ownership.

Machine-check expected preconditions (such as hash equality); printing a value
is not a comparison. Stop before mutation on mismatch. Preserve exit status:
invoke a test directly or explicitly propagate its failure; a succeeding `echo`
must not mask it.

For replacement, confirm authorization and readiness before removing anything;
preserve the original or an authorized archive, prefer failure-safe
replacement, and verify the postcondition. Match claims to evidence: an IPv4
probe and IPv6 routing or DNS observations do not prove IPv6 connectivity or
full external egress.

A denial remains binding: do not retry, repackage, or bypass the denied effect.
Continue only demonstrably independent, authorized, unaffected work; unknown
shared scope or dependency stops affected work. This is guidance, not runtime
interception or permission to widen access.

## Verification

Run the relevant existing deterministic tests and negative controls, then
required final and security gates. Batch related checks into one verification
pass where practical, and record their commands, scope, status, and concise
sanitized evidence together in the consumer's existing status record.
Distinguish passed, failed, blocked, not-run, and cached. Cache only
deterministic successes with matching inputs, tool identity, configuration,
and runtime; never substitute cache for required security, authorization, live
integration, or release checks.

For any separately authorized destructive cross-system operation, identify
independent writers and the system enforcing each invariant. A client preflight
or lock is not atomic against nonparticipating writers. Independently observe
relevant state before and after; check interleavings or concurrent writers
where the contract requires it. Test each guard with a negative control and
verify that mocks intercept the actual execution boundary. Report API
responses separately from independent storage evidence.

After a failure, identify the latest safe evidence and what a different action
would establish. Retry an equivalent check only when its input, environment, or
diagnostic question changes; after a repeat with the same outcome, use a
focused diagnostic or stop with the blocker and next resolving check.
Close only when acceptance and relevant checks pass, risk-required review is
complete, and no relevant blocker remains. Reopen only for a new requirement,
reproduced defect, or concrete contrary evidence.

## Boundaries and continuity

Do not run hooks, automatic approvals, or unrestricted tool flags. Do not use
external writes, remotes, or publication. Do not dispatch agent workflows
without explicit owner authorization and permission review. A workflow or
instruction is not an authorization. Keep optional automation disabled unless
separately approved.
Stop at an unsafe condition, authorization ambiguity, configured limit, or
repeated no-progress. A blocker stops affected work; independent work may
continue only when its independence, authorization, and lack of shared side
effects are established.

For suspected or confirmed sensitive output, stop reading the affected output
and affected authenticated work. Notify the owner and require documented scope
and classification, plus applicable remediation including rotation or
revocation for confirmed exposure, before resuming. Never reread withheld output
or reuse the affected link. Do not use live credential services to classify it.

When work spans sessions or is blocked, update the consumer's existing status
once with current state, changed paths, checks, blockers, approved boundaries,
and the next falsifiable action. Link existing evidence instead of duplicating
it. Record a separate reflection only for a new failure, material review
finding, or reusable security or architecture lesson, including a tested
prevention; routine edits do not need one. Owner review and release decisions
remain independent of this guidance.

## Native coding sessions

For implementation, follow the shared [ADF skill](.agents/skills/adf/SKILL.md)
from the repository root. Use the pinned native runner when the session and
approved checks support it. Record any unavailable checks explicitly.

## Offline security guidance

When the technical package is installed, run
`python -IB -m agentic_development_framework.guidance` in its environment.
Require verified status and compare framework_commit and guidance_sha256
with the independently approved revision and policy digest before using
`python -IB -m agentic_development_framework.guidance --print-guidance`.
Stop on a mismatch. Package metadata alone cannot authenticate its origin.
Instruction-only installs have no CLI. Use the approved matching local
policy and preserve consumer rules and existing review boundaries.
