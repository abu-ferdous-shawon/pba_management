"""Operational commands: ``python -m app.cli create-owner``."""

from __future__ import annotations

import argparse
import asyncio
import getpass
import os
import sys

from app.core.config import get_settings
from app.core.db import create_engine, create_sessionmaker
from app.core.errors import AppError
from app.core.permissions import Role
from app.repositories.users import UserRepository
from app.services.context import ActorContext
from app.services.users import UserService


async def create_owner(username: str, full_name: str, password: str) -> None:
    """Create the first owner account (refuses if any user already exists)."""
    settings = get_settings()
    engine = create_engine(settings)
    try:
        async with create_sessionmaker(engine)() as session:
            if await UserRepository(session).count() > 0:
                raise AppError("Users already exist; use the web app to add more.")
            ctx = ActorContext(None, None, "cli", None)
            await UserService(session, settings).create(
                username, full_name, Role.OWNER, password, ctx
            )
    finally:
        await engine.dispose()


async def bootstrap_owner(username: str, password: str) -> bool:
    """Create the first owner from environment values. Returns False (no-op) if users exist."""
    try:
        await create_owner(username, "Owner", password)
    except AppError as exc:
        if exc.status_code == 400:  # "users already exist" - safe to re-run on every deploy
            return False
        raise
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    owner = sub.add_parser("create-owner", help="create the first owner account")
    owner.add_argument("--username", required=True)
    owner.add_argument("--full-name", required=True)
    sub.add_parser(
        "bootstrap-owner", help="create the owner from PBA_BOOTSTRAP_OWNER_* if no users"
    )
    args = parser.parse_args(argv)

    if args.command == "create-owner":
        password = os.environ.get("PBA_BOOTSTRAP_OWNER_PASSWORD") or getpass.getpass("Password: ")
        try:
            asyncio.run(create_owner(args.username, args.full_name, password))
        except AppError as exc:
            print(f"error: {exc.message}", file=sys.stderr)
            return 1
        print(f"Owner '{args.username}' created.")
    if args.command == "bootstrap-owner":
        username = os.environ.get("PBA_BOOTSTRAP_OWNER_USERNAME", "")
        password = os.environ.get("PBA_BOOTSTRAP_OWNER_PASSWORD", "")
        if not username or not password:
            print("bootstrap skipped: PBA_BOOTSTRAP_OWNER_USERNAME/PASSWORD not set")
            return 0
        try:
            created = asyncio.run(bootstrap_owner(username, password))
        except AppError as exc:
            print(f"error: {exc.message}", file=sys.stderr)
            return 1
        print("Owner created." if created else "Users already exist; nothing to do.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
