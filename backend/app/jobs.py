"""Run background jobs once from the command line (e.g. a Render Cron Job, since free web
services sleep and their in-process scheduler stops):

    python -m app.jobs connections-sync     # BE-IMP-10: sync every database link that is due
"""
import argparse
import asyncio
import sys

from app.core.logging import install_log_filters
from app.services.connections.sync import run_due_connections

COMMANDS = ("connections-sync",)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.jobs")
    parser.add_argument("command", choices=COMMANDS)
    args = parser.parse_args(argv)
    install_log_filters()
    if args.command == "connections-sync":
        asyncio.run(run_due_connections())
    return 0


if __name__ == "__main__":
    sys.exit(main())
