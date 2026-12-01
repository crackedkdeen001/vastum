"""Seed the demo facility (BE-SEED). Uses DATABASE_URL.

    uv run python -m app.seed.cli --seed 42 [--reset] [--from 2018-01-01 --to YYYY-MM-DD]

--to defaults to yesterday (Lagos). Quarters after the drivers file's last one reuse it.
                                  [--items N] [--params DIR]

--reset    deletes ONLY the demo facility ("Demo General Hospital, Lagos") and its data
           first, in one transaction (see app.seed.generator.reset_demo). Without it, the
           command refuses to run when the demo facility already exists.
--items N  uses N items, taken round-robin across driver groups (for quick runs).
--params   a folder holding item_parameters.csv and region_drivers.csv (default: the
           placeholders in app/seed/params).
"""
import argparse
import asyncio
import sys
import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.seed.generator import DEMO_FACILITY_NAME, DEMO_USERS, SeedError, generate, reset_demo
from app.seed.params import ParamError, load_params
from app.seed.validation import (
    check_stories,
    expiry_rates,
    expiry_target_checks,
    ledger_counts,
    other_waste_rate,
    stockout_days,
)

DEFAULT_START = date(2018, 1, 1)
LAGOS = ZoneInfo("Africa/Lagos")


def _yesterday() -> date:
    """The last complete Lagos day: events are stamped up to 16:00, so seeding today could
    create events in the future, which the ledger would re-stamp (BE-SYNC-06)."""
    return datetime.now(LAGOS).date() - timedelta(days=1)


def _date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{value!r} is not a date (use YYYY-MM-DD)") from None


def _positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m app.seed.cli",
                                     description="Seed the Vastum demo facility (BE-SEED).")
    parser.add_argument("--seed", type=int, default=42, help="random seed (default 42)")
    parser.add_argument("--reset", action="store_true",
                        help="delete the demo facility and its data first")
    parser.add_argument("--from", dest="start", type=_date, default=DEFAULT_START)
    parser.add_argument("--to", dest="end", type=_date, default=None,
                        help="last day (default: yesterday, Lagos)")
    parser.add_argument("--items", type=_positive, default=None,
                        help="use only N items (round-robin across driver groups)")
    parser.add_argument("--params", default=None, help="folder with the DA-SYN CSV files")
    args = parser.parse_args(argv)
    yesterday = _yesterday()
    if args.end is None:
        args.end = yesterday
    if args.end < args.start:
        parser.error("--to must not be before --from")
    if args.end > yesterday:
        parser.error(f"--to must be yesterday ({yesterday}) or earlier: seed data is history")
    return args


def _pct(value: float) -> str:
    return f"{value:.1%}"


async def run(args: argparse.Namespace, db: AsyncSession) -> int:
    began = time.perf_counter()
    try:
        params = load_params(args.params) if args.params else None
        if args.reset:
            removed = await reset_demo(db)
            print(f"Removed the demo facility ({removed:,} stock events)." if removed
                  else "No demo facility to remove.")
        report = await generate(
            db, seed=args.seed, start=args.start, end=args.end, items_limit=args.items,
            params=params,
            progress=lambda n, total: print(f"  applied {n:,} / {total:,} events", flush=True))
    except (SeedError, ParamError, ValueError) as exc:
        print(f"Seed refused: {exc}", file=sys.stderr)
        return 1

    params = params or load_params()
    accepted, rejected = await ledger_counts(db, report.facility_id)
    rates = await expiry_rates(db, report.facility_id)
    stockouts = len(await stockout_days(db, report.facility_id))
    other = await other_waste_rate(db, report.facility_id)
    out = [
        (f"Seeded {DEMO_FACILITY_NAME} (seed {report.seed}, {report.start} to {report.end}, "
        f"{report.items} items)"),
        (f"Calibrated short-dated share (DA-SYN-08): general {report.knobs.general:.3f}, "
        f"Theatre {report.knobs.theatre:.3f}"),
        "Events by type (accepted): " + ", ".join(f"{k} {v:,}" for k, v in accepted.items()),
        f"Rejected: {sum(rejected.values()):,} "
        + (f"({', '.join(f'{k} {v:,}' for k, v in rejected.items())})" if rejected else ""),
        f"Plan vs ledger mismatches: {len(report.mismatches)}",
        f"Stockouts (BE-RULE-10 item-days): {stockouts:,}",
        f"Expiry rate (DA-SYN-08): drugs {_pct(rates.drug)}, Theatre {_pct(rates.theatre)}",
        f"Other waste (DA-SYN-09): {_pct(other)} of usage",
    ]
    for check in expiry_target_checks(rates):
        out.append(f"  [{'ok' if check.passed else '--'}] {check.detail}")
    if args.start <= date(2019, 12, 31) and args.end >= date(2022, 1, 1):
        out.append("Planted stories (BE-SEED-05):")
        for story in await check_stories(db, report.facility_id, params):
            out.append(f"  [{'ok' if story.passed else '--'}] {story.name}: {story.detail}")
    out.append("Demo logins: " + ", ".join(f"{u.role} {u.email} / {u.password}"
                                           for u in DEMO_USERS))
    out.append(f"Elapsed: {time.perf_counter() - began:.1f}s (simulate "
               f"{report.simulate_seconds:.1f}s, ledger {report.apply_seconds:.1f}s)")
    print("\n".join(out))
    for mismatch in report.mismatches:
        print(f"  mismatch: {mismatch}", file=sys.stderr)
    return 0 if not report.mismatches else 1


async def _main(args: argparse.Namespace) -> int:
    from app.core.db import SessionLocal, engine
    try:
        async with SessionLocal() as session:
            return await run(args, session)
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    return asyncio.run(_main(args))


if __name__ == "__main__":
    sys.exit(main())
