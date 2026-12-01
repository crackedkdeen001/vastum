"""`python -m app.seed.cli`: arguments, the run-twice guard, --reset and the summary."""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import func, select

from app.models.facility import Facility
from app.seed import cli
from app.seed.generator import DEMO_FACILITY_NAME

ARGS = ["--seed", "42", "--from", "2019-01-01", "--to", "2019-01-14", "--items", "4"]


def test_be_seed_cli_parses_seed_range_items_and_reset():
    # Act
    args = cli.parse_args([*ARGS, "--reset"])

    # Assert
    assert (args.seed, args.start, args.end, args.items, args.reset) == (
        42, date(2019, 1, 1), date(2019, 1, 14), 4, True)


def test_be_seed_cli_defaults_from_2018_up_to_yesterday():
    # Arrange: yesterday is the last complete Lagos day, so no seeded event is in the future
    yesterday = datetime.now(ZoneInfo("Africa/Lagos")).date() - timedelta(days=1)

    # Act
    args = cli.parse_args([])

    # Assert
    assert (args.seed, args.start, args.end, args.items, args.reset) == (
        42, date(2018, 1, 1), yesterday, None, False)


def test_be_seed_cli_refuses_an_end_date_from_today_on(capsys):
    # Arrange
    today = datetime.now(ZoneInfo("Africa/Lagos")).date()

    # Act / Assert
    with pytest.raises(SystemExit) as exc:
        cli.parse_args(["--to", today.isoformat()])
    assert exc.value.code == 2
    assert "yesterday" in capsys.readouterr().err


@pytest.mark.parametrize("argv", [
    ["--from", "2020-01-01", "--to", "2019-01-01"],
    ["--from", "01/02/2019"],
    ["--items", "0"],
])
def test_be_seed_cli_rejects_bad_arguments(argv, capsys):
    # Act / Assert
    with pytest.raises(SystemExit) as exc:
        cli.parse_args(argv)
    assert exc.value.code == 2


async def test_be_seed_cli_prints_a_summary(db, capsys):
    # Arrange
    args = cli.parse_args(ARGS)

    # Act
    code = await cli.run(args, db)

    # Assert
    out = capsys.readouterr().out
    assert code == 0
    for label in ("Events by type", "STOCK_IN", "USAGE", "Rejected", "Stockouts",
                  "Expiry rate", "Theatre", "Elapsed"):
        assert label in out, label


async def test_be_seed_cli_refuses_a_second_run_without_reset(db, capsys):
    # Arrange
    args = cli.parse_args(ARGS)
    await cli.run(args, db)
    capsys.readouterr()

    # Act
    code = await cli.run(args, db)

    # Assert
    assert code == 1
    assert "--reset" in capsys.readouterr().err


async def test_be_seed_cli_reset_replaces_the_demo_facility(db, capsys):
    # Arrange
    await cli.run(cli.parse_args(ARGS), db)

    # Act
    code = await cli.run(cli.parse_args([*ARGS, "--reset"]), db)

    # Assert
    assert code == 0
    count = await db.scalar(select(func.count()).select_from(Facility)
                            .where(Facility.name == DEMO_FACILITY_NAME))
    assert count == 1
    assert "Removed" in capsys.readouterr().out
