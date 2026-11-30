"""`python -m app.jobs connections-sync` (BE-IMP-10 on hosts where the app sleeps)."""
import pytest

from app import jobs


def test_cli_connections_sync_runs_due_connections(monkeypatch):
    # Arrange
    calls = []

    async def fake_run_due():
        calls.append("ran")

    monkeypatch.setattr(jobs, "run_due_connections", fake_run_due)

    # Act
    code = jobs.main(["connections-sync"])

    # Assert
    assert (code, calls) == (0, ["ran"])


def test_cli_unknown_command_is_an_error():
    # Arrange / Act
    with pytest.raises(SystemExit) as exc:
        jobs.main(["nope"])

    # Assert
    assert exc.value.code == 2
