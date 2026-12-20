# Mailbox lifecycle and verification

Test branch only. Back up the entire stopped HA configuration before upgrading.
Keep the integration and paired card at compatible revisions. On first load a
single configured mailbox imports the old tracking store. With multiple entries
the old store is quarantined. Verify ownership offline and re-add the numbers
through the intended mailbox. The migration marker prevents reassignment after
removal. Preserve both the marker and original store. For rollback stop HA and
restore the backup and previous code together. Later tracking edits will need
manual reconciliation. Files in www remain accessible to anyone knowing the URL.

Use config_entry_id from the tracking sensor when calling add/remove services
with multiple mailboxes. The paired card supports tracking_schema_version 1.
Delivery event entities are opt-in. The initial scan seeds counts. No tracking
numbers or addresses are included in the versioned count events.

## Regression matrix

Synthetic fixtures, Python 3.14.8, HA 2026.12.2, pytest with --disable-socket
(loopback allowed), --cov=custom_components/mail_and_packages/ --cov-branch.
The comparison uses 238a163 (659 tests), after the original paired d059f378
baseline on HA 2026.11.0. The baseline missed the 90% combined gate.
The candidate passed 686 tests. CI enforces 95% line coverage. Branch coverage
is measured separately. No production mail, OAuth, or live carrier calls.

Module | Lines before → after | Branches before → after
---|---:|---:
__init__.py | 84.54% → 96.83% | 84.62% → 90.91%
application_credentials.py | 100.00% → 100.00% | 100.00% → 100.00%
binary_sensor.py | 100.00% → 100.00% | 100.00% → 100.00%
button.py | 95.83% → 95.83% | 100.00% → 100.00%
calendar.py | 60.27% → 100.00% | 31.25% → 100.00%
camera.py | 90.09% → 99.70% | 90.57% → 94.23%
config_flow.py | 89.85% → 98.66% | 86.61% → 95.16%
const.py | 100.00% → 100.00% | 100.00% → 100.00%
coordinator.py | 86.49% → 96.25% | 82.18% → 91.41%
diagnostics.py | 100.00% → 100.00% | 100.00% → 100.00%
entity.py | 100.00% → 100.00% | 100.00% → 100.00%
event.py | 95.12% → 100.00% | 50.00% → 75.00%
helpers.py | 100.00% → 100.00% | 85.71% → 85.71%
repairs.py | 70.73% → 85.71% | 54.17% → 63.89%
sensor.py | 92.39% → 98.92% | 77.63% → 86.84%
shippers/__init__.py | 100.00% → 100.00% | 100.00% → 100.00%
shippers/amazon.py | 99.68% → 99.68% | 89.24% → 89.24%
shippers/base.py | 100.00% → 100.00% | 100.00% → 100.00%
shippers/dhl_briefankundigung.py | 39.49% → 100.00% | 11.90% → 97.62%
shippers/generic.py | 99.36% → 99.36% | 95.27% → 95.27%
shippers/post_de.py | 100.00% → 100.00% | 96.43% → 96.43%
shippers/universal.py | 89.19% → 93.06% | 73.08% → 81.67%
shippers/usps.py | 100.00% → 100.00% | 89.06% → 89.06%
system_health.py | 0.00% → 100.00% | 0.00% → 75.00%
tracking/__init__.py | 100.00% → 100.00% | 100.00% → 100.00%
tracking/seventeen_track.py | 86.25% → 98.85% | 76.92% → 93.33%
utils/__init__.py | 100.00% → 100.00% | 100.00% → 100.00%
utils/amazon.py | 98.01% → 98.01% | 91.82% → 91.82%
utils/cache.py | 100.00% → 100.00% | 81.58% → 81.58%
utils/date.py | 100.00% → 100.00% | 100.00% → 100.00%
utils/email.py | 100.00% → 100.00% | 97.62% → 97.62%
utils/image.py | 100.00% → 100.00% | 94.23% → 94.23%
utils/imap.py | 91.12% → 94.56% | 83.90% → 89.41%
utils/shipper.py | 100.00% → 100.00% | 96.67% → 96.67%
Total | 90.41% → 97.93% | 84.39% → 91.30%

## Release checklist

- [ ] Verify first refresh, retry, unload, reload and removal with two synthetic accounts.
- [ ] Check existing entity IDs, device links and disabled entities after upgrade.
- [ ] Check isolated tracking mutations, throttling, repairs and both delivery events.
- [ ] Exercise the paired card with legacy and v1 payloads on desktop and mobile.
- [ ] Confirm backup restore in a disposable instance and review latest HA changes.
- [ ] Obtain independent review and explicit owner approval before release.

## Unreleased changes and distribution audit

The candidate isolates tracking by mailbox, requires explicit targeting in
multi-entry setups, and adds count-only events. Existing entity IDs remain
unchanged. Deploy the companion card before enabling multi-entry mutations.
The manifest routes support to the fork. Upstream attribution remains intact.
The runtime dependencies include Beautiful Soup, dateparser, aioimaplib and
AnyIO. Pillow is supplied by HA. The CI-specific JSON substitution is confined
to the disposable test environment.

In a clean Python 3.14 environment install tox 4.32.0 and run
`tox -e lint,mypy,py314`. The latter checks resolved dependencies, audits the
isolated environment, blocks external test sockets and writes coverage.xml.
The paired legacy baseline uses HA 2026.11.0. The fork test target is
2026.12.2. The declared HACS minimum 2025.5.0 is historical and unverified
for this candidate. Confirm support before publishing. The HACS integration
uses a custom repository, not a separate Marketplace listing. Check HACS and
hassfest on the final commit. For an approved release check the tag-derived
manifest version and ensure mail_and_packages.zip contains manifest.json at
its root. Retain the previous tag and a matching full backup for rollback.
