#!/usr/bin/env bash
set +x
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
# All CLI entry points share the same verified installation.
mode=check
if (( $# )); then
  case "$1" in
    --native-session) mode=native ;;
    --preflight) mode=preflight ;;
    --guidance) mode=guidance ;;
    *) echo 'Expected --native-session, --preflight, --guidance or no arguments' >&2; exit 2 ;;
  esac
  shift
  # Keep structured output separate from setup diagnostics.
  exec 3>&1 1>&2
fi

# Owner-approved revision; the RC version alone does not establish identity.
set +x
framework_commit_sha256=8d47fcbb5f641876ef9394e59f5e7418eab5d37e604141f534e0ecdd64dad8d6
framework_version=0.3.0rc2
guidance_sha256=587523d95415bc7d55ac9e392eed5c67e69aa66d0a76c894307a0a63d910e2da
python_version=3.12
: "${FRAMEWORK_GIT_URL:?Set FRAMEWORK_GIT_URL to the approved HTTPS or local Git URL}"
case "$FRAMEWORK_GIT_URL" in
  https://*|file:///*) ;;
  *) echo "Expected an HTTPS or absolute file URL" >&2; exit 2 ;;
esac
[[ "$FRAMEWORK_GIT_URL" != *[@?#]* && "$FRAMEWORK_GIT_URL" != *[[:space:]]* ]] ||
  { echo "Use a plain repository URL without credentials or parameters" >&2; exit 2; }
: "${FRAMEWORK_COMMIT:?Set the approved private FRAMEWORK_COMMIT}"
[[ "$FRAMEWORK_COMMIT" =~ ^[0-9a-f]{40}$ ]] &&
  [[ "$(printf %s "$FRAMEWORK_COMMIT" | sha256sum | cut -d' ' -f1)" == "$framework_commit_sha256" ]] ||
  { echo "Unapproved framework revision" >&2; exit 2; }
framework_commit="$FRAMEWORK_COMMIT"
pilot_dir="$(mktemp -d)"
trap 'rm -rf -- "$pilot_dir"' EXIT

# Keep the private package and its cache out of consumer development and runtime environments.
export UV_CACHE_DIR="$pilot_dir/cache"
export UV_PYTHON_DOWNLOADS=never
export GIT_TERMINAL_PROMPT=0
uv venv --quiet --python "$python_version" "$pilot_dir/venv"
GIT_TERMINAL_PROMPT=0 uv pip install --quiet --no-deps --python "$pilot_dir/venv/bin/python" \
  "agentic-development-framework @ git+$FRAMEWORK_GIT_URL@$framework_commit" >/dev/null 2>&1 ||
  { echo "Framework installation failed. Check private access and dependencies." >&2; exit 1; }

if ! "$pilot_dir/venv/bin/python" -IB - "$framework_commit" "$framework_version" "$guidance_sha256" >/dev/null 2>&1 <<'PY'
import hashlib
import json
import sys
from importlib.metadata import distribution
from pathlib import Path
from tempfile import TemporaryDirectory

from agentic_development_framework import (
    EvidenceOutcome,
    Handover,
    ObjectiveEvidenceLink,
    offline_security_guidance,
    read_confined,
    require_unique_ids,
    summarize_objective_evidence,
    validate_spec_artifacts,
)

dist = distribution("agentic-development-framework")
provenance = json.loads(dist.read_text("direct_url.json") or "{}")
assert provenance.get("vcs_info", {}).get("commit_id") == sys.argv[1]
assert dist.version == sys.argv[2]
assert not dist.requires
guidance = offline_security_guidance()
assert guidance["status"] == "verified"
assert guidance["framework_commit"] == sys.argv[1]
assert guidance["guidance_sha256"] == sys.argv[3]

with TemporaryDirectory() as directory:
    root = Path(directory)
    specs = root / "specs"
    relative = "001-pilot/spec.md"
    spec = specs / relative
    spec.parent.mkdir(parents=True)
    spec.write_text("# Synthetic review\nFR-001\n", encoding="utf-8")
    plan = spec.with_name("plan.md")
    plan.write_text("# Plan\n", encoding="utf-8")
    spec.with_name("research.md").write_text("# Synthetic fixture\n", encoding="utf-8")
    old_digest = hashlib.sha256(plan.read_bytes()).hexdigest()
    report = validate_spec_artifacts(root)
    assert report.status == "blocked"
    assert report.findings == (("001-pilot", "missing tasks.md"),)
    plan.write_text("# Plan\n## Tasks\n- T1 Verify FR-001\n", encoding="utf-8")
    assert validate_spec_artifacts(root).status == "passed"
    text = read_confined(specs, relative)
    assert require_unique_ids(text, r"(FR-\d{3})", {"FR-001"}, "requirement") == [
        "FR-001"
    ]

    source_path = plan.relative_to(root).as_posix()
    digest = hashlib.sha256(plan.read_bytes()).hexdigest()
    evidence_link = ObjectiveEvidenceLink(
        "A1", "T1", source_path, digest, "corrected-plan"
    )
    evidence_args = dict(
        objective_id="synthetic-cycle",
        expected_acceptance_ids={"A1"},
        known_task_ids={"T1"},
        changed_source_digests={source_path: digest},
        required_test_ids={"corrected-plan"},
        test_results={"corrected-plan": EvidenceOutcome("fixture", "passed")},
        required_final_gates={"escaping-path"},
    )

    stale_link = ObjectiveEvidenceLink(
        "A1", "T1", source_path, old_digest, "corrected-plan"
    )
    try:
        summarize_objective_evidence([stale_link], **evidence_args, final_gate_results={})
    except ValueError as error:
        assert "stale" in str(error)
    else:
        raise AssertionError("Framework accepted evidence for the original plan")

    outside = root / "outside.md"
    spec.rename(outside)
    spec.symlink_to(outside)
    assert validate_spec_artifacts(root).status == "blocked"
    try:
        read_confined(specs, relative)
    except ValueError:
        pass
    else:
        raise AssertionError("Framework accepted a spec symlink escaping specs")

    # The central evidence contract distinguishes missing final gates and
    # never grants acceptance, even when the synthetic evidence is complete.
    incomplete = summarize_objective_evidence(
        [evidence_link], **evidence_args, final_gate_results={}
    )
    assert incomplete["evidence_status"] == "not-run"
    complete = summarize_objective_evidence(
        [evidence_link], **evidence_args, final_gate_results={"escaping-path": "passed"}
    )
    assert complete["evidence_status"] == "passed"
    assert complete["acceptance_status"] == "incomplete"

handover = Handover(
    status="passed",
    scope="synthetic consumer framework fixture",
    completed=(
        "Missing tasks rejected",
        "Corrected plan accepted and stale evidence rejected",
        "Escaping symlink rejected",
        "Missing final evidence distinguished from passing evidence",
    ),
    open_items=(),
    risks=(),
    next_falsifiable_test="Run ordinary consumer product checks separately",
    limitations=("Synthetic fixture only; no live provider or agent discovery",),
)
assert json.loads(handover.to_json())["status"] == "passed"
PY
then
  echo "Framework validation failed" >&2
  exit 1
fi
echo "PASS: installed framework and bundled guidance identity"
echo "PASS: correction, escaping-symlink control, objective evidence, and handover"

# Only the verified central package handles native tasks/diagnostics.
# No provider dispatch; preserve module exit codes and isolate stdout.
if [[ "$mode" != check ]]; then
  unset FRAMEWORK_GIT_URL FRAMEWORK_COMMIT
  case "$mode" in
    native) module=native ;;
    preflight) module=preflight ;;
    guidance) module=guidance ;;
  esac
  "$pilot_dir/venv/bin/python" -IB -m "agentic_development_framework.$module" "$@" >&3 3>&-
fi
