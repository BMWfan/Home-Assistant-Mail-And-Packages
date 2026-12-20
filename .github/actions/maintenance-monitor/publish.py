"""Publish compatibility checks only from trusted scheduled runs on master."""

import json
import os
import re
import subprocess
from pathlib import Path

REPO = "BMWfan/Home-Assistant-Mail-And-Packages"


def api(*args):
    """Call the GitHub CLI with explicit arguments."""
    return subprocess.check_output(["gh", "api", *args], text=True)


def publish(report, request=api):
    """Publish only actionable checks from this run."""
    if not report["success"] or report["project_sha"] != os.environ["GITHUB_SHA"]:
        raise ValueError("invalid report")
    endpoint = f"repos/{REPO}/issues"
    existing = json.loads(
        request("--paginate", "--slurp", endpoint + "?state=all&per_page=100")
    )
    markers = {
        row["body"].splitlines()[0]: row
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
        previous = markers.get(marker)
        if previous and previous["state"] == "closed":
            continue
        if not re.fullmatch(
            r"https://(?:github\.com|contributors\.home-assistant\.io|developers\.home-assistant\.io)/[a-zA-Z0-9./_~-]+",
            item["url"],
        ):
            raise ValueError("invalid citation")
        run = os.environ["GITHUB_RUN_ID"]
        revision = str(item["revision"])
        if not re.fullmatch(r"[a-zA-Z0-9._-]{1,80}", revision):
            revision = "see impact report"
        stamp = f"<!-- revision-{revision} -->"
        if previous and (stamp in previous["body"] or source != "upstream-pr"):
            continue
        body = (
            marker
            + "\n"
            + stamp
            + "\nReview "
            + item["url"]
            + " at "
            + revision
            + " against "
            + report["project_sha"]
            + f".\n\n[Impact report](https://github.com/{REPO}/actions/runs/{run})\n\n"
            "Check config entries, entity IDs, mailbox isolation, card payloads and tracking migration. "
            "Applicability unconfirmed. Manual review and agent activation only. No automatic merge."
        )
        if previous:
            # Preserve the original report and any human annotations.
            number = int(previous["number"])
            request(
                f"{endpoint}/{number}",
                "-X",
                "PATCH",
                "-f",
                "body=" + previous["body"] + "\n\n" + body,
            )
            markers[marker] = {**previous, "body": previous["body"] + body}
            continue
        request(
            endpoint,
            "-f",
            "title=Check compatibility with " + source + " " + item["fingerprint"][:10],
            "-f",
            "body=" + body,
        )
        markers[marker] = {"state": "closed"}


if __name__ == "__main__":
    if (
        os.environ["GITHUB_EVENT_NAME"],
        os.environ["GITHUB_REF"],
        os.environ["GITHUB_REPOSITORY"],
    ) != ("schedule", "refs/heads/master", REPO):
        raise SystemExit("Untrusted context")
    publish(json.loads(Path("report.json").read_text()))
