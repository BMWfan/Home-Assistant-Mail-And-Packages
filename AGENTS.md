# Mail and Packages

For implementation tasks use the [shared ADF skill](.agents/skills/adf/SKILL.md)
and the pinned native session launcher. Apply the same checks to every coding
agent. Record any unavailable native steps and retain all project gates.

## Agentic development

Follow the [framework instructions](.github/copilot-instructions.md) and
[project guide](docs/AGENTIC-DEVELOPMENT.md). Work on an isolated branch,
open a draft PR and record acceptance criteria, verification and independent
review there. Merge, publication and deployment each require explicit owner
approval. Keep CI and release workflows unchanged unless explicitly in scope.

# Infrastructure & Environment

This section describes the *dev environment*, not the code -- read this
before touching anything, especially in a fresh session with no memory of
prior work here.

## What this is

Two things exist for this project, do not confuse them:

- **Production**: a real Home Assistant instance at
  `homeassistant.mack-cloud.de` (behind Cloudflare, mTLS client
  certificate required -- browser needs that cert or an
  AutoSelectCertificateForUrls policy entry for the domain, or it just
  hangs on "Unable to connect"). Real mailbox, real home automation
  alongside it. Installed via HACS from tagged GitHub releases
  (`vX.Y.Z-testNN`), not from source.
- **Dev**: a disposable plain-Docker HA instance (no HAOS/Supervisor,
  `ghcr.io/home-assistant/home-assistant:stable` via `docker compose`,
  container `mail_and_packages_dev`) with this repo's
  `custom_components/mail_and_packages/` bind-mounted live -- code
  changes take effect on container restart, no HACS/release/tag cycle
  needed. See `docker-compose.yml` + `HANDOFF.md` for the full setup,
  including the optional companion-card mount.

**Never assume a finding on one applies to the other** -- different entity
IDs, different `.storage/`, different auth path (dev commonly uses simple
IMAP password auth; prod's config entry uses Office365 OAuth, which can
expire and needs a Repairs-UI reauth -- that already happened once this
project's life, see `HANDOFF_HISTORY.md`).

## Starting the dev container

```bash
cp .env.example .env    # fill in HA_OWNER_USERNAME/PASSWORD to skip onboarding
docker compose up -d
docker compose ps        # confirm "healthy", not just "running"
```

`bootstrap-owner` creates the HA owner account non-interactively if
`HA_OWNER_*` are set; otherwise onboard manually in the browser once. If HA
flags "country not configured" afterward: `pip install websockets && python3
scripts/set-core-config.py`.

## Known pitfalls specific to this setup

- IMAP `SEARCH` does not descend into subfolders -- a mail rule filing
  carrier mail into e.g. `INBOX/Online-Shops/Amazon` makes it invisible to
  a scan configured for `INBOX` alone, and it looks exactly like broken
  carrier detection. This already caused one false "detection is broken"
  report; check the configured folder(s) before touching detection code.
- The dev container's `bootstrap-owner` only handles HA's own onboarding.
  The `mail_and_packages` config flow itself (IMAP credentials, 17track
  key) is separate and always manual.
- A `docker compose up` that changes any volume/mount on the
  `homeassistant` service forces a recreate, not just a restart -- brief
  downtime, harmless here, but don't be surprised by it.


## Build und Test

- Für dieses Projekt (Home Assistant Custom Integration, kein Build-Schritt):
  - Syntax-/Build-Check: `python -m py_compile <geänderte .py-Dateien>`
  - Tests: `tox -e py314` (unter Windows nur via WSL/Linux lauffähig, da Home Assistant `fcntl` benötigt)
  - Linting: `ruff check .` und `ruff format --check .`
  - Type-Check: `mypy custom_components/mail_and_packages/`
- Jede signifikante Änderung muss:
  - ohne Build-Fehler abschließen.
  - alle existierenden Tests erfüllen.
  - keine neuen Lint-Errors einführen.

## Scope und Änderungen

- Architekturänderungen erfordern eine ausdrückliche Freigabe.

- Shared/Basismodule:
  - Vermeide Änderungen an den Kernmodulen `custom_components/mail_and_packages/__init__.py`, `const.py`, `coordinator.py`, `utils/` und `shippers/base.py` ohne explizite Erlaubnis.
  - Bei Änderungen an Shared-Basismodulen:
    - Tests müssen alle durchlaufen.
    - Keine Breaking Changes in öffentlichen Schnittstellen ohne explizite Sign-off.

- Existing Code:
  - Keine Refactorings oder Aufräumaktivitäten im laufenden Code, die nicht im Auftrag explizit gefordert sind.
  - Änderungen nur in den im Prompt definierten Verzeichnissen und Dateien.

## Qualitätsstandards

- Jede Änderung muss:
  - semantisch sinnvolle Message im Commit haben (Conventional Commits, z.B. `fix(imap): ...`).
  - keine Debugging- oder provisorischen Werte einbringen.
  - nach der Änderung lokal konsistent sein (Build, Tests).

# Projektüberblick und Repository-Standards

## 1. Project Overview & Architecture

This repository is a **Home Assistant Custom Integration** that connects to an IMAP email server, parses email notifications from various shipping carriers (USPS, FedEx, UPS, DHL, Amazon, Evri/Hermes, etc.), and exposes sensors and cameras to track mail and package deliveries in real-time.

### Core Directory Structure
- `custom_components/mail_and_packages/`: Contains the integration code.
  - `__init__.py`: Component setup, setup entries, unloading, and coordinator.
  - `const.py`: Shared constants, domains, config keys, and sensor descriptions.
  - `config_flow.py`: Setup flows and options flow handlers.
  - `sensor.py`: Home Assistant sensor entities representing delivery counts/status.
  - `camera.py`: Home Assistant camera entities that show mail scans or shipper status images.
  - `shippers/`: Specific parsers matching individual carrier email formats.
  - `utils/`: IMAP connection and query utilities.
  - `manifest.json`: Home Assistant custom component metadata.
- `tests/`: Pytest suite.
  - `conftest.py`: Shared testing fixtures and mock IMAP client overrides.
  - `test_init.py`, `test_config_flow.py`, etc.: Integration and unit tests.

### IMAP Integration & Compatibility Guidelines
- **IMAP RFC Compliance**: All IMAP query keys and arguments used in search commands (e.g. `search()`) must strictly conform to the IMAP RFC specifications (e.g., RFC 3501). Do not use FETCH-specific section/body specifiers (like `BODY[TEXT]`) inside `SEARCH` commands; instead, use standard search keys such as `BODY` or `TEXT` to prevent setup/login timeouts or parse errors on strictly compliant IMAP servers.
- **Test Fidelity**: Keep mock IMAP structures and test assertions aligned with standard RFC query formatting so invalid query structures are not masked by test mocks.

## 2. Python Environment & Dependency Management

- Run `tox -e py314` with Python 3.14 as described in [CONTRIBUTING.md](CONTRIBUTING.md).
- Home Assistant and its official pytest package are pinned to 2026.12.2.
  Use the isolated tox environment to check dependencies, remove the vulnerable
  orjson distribution, verify the meteorjson replacement and audit before tests.

## 3. Code Style, Linting & Type Checking

- **Linter & Formatter**: **Ruff** (ersetzt `black`, `flake8`, `isort`, `pydocstyle`, `pylint`); Konfiguration in `pyproject.toml`.
- **Type Checker**: **mypy**; Konfiguration in `setup.cfg`.
- Auto-Format + Fixes: `ruff check --fix . && ruff format .`

## 4. Git Hooks (`pre-commit`)

- Hook-Definitionen: `.pre-commit-config.yaml`.
- Manuell ausführen: `pre-commit run --all-files`

## 5. CI/CD & Security Hardening Guidelines

When modifying or introducing new GitHub Actions workflows, adhere to the following rules:

### A. Pin Actions to Commit SHAs
Do **NOT** use version tags (e.g., `@v4`, `@master`, `@main`) for Actions. Pin them to full-length 40-character commit SHAs. Use comment tags to document human-readable versions:
```yaml
uses: actions/checkout@de0fac2e4500dabe0009e67214ff5f5447ce83dd # v4.4.4
```

### B. Use Step-Security Harden-Runner
Add `step-security/harden-runner` as the **first step** in every job running on hosted runners to monitor outbound traffic:
```yaml
- name: Harden Runner
  uses: step-security/harden-runner@5c7944e73c4c2a096b17a9cb74d65b6c2bbafbde # v2.9.1
  with:
    egress-policy: audit
```

### C. Restrict GITHUB_TOKEN Permissions
Specify minimal default permissions at the top level of each workflow:
```yaml
permissions:
  contents: read
```

### D. Conventional Commit PR Titles
All pull request titles must follow the Conventional Commits specification (e.g., `feat: ...`, `fix: ...`, `ci: ...`).
- Workflow checks: Managed via the `Semantic PR Check` action in `.github/workflows/semantic-pr.yaml`.
- Auto-labeling: Handled automatically by the built-in autolabeler in `.github/release-drafter.yml`.

## 6. Integration review

Record the tested Home Assistant release, official compatibility guidance and
relevant upstream changes since the last reviewed SHA. Link official sources
with their tag or SHA. For each relevant upstream commit, record whether to
adopt, adapt, defer or reject it and why. Protect entity IDs, options, tracking history, storage
and authentication with isolated regression tests. No autonomous repairs,
automatic merges, production data or live credentials.

### Compatibility and verification

- For every behavior or API change, identify the latest applicable **stable Home Assistant Core release** and its supported Python version; review its release notes, API changes, and deprecations before implementation and again during verification. Do not rely on dev-only APIs. Record the release/version reviewed and the compatibility result in the PR.
- Check the current Actions runs for the PR and report the actual coverage. The current CI workflow has a Python **3.14-only** matrix and runs `tox` (`lint`, `mypy`, `py314`) with read-only Ruff checks and a dependency audit before pytest, then coverage upload; the Validation workflow runs HACS and Hassfest checks. Do not imply that Actions tests multiple Python or Core versions unless the workflow matrix does. Update the documented matrix when CI changes.
- Keep HA tests isolated and deterministic; use fixtures, never production instances or live accounts. Verify focused tests and relevant Actions jobs, and distinguish automated evidence from manual or not-run checks.
- For every substantive integration PR, review the [companion card repository](https://github.com/BMWfan/Home-Assistant-Mail-And-Packages-Custom-Card) contract and link relevant card issues/PRs. Check entity registry auto-discovery, entity IDs/platforms, sensor attributes, universal and 17TRACK shipment structures, OTP/Hub pickup-code mapping, delivery photos, DHL letter previews and image URLs, scan button/service, and status/last-updated data. Preserve backwards compatibility or coordinate an explicitly versioned change across both repositories. Use the disposable HA development environment with both repositories when feasible; add fixture/contract and browser/E2E checks proportionate to risk. State which checks actually ran.

### Roadmap links and workflow

The roadmap is [issue #2](https://github.com/BMWfan/Home-Assistant-Mail-And-Packages/issues/2). Existing feature issues remain the references for their respective SPECs:

- [SPEC-001 — Test environment and CI (#3)](https://github.com/BMWfan/Home-Assistant-Mail-And-Packages/issues/3) — implementation remains in [PR #12](https://github.com/BMWfan/Home-Assistant-Mail-And-Packages/pull/12).
- [SPEC-002 — Coordinator and lifecycle (#4)](https://github.com/BMWfan/Home-Assistant-Mail-And-Packages/issues/4)
- [SPEC-003 — Tracking persistence and migration (#5)](https://github.com/BMWfan/Home-Assistant-Mail-And-Packages/issues/5)
- [SPEC-004 — Tracking and 17TRACK (#6)](https://github.com/BMWfan/Home-Assistant-Mail-And-Packages/issues/6)
- [SPEC-005 — Entities and device registry (#7)](https://github.com/BMWfan/Home-Assistant-Mail-And-Packages/issues/7)
- [SPEC-006 — Config flow and repairs (#8)](https://github.com/BMWfan/Home-Assistant-Mail-And-Packages/issues/8)
- [SPEC-007 — Custom Card and automation events (#9)](https://github.com/BMWfan/Home-Assistant-Mail-And-Packages/issues/9)
- [SPEC-008 — Release quality and distribution (#10)](https://github.com/BMWfan/Home-Assistant-Mail-And-Packages/issues/10)

Open a draft PR against `test/all-features` for roadmap work. The card-side counterpart to SPEC-007 is [companion issue #17](https://github.com/BMWfan/Home-Assistant-Mail-And-Packages-Custom-Card/issues/17).


---

## 7. Pull Request & Contribution Guidelines

### A. Pre-submission Checklist
1. **Formatting & Linting**: `ruff check --fix . && ruff format .`
2. **Type Safety**: `mypy custom_components/mail_and_packages/`
3. **Unit Tests**: `tox -e py314`
4. **Pre-commit Hooks**: `pre-commit run --all-files`

### B. Pull Request Scope & Structure
* **Keep PRs Atomic**: Avoid combining unrelated refactoring, styling fixes, or multiple feature requests into a single PR. Keep changes focused and small where possible.
* **PR Templates**: Pull requests must use the repository's PR template, leaving nothing out unless the template explicitly states that it is optional or can be skipped.
* **Commit Messages**: Write descriptive commit messages. Ensure the PR title matches the Conventional Commits specification (e.g., `fix(imap): handle body search syntax error`).
