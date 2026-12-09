import argparse
import asyncio
import logging

from stash.auth import add_user
from stash.db import Session, create_tables
from stash.worker import run_forever


async def _add_user(name: str) -> None:
    await create_tables()
    async with Session() as s:
        print(f"Sign-in key for {name} (shown once): {await add_user(s, name)}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="stash")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("worker", help="read saved links")
    commands.add_parser("add-user", help="create a user and print their sign-in key").add_argument("name")
    args = parser.parse_args()
    if args.command == "worker":
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
        logging.getLogger("httpx").setLevel(logging.WARNING)
        asyncio.run(run_forever())
    else:
        asyncio.run(_add_user(args.name))
