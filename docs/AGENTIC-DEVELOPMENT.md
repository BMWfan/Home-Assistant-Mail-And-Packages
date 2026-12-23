# Agentic development in Mail and Packages

Use [AGENTS.md](../AGENTS.md) and the [reviewed framework instructions](../.github/copilot-instructions.md)
for all coding agents. The [manifest](../.github/agentic-methodology-manifest.json)
identifies that instruction snapshot independently of the executable pilot.
No private access is needed for ordinary development, CI or production.

## Scope and evidence

Use the active GitHub issue and draft PR as the record. Check related work and
obtain agreement on the plan and branch. Use the framework
guidance to scope planning and review to risk. Document compatibility,
migration and rollback for changes that affect existing installations.
Preserve project security rules, release gates and product specifications.

Trace each acceptance criterion to a task, changed paths and positive and
negative checks. Diagnose failures and rerun after a correction. Stop repeated
attempts without progress. Record the exact product revision, commands, results, CI
links, gaps and separate review findings. Keep blocked, skipped, failed and
passing checks distinct. Only the owner can authorize merge or publication.

Treat the Home Assistant integration and dashboard card as separate products.
Document supported versions, entity attributes, events and service contracts
before changing either side. Use synthetic data. Report mock tests separately
from paired Home Assistant results and never infer live provider support.

## Handover

Use the framework Handover contract or its plain-text equivalent in the active
issue or draft PR. Include status, scope, approved decisions, branch and SHA,
completed tasks, evidence links, open items, risks, limitations and the next
testable action. Check the current head and approvals before resuming.
Keep context scoped. Record token savings only with comparable complete
counters, otherwise mark them unmeasured.

Propose reusable lessons with evidence and a tested prevention in the PR.
Verify approved lessons against current sources before reuse. No automatic
policy changes, local lesson database, hooks or agent dispatch. Never include
credentials, raw prompts, personal data or production documents.

## Native coding sessions

Use the repository's `.agents/skills/adf/SKILL.md` before editing. The same
pinned package serves Codex and other terminal clients. The instruction
manifest identifies the offline text only. Start the verified launcher with
`bash scripts/check-framework-pilot.sh --native-session --help` for options.
Use the private source setup below. Running without arguments retains the
existing verification mode. Review permissions and gate inputs before a
live pass. Returning to the previous pin and entry files restores the prior
workflow. No application or production access is required.

## Optional framework check

For framework changes use Bash, Git, sha256sum, uv, Python 3.12 (ADF launcher only; product CI is unchanged) and the
approved build dependencies. Set FRAMEWORK_COMMIT privately to the approved
full lowercase Git revision. Its SHA-256 digest is checked before installation.
Keep the revision, clone URL and raw installation logs out of public evidence.
Disable shell tracing. Set FRAMEWORK_GIT_URL privately to the authorized
HTTPS clone URL with a Git credential helper, or a file:/// URL for a trusted
local Git clone. Verify its origin, pinned commit and object integrity with
git fsck before use. Do not embed credentials or use an untrusted source.
The build executes code from that source before installation checks run.

```bash
bash scripts/check-framework-pilot.sh
```

The [script](../scripts/check-framework-pilot.sh) pins the full Git revision,
distribution version and bundled security guidance digest. It installs into
a disposable environment and checks provenance, dependency absence, a missing
task list and its correction, an escaping symlink, incomplete and completed
evidence and handover serialization. A passing fixture grants no acceptance.

## Migration and rollback

Existing product specifications remain valid. No local tooling, templates or lesson data are
imported into the central framework.

For updates, verify owner approval and upstream CI for the exact revision,
review the guidance and change the three pins together. Run the pilot on the
candidate and previous pin in separate environments. Record results in the PR.
To undo a pin update revert its commit. To undo the migration, revert
the entire PR (all commits in reverse order if merged individually). No
application data migration or runtime rollback is needed.

## Qualified launcher refresh

The development-only launcher also supports `--preflight` and `--guidance`.
Use the independent, reviewed private framework checkout's
`docs/NATIVE-SESSIONS.md` before using these modes. Hard/shared time or
iteration limits require an actual host-confirmed remaining allocation;
stop if a required capability is blocked or missing. Preserve the review
reserve. Do not invent token counters or drop a constraint on retry.
The launcher requires an installed Python 3.12, blocks automatic Python
downloads and uses a disposable cache. This does not change the Home
Assistant or Node product test matrix. Keep the private revision and
credential material out of public evidence. Normal product checks and
owner review remain required.
