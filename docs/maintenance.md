# Maintenance monitoring

Scope is #14, separate from #3, #12 and the read-only upstream audit #13.
The weekly Monday 07:23 UTC cron lives in maintenance-monitor.yml. Run the
workflow manually for a read-only dry run. Disable the workflow to stop it.
Use the report artifact and summary to diagnose source failures. The previous
successful state survives failed observations. Artifacts expire after 90 days
for state and 30 for reports. State is scoped by repository, ref and config.
Reviewed values in .github/maintenance-monitor.yml only change via reviewed PR.
The default branch check fails closed on upstream branch drift.

The collector polls latest stable releases, master and dev heads, the 30 most
recently updated upstream PRs and 20 official developer articles. It can miss
older intermediate revisions. Match signals are triage hints. Validate the
cited change before marking it adopt, adapt, defer or reject. Only a compatibility
check is proposed automatically. Unknown impact and effort require review.

| Target | Python | Evidence and remaining checks |
| --- | --- | --- |
| HA 2026.11.0 | 3.14 | Legacy paired card workflow |
| HA 2026.12.2 | 3.14 | #35 synthetic multi-entry, migration, tracking and entity regression suite |
| HA 2026.12.3 | >=3.14.2 | 686 tests passed on Python 3.14.8 with Core and pytest-homeassistant 2026.12.3 over the isolated 2026.12.2 dependency set |
| Upstream 0.6.12, master and dev | n/a | #13 reviewed baseline. Verify every new delta against fork contracts |

Run python -m unittest discover -s tests_maintenance after installing the
workflow's pinned PyYAML and defusedxml versions. Test all sources with
python .github/actions/maintenance-monitor/monitor.py --config .github/maintenance-monitor.yml.
No production HA or mailbox is required.

Issue creation is off by default. Only owner-enabled scheduled runs on master
can use the separate issues-write job. The gate checks the original BMWfan
repository ID `1275515912`, not its mutable name, so repository renames cannot
disable the approved schedule or enable writes in a different repository. Set the repository Actions variable
MAINTENANCE_ISSUES to true to opt in after reviewing the dry run. Remove it to
stop writes. The first run may include current relevant feed entries. Stable
source URL markers match bot-created issues including closed ones. A new PR
head appends evidence to the existing open issue. An unsuccessful write can
retry on the next scan. No automatic closing or reopening.

Copilot app installation, assignment permission and seat entitlement have not
been verified. Activation is manual only. The owner checks eligibility and
approves a scoped low-risk change before assigning it. Require a feature branch,
draft PR, synthetic tests and independent review. Escalate security, migration
and high-risk changes. Hosted minutes, artifact storage and any manually started
agent sessions may incur costs. No release, deployment, approval or merge job.
