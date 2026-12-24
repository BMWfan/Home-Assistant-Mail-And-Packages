"""Keep strict pip-audit coverage with a time-limited exception for issue #47."""

import json
import subprocess
import sys
from datetime import UTC, datetime

# 2 January 2027, 00:00 Europe/Berlin. No environment or CLI override.
EXPIRES = datetime(2027, 1, 1, 23, tzinfo=UTC)
CVE = "CVE-2026-137940"


def audit_status(code: int, output: str, now: datetime) -> int:
    """Accept only a complete audit with exactly the approved, unfixed finding."""
    if code not in (0, 1):
        return code

    dependencies = json.loads(output)["dependencies"]
    if not isinstance(dependencies, list) or not dependencies:
        return 1

    findings = []
    for dep in dependencies:
        if "skip_reason" in dep or not isinstance(dep["vulns"], list):
            return 1
        for vuln in dep["vulns"]:
            finding = (dep["name"], dep["version"], vuln["id"], vuln["fix_versions"])
            findings.append(finding)
            sys.stderr.write(f"pip-audit finding: {finding!r}\n")

    if not findings:
        return code
    allowed = [("pillow", "13.0.0", CVE, [])]
    if code == 1 and now < EXPIRES and findings == allowed:
        sys.stderr.write(
            f"::warning::Temporary exception for Pillow 13.0.0 {CVE} (#47) "
            f"until {EXPIRES.isoformat()} or an available fix, whichever comes first.\n"
        )
        return 0
    return 1


def main() -> int:
    """Audit the active tox environment without ignoring any scanner IDs."""
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-m",
            "pip_audit",
            "--local",
            "--strict",
            "--timeout",
            "15",
            "--progress-spinner",
            "off",
            "--format",
            "json",
        ],
        stdout=subprocess.PIPE,
        text=True,
        check=False,
    )
    return audit_status(result.returncode, result.stdout, datetime.now(UTC))


if __name__ == "__main__":
    sys.exit(main())
