"""Administrative CLI. Usage: python -m app.cli <command> [options]"""

import argparse
import sys

from sqlalchemy import select

from app.core.config import get_settings
from app.database.migrate import upgrade_to_head
from app.database.models import ApiKey
from app.database.session import Database
from app.security.api_keys import ALL_SCOPES, count_active_keys, create_api_key, revoke_api_key


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("migrate", help="Apply database migrations")

    create = sub.add_parser("create-key", help="Create an API key (printed once)")
    create.add_argument("--name", required=True)
    create.add_argument("--scopes", default="admin", help=f"Comma-separated: {','.join(ALL_SCOPES)}")
    create.add_argument("--if-none", action="store_true", help="Only create when no active key exists")

    sub.add_parser("list-keys", help="List API keys (hashes are never shown)")

    revoke = sub.add_parser("revoke-key", help="Revoke an API key by id")
    revoke.add_argument("key_id")

    args = parser.parse_args(argv)
    settings = get_settings()
    upgrade_to_head(settings.database_url)
    if args.command == "migrate":
        print("Database is up to date.")
        return 0

    database = Database(settings.database_url)
    try:
        with database.session() as db:
            if args.command == "create-key":
                if args.if_none and count_active_keys(db) > 0:
                    print("An active API key already exists; nothing created.")
                    return 0
                scopes = [s.strip() for s in args.scopes.split(",") if s.strip()]
                created = create_api_key(db, args.name, scopes)
                print(f"Created API key '{created.record.name}' (id {created.record.id}, scopes "
                      f"{','.join(created.record.scopes)}).")
                print("Store this key now. It will NOT be shown again:")
                print(created.raw_key)
            elif args.command == "list-keys":
                for key in db.scalars(select(ApiKey).order_by(ApiKey.created_at)).all():
                    state = "revoked" if key.revoked_at else "active"
                    print(f"{key.id}  {key.prefix}…  {key.name}  [{','.join(key.scopes)}]  {state}")
            elif args.command == "revoke-key":
                revoke_api_key(db, args.key_id)
                print(f"Revoked {args.key_id}")
    finally:
        database.dispose()
    return 0


if __name__ == "__main__":
    sys.exit(main())
