"""Run background jobs once from the command line (e.g. a Render Cron Job, since free web
services sleep and their in-process scheduler stops):

    python -m app.jobs connections-sync     # BE-IMP-10: sync every database link that is due
    python -m app.jobs ai-run [--as-of YYYY-MM-DD]   # BE-AI: analyse every facility
"""
import argparse
import asyncio
import sys
from datetime import date

from app.core.logging import install_log_filters
from app.services.ai.job import run_ai_all_facilities
from app.services.connections.sync import run_due_connections

COMMANDS = ("connections-sync", "ai-run")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.jobs")
    parser.add_argument("command", choices=COMMANDS)
    parser.add_argument("--as-of", type=date.fromisoformat, default=None,
                        help="ai-run: analyse as of this Lagos date (default: AI_AS_OF_DATE "
                             "or today)")
    args = parser.parse_args(argv)
    install_log_filters()
    if args.command == "connections-sync":
        asyncio.run(run_due_connections())
    elif args.command == "ai-run":
        asyncio.run(run_ai_all_facilities(args.as_of))
    return 0


if __name__ == "__main__":
    sys.exit(main())
