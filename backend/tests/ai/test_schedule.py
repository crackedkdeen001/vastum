"""BE-AI nightly at 02:00 Lagos, and `python -m app.jobs ai-run` for hosts where the app sleeps."""
from datetime import date

from app import jobs
from app.core.config import Settings
from app.main import scheduled_jobs


def test_cli_ai_run_runs_every_facility(monkeypatch):
    # Arrange
    calls = []

    async def fake_run_all(as_of=None):
        calls.append(as_of)

    monkeypatch.setattr(jobs, "run_ai_all_facilities", fake_run_all)

    # Act
    code = jobs.main(["ai-run"])
    code_as_of = jobs.main(["ai-run", "--as-of", "2024-12-31"])

    # Assert
    assert (code, code_as_of) == (0, 0)
    assert calls == [None, date(2024, 12, 31)]


def test_be_ai_runs_nightly_at_2am_lagos():
    # Arrange
    settings = Settings(enable_scheduler=True)

    # Act
    jobs_by_id = {job.id: job for job in scheduled_jobs(settings)}

    # Assert
    nightly = jobs_by_id["ai-nightly"]
    assert str(nightly.trigger.timezone) == "Africa/Lagos"
    fields = {f.name: str(f) for f in nightly.trigger.fields}
    assert (fields["hour"], fields["minute"]) == ("2", "0")
    assert "db-links" in jobs_by_id


def test_ai_as_of_setting_accepts_blank_and_dates():
    # Act / Assert
    assert Settings(ai_as_of_date="").ai_as_of_date is None
    assert Settings(ai_as_of_date="2024-12-31").ai_as_of_date == date(2024, 12, 31)
