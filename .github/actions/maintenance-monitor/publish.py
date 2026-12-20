"""Publish compatibility checks only from trusted scheduled runs on master."""

import json
import os
import re
import subprocess
from pathlib import Path

REPO = "BMWfan/Home-Assistant-Mail-And-Packages"


def api(*args):
    return subprocess.check_output(["gh", "api", *args], text=True)


def publish(report, request=api):
    if not report["success"] or report["project_sha"] != os.environ["GITHUB_SHA"]:
        raise ValueError("invalid report")
    endpoint = f"repos/{REPO}/issues"
    existing = json.loads(
        request("--paginate", "--slurp", endpoint + "?state=all&per_page=100")
    )
    markers = {
        row["body"].splitlines()[0]
        for page in existing
        for row in page
        if row.get("body")
        and row["user"]["login"] == "github-actions[bot]"
        and "pull_request" not in row
    }
    for item in report["actions"]:
        source = item["source"]
        if not re.fullmatch(r"[a-z0-9-]+", source) or not re.fullmatch(
            r"[a-f0-9]{64}", item["fingerprint"]
        ):
            raise ValueError("invalid observation")
        marker = "<!-- maintenance-" + item["fingerprint"] + " -->"
        if marker in markers:
            continue
        if not re.fullmatch(
            r"https://(?:github.com|contributors.home-assistant.io|developers.home-assistant.io)/[a-zA-Z0-9./_~-]+",
            item["url"],
        ):
            raise ValueError("invalid citation")
        run = os.environ["GITHUB_RUN_ID"]
        body = (
            marker
            + "\nReview "
            + item["url"]
            + " against "
            + report["project_sha"]
            + f".\n\n[Impact report](https://github.com/{REPO}/actions/runs/{run})\n\n"
            "Check config entries, entity IDs, mailbox isolation, card payloads and tracking migration. "
            "Applicability unconfirmed. Manual review and agent activation only. No automatic merge."
        )
        request(
            endpoint,
            "-f",
            "title=Check compatibility with " + source + " " + item["fingerprint"][:10],
            "-f",
            "body=" + body,
        )
        markers.add(marker)


if __name__ == "__main__":
    if (
        os.environ["GITHUB_EVENT_NAME"],
        os.environ["GITHUB_REF"],
        os.environ["GITHUB_REPOSITORY"],
    ) != ("schedule", "refs/heads/master", REPO):
        raise SystemExit("Untrusted context")
    publish(json.loads(Path("report.json").read_text()))
