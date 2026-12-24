"""Regression tests for the temporary dependency audit policy."""

import json
from datetime import UTC, datetime

import pytest

from audit_dependencies import audit_status

BEFORE = datetime(2027, 1, 1, 22, 59, 59, tzinfo=UTC)
DEADLINE = datetime(2027, 1, 1, 23, tzinfo=UTC)
FINDING = {"id": "CVE-2026-137940", "fix_versions": []}
PILLOW = {"name": "pillow", "version": "13.0.0", "vulns": [FINDING]}


def report(*deps):
    """Build a pip-audit JSON result."""
    return json.dumps({"dependencies": deps, "fixes": []})


def test_exception_expires_and_is_visible(capsys):
    """Only the intended finding before the deadline can pass."""
    assert audit_status(1, report(PILLOW), BEFORE) == 0
    assert "CVE-2026-137940" in capsys.readouterr().err
    assert audit_status(1, report(PILLOW), DEADLINE) == 1
    assert audit_status(0, report({**PILLOW, "vulns": []}), DEADLINE) == 0


@pytest.mark.parametrize(
    "output",
    [
        report({**PILLOW, "version": "12.3.0"}),
        report({**PILLOW, "name": "other"}),
        report({**PILLOW, "vulns": [{**FINDING, "id": "CVE-OTHER"}]}),
        report({**PILLOW, "vulns": [{**FINDING, "fix_versions": ["13.1.0"]}]}),
        report(PILLOW, {**PILLOW, "name": "other"}),
        report(PILLOW, {"name": "other", "skip_reason": "not audited"}),
        report({**PILLOW, "vulns": []}),
        report(),
    ],
)
def test_unapproved_results_fail(output):
    """Never waive another finding, a published fix or incomplete coverage."""
    assert audit_status(1, output, BEFORE) == 1


def test_scanner_errors_fail():
    """Never accept scanner errors or malformed output."""
    assert audit_status(2, report(PILLOW), BEFORE) == 2
    with pytest.raises(json.JSONDecodeError):
        audit_status(1, "invalid", BEFORE)
