"""Simulate discovery and repeated publication against a fake Issues API."""

import importlib.util
import json
import os
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import yaml

from test_monitor import PATH, configuration, m

spec = importlib.util.spec_from_file_location("publish", PATH.with_name("publish.py"))
publisher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publisher)


class PipelineTests(unittest.TestCase):
    def test_issue_writer_is_bound_to_original_repository_identity(self):
        workflow_path = (
            Path(__file__).resolve().parents[1]
            / ".github/workflows/maintenance-monitor.yml"
        )
        workflow = yaml.load(workflow_path.read_text(), Loader=yaml.BaseLoader)
        issues = workflow["jobs"]["issues"]
        self.assertEqual(
            issues["if"],
            "github.event_name == 'schedule' && "
            "github.ref == 'refs/heads/master' && "
            "github.repository_owner == 'BMWfan' && "
            "github.repository_id == '1275515912' && "
            "vars.MAINTENANCE_ISSUES == 'true'",
        )
        self.assertEqual(issues["needs"], "report")
        self.assertEqual(issues["permissions"]["issues"], "write")
        self.assertEqual(
            workflow["permissions"], {"contents": "read", "actions": "read"}
        )

    @patch.dict(os.environ, GITHUB_SHA="a" * 40, GITHUB_RUN_ID="12")
    def test_closed_issue_is_not_recreated_even_after_state_loss(self):
        config = configuration(
            {"id": "upstream-pr", "kind": "pulls", "repository": "owner/repo"}
        )
        pull = {
            "title": "IMAP breaking change @someone",
            "number": 7,
            "head": {"sha": "c" * 40},
            "updated_at": "today",
            "html_url": "https://github.com/owner/repo/pull/7",
            "state": "open",
        }

        def fetch(url):
            return json.dumps([pull]).encode()

        report, state = m.build_report(config, None, fetch)
        self.assertEqual(report["findings"][0]["priority"], "high")
        self.assertEqual(report["delegation"], "disabled")
        request = Mock(return_value="[[]]")
        publisher.publish(report, request)
        self.assertEqual(request.call_count, 2)
        body = request.call_args.args[-1].removeprefix("body=")
        self.assertNotIn("@someone", body)
        self.assertIn("Manual review", body)
        request.reset_mock()
        request.return_value = json.dumps(
            [
                [
                    {
                        "body": body,
                        "state": "closed",
                        "user": {"login": "github-actions[bot]"},
                    }
                ]
            ]
        )
        repeated, _ = m.build_report(config, state, fetch)
        self.assertFalse(repeated["findings"])
        publisher.publish(repeated, request)
        self.assertEqual(request.call_count, 1)
        request.reset_mock()
        request.return_value = json.dumps(
            [
                [
                    {
                        "body": body,
                        "state": "open",
                        "number": 8,
                        "user": {"login": "github-actions[bot]"},
                    }
                ]
            ]
        )
        pull["head"]["sha"] = "d" * 40
        changed, _ = m.build_report(config, state, fetch)
        publisher.publish(changed, request)
        self.assertIn("PATCH", request.call_args.args)
        self.assertIn(body, request.call_args.args[-1])
        changed["actions"][0]["url"] = "https://contributorsxhome-assistant.io/blog/"
        with self.assertRaisesRegex(ValueError, "invalid citation"):
            publisher.publish(changed, request)
        pull["state"] = "closed"
        self.assertFalse(m.build_report(config, state, fetch)[0]["actions"])

    def test_default_drift_fails_closed(self):
        config = configuration(
            {
                "id": "repo",
                "kind": "upstream",
                "repository": "owner/repo",
                "ref": "master",
                "verify_default": True,
                "reviewed": "a" * 40,
            }
        )
        report, state = m.build_report(
            config, None, lambda url: b'{"default_branch":"main"}'
        )
        self.assertIsNone(state)
        self.assertFalse(report["success"])
        self.assertEqual(report["human_review"]["repo"], "a" * 40)
        with self.assertRaises(ValueError):
            publisher.publish(report, Mock())
