"""Tests for the repository-local Reflexion engine."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from .engine import MAX_STDIN_BYTES, retrieve, validate


def lesson(lesson_id="a", **overrides):
    """Build a valid lesson with optional field overrides."""
    return {
        "id": lesson_id,
        "tags": ["docker"],
        "trigger": "build failure",
        "evidence": "a" * 40,
        "action": "inspect build logs",
        "status": "approved",
        "supersedes": None,
        **overrides,
    }


def test_relevance():
    """Return lessons matching the query terms."""
    row = lesson()
    assert retrieve([row], "docker") == [row]
    assert retrieve([row], "unrelated") == []


def test_budget():
    """Respect the character budget and result limit."""
    assert retrieve([lesson()], "docker", budget=2) == []
    assert retrieve([lesson()], "docker", limit=0) == []


def test_invalid_budget():
    """Reject bounds that cannot describe a valid result."""
    for budget in (-1, 0, 1):
        with pytest.raises(ValueError):
            retrieve([], "docker", budget=budget)
    with pytest.raises(ValueError):
        retrieve([], "docker", limit=-1)


def test_credential_screen():
    """Reject synthetic strings that resemble credentials."""
    for action in (
        "token=" + "x" * 24,
        "-----BEGIN PRIVATE KEY-----",
        "ghp_" + "x" * 30,
    ):
        with pytest.raises(ValueError, match="Potential credential"):
            validate([lesson(action=action)])


def test_candidate():
    """Omit candidate lessons from retrieval."""
    assert retrieve([lesson(status="candidate")], "docker") == []


def test_supersession():
    """Omit lessons replaced by an approved lesson."""
    original = lesson()
    replacement = lesson("b", action="inspect failed build step", supersedes="a")
    assert retrieve([original, replacement], "docker") == [replacement]


def test_duplicate():
    """Reject duplicate lessons after normalization."""
    with pytest.raises(ValueError):
        validate([lesson(), lesson("b", action="Inspect build logs!")])


def test_malformed():
    """Reject rows with missing fields."""
    with pytest.raises(ValueError):
        validate([{}])


def test_order():
    """Break relevance ties by lesson ID."""
    first = lesson()
    second = lesson("b", action="verify build output")
    assert retrieve([second, first], "docker") == [first, second]


@pytest.mark.parametrize(
    ("args", "payload", "code", "output"),
    [
        (
            ["validate", "--stdin"],
            json.dumps(
                [lesson(action="inspect synthetic café logs")], ensure_ascii=False
            ).encode("utf-8"),
            0,
            "OK\n",
        ),
        (["validate", "--stdin"], b"[{}]", 1, "Invalid lesson fields\n"),
        (["validate", "--stdin"], b"{}", 1, "Expected a list\n"),
        (["validate", "--stdin"], b"", 1, "Expected UTF-8 lesson JSON on stdin\n"),
        (["validate", "--stdin"], b"\xff", 1, "Expected UTF-8 lesson JSON on stdin\n"),
        (
            ["validate", "--stdin"],
            b'{"synthetic-marker":',
            1,
            "Expected UTF-8 lesson JSON on stdin\n",
        ),
        (
            ["validate", "--stdin"],
            b"[" * 2048,
            1,
            "Expected UTF-8 lesson JSON on stdin\n",
        ),
        (
            ["validate", "--stdin"],
            b" " * (MAX_STDIN_BYTES + 1),
            1,
            "Lesson input exceeds 1 MiB\n",
        ),
        (
            ["validate", "--stdin"],
            b"[]" + b" " * (MAX_STDIN_BYTES - 2),
            0,
            "OK\n",
        ),
        (["validate"], b"ignored input", 0, "OK\n"),
        (["retrieve", "unrelated"], b"ignored input", 0, "[]\n"),
    ],
)
def test_cli_input(args, payload, code, output):
    """Validate bounded stdin only when opted in and leave the store unchanged."""
    script = Path(__file__).with_name("engine.py")
    store = script.with_name("lessons.json")
    original = store.read_bytes()
    result = subprocess.run(
        [sys.executable, str(script), *args],
        input=payload,
        capture_output=True,
        timeout=5,
        check=False,
    )
    assert result.returncode == code
    assert result.stdout == (output.encode() if code == 0 else b"")
    assert result.stderr == (output.encode() if code != 0 else b"")
    assert store.read_bytes() == original


@pytest.mark.parametrize(
    "args", [["retrieve", "--stdin"], ["validate", "q", "--stdin"]]
)
def test_stdin_requires_validation(args):
    """Reject stdin on retrieval or validation with a query."""
    result = subprocess.run(
        [sys.executable, str(Path(__file__).with_name("engine.py")), *args],
        input=b"[]",
        capture_output=True,
        timeout=5,
        check=False,
    )
    assert result.returncode == 2
    assert result.stdout == b""
    assert b"--stdin requires validate without a query" in result.stderr
