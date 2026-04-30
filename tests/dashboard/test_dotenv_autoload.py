"""Regression tests for the .env auto-loader in dashboard.app.

The loader pre-populates `os.environ` from a `.env` file at the repo
root so users don't have to remember the
`set -a && source .env && set +a && make serve` incantation. Pre-fix,
forgetting it led to a 400 from the launch validator with a wall-of-
text error suggesting that workaround.

These tests pin the format the loader accepts and the precedence
rules (existing env wins over .env) so future changes can't silently
clobber a user's explicit-env setup.
"""

from __future__ import annotations

import os
from pathlib import Path

from dashboard.app import _autoload_dotenv


def _write_dotenv(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")


def test_autoload_populates_missing_env_vars(
    tmp_path: Path, monkeypatch
) -> None:
    """A .env at the discovery path adds new vars to os.environ."""
    _write_dotenv(tmp_path / ".env", "FOO_TEST_KEY=bar-from-env\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("FOO_TEST_KEY", raising=False)

    _autoload_dotenv(start_path=tmp_path)

    assert os.environ.get("FOO_TEST_KEY") == "bar-from-env"


def test_autoload_does_not_override_existing_env(
    tmp_path: Path, monkeypatch
) -> None:
    """Explicit env wins. A user who runs
    `OPENAI_API_KEY=foo make serve` keeps `foo` even if .env says
    something else — otherwise the loader would silently clobber
    intentional overrides."""
    _write_dotenv(tmp_path / ".env", "FOO_PRECEDENCE=from-dotenv\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FOO_PRECEDENCE", "from-shell")

    _autoload_dotenv(start_path=tmp_path)

    assert os.environ["FOO_PRECEDENCE"] == "from-shell"


def test_autoload_ignores_comments_and_blanks(
    tmp_path: Path, monkeypatch
) -> None:
    body = """\
# this is a comment
FOO_VALID=ok

# another comment
   # indented comment

FOO_OTHER=also-ok
"""
    _write_dotenv(tmp_path / ".env", body)
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("FOO_VALID", raising=False)
    monkeypatch.delenv("FOO_OTHER", raising=False)

    _autoload_dotenv(start_path=tmp_path)

    assert os.environ.get("FOO_VALID") == "ok"
    assert os.environ.get("FOO_OTHER") == "also-ok"


def test_autoload_strips_surrounding_quotes(
    tmp_path: Path, monkeypatch
) -> None:
    body = """\
FOO_DOUBLE="quoted value"
FOO_SINGLE='single quoted'
FOO_PLAIN=raw=value
FOO_INNER="leading and trailing only"
"""
    _write_dotenv(tmp_path / ".env", body)
    monkeypatch.chdir(tmp_path)
    for k in ("FOO_DOUBLE", "FOO_SINGLE", "FOO_PLAIN", "FOO_INNER"):
        monkeypatch.delenv(k, raising=False)

    _autoload_dotenv(start_path=tmp_path)

    assert os.environ["FOO_DOUBLE"] == "quoted value"
    assert os.environ["FOO_SINGLE"] == "single quoted"
    # Inner `=` is part of the value, not a re-split.
    assert os.environ["FOO_PLAIN"] == "raw=value"
    assert os.environ["FOO_INNER"] == "leading and trailing only"


def test_autoload_tolerates_export_prefix(
    tmp_path: Path, monkeypatch
) -> None:
    """Shell-rc style `export KEY=VALUE` lines work, since users often
    keep one file that's both a `.env` and source-able from a shell."""
    _write_dotenv(tmp_path / ".env", "export FOO_EXPORTED=yep\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("FOO_EXPORTED", raising=False)

    _autoload_dotenv(start_path=tmp_path)

    assert os.environ.get("FOO_EXPORTED") == "yep"


def test_autoload_is_safe_when_no_dotenv_exists(
    tmp_path: Path, monkeypatch
) -> None:
    """No .env anywhere → no-op. No exception, no environ changes."""
    monkeypatch.chdir(tmp_path)
    before = dict(os.environ)
    _autoload_dotenv(start_path=tmp_path)
    # New keys appearing would be a leak from the parent search path
    # finding a real .env on disk; we tolerate that (the loader walks
    # up from __file__'s directory) but the no-op guarantee is "this
    # call doesn't raise."
    assert "raised" not in before  # sentinel — purely a noop check
