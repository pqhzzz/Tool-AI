import json
import os
import subprocess
import sys
from pathlib import Path

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]

IMPORT_CONFIG = """
import json
from app.config import ALLOWED_ORIGINS
print(json.dumps(ALLOWED_ORIGINS))
"""


def load_config(origins=None):
    env = os.environ.copy()
    if origins is None:
        env.pop("ALLOWED_ORIGINS", None)
    else:
        env["ALLOWED_ORIGINS"] = origins

    return subprocess.run(
        [sys.executable, "-c", IMPORT_CONFIG],
        cwd=PROJECT_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_default_origin_is_explicit():
    result = load_config()

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout.strip()) == [
        "http://localhost:5173"
    ]


@pytest.mark.parametrize(
    ("origins", "expected"),
    [
        (
            "http://localhost:5173",
            ["http://localhost:5173"],
        ),
        (
            "http://localhost:5173, https://example.com  ",
            ["http://localhost:5173", "https://example.com"],
        ),
    ],
)
def test_explicit_origins_are_accepted_and_trimmed(origins, expected):
    result = load_config(origins)

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout.strip()) == expected


@pytest.mark.parametrize(
    "origins",
    [
        "*",
        "http://localhost:5173, *",
        " * ",
    ],
)
def test_wildcard_origin_is_rejected(origins):
    result = load_config(origins)

    assert result.returncode != 0
    assert "wildcard '*' is not allowed" in result.stderr
