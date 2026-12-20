"""Move one legacy admin to its verified Firebase UID. Read-only unless --apply is set."""

import argparse
from datetime import datetime, timezone

from firebase_admin import auth

from app.auth.firebase import init_firebase
from app.config import get_settings
from app.db import Database
from app.db.models import Admin
from app.db.repository import AdminsRepository


def migrate(db, old_id, old_sk, account, *, apply=False):
    uid = account.uid
    if not uid or uid != uid.strip() or "#" in uid or "/" in uid:
        raise ValueError("Expected a Firebase UID usable as an admin ID")
    if account.disabled or not account.email_verified or not account.email:
        raise ValueError("An active Firebase account with a verified email is required")
    if not any(provider.provider_id == "google.com" for provider in account.provider_data):
        raise ValueError("The Firebase account must have Google sign-in linked")
    if account.email.rsplit("@", 1)[-1].lower() not in get_settings().allowed_email_domain_list:
        raise ValueError("The account's email domain is not allowed")
    if old_sk not in ("PROFILE", "ROLE") or not old_id:
        raise ValueError("Select one legacy PROFILE or ROLE item")

    old_pk = f"ADMIN#{old_id}"
    new_pk = f"ADMIN#{uid}"
    source = db.get_item(old_pk, old_sk, consistent_read=True)
    if not source:
        raise ValueError("Source admin not found")
    if source.get("firebase_uid") not in (None, "", uid):
        raise ValueError("Source profile belongs to a different Firebase UID")
    if source.get("email", "").strip().casefold() != account.email.casefold():
        raise ValueError("Source email does not match the verified Firebase account")
    if db.get_item(new_pk, "PROFILE", consistent_read=True) is not None:
        raise ValueError("Destination admin already exists")

    now = datetime.now(timezone.utc)
    admin = Admin(
        id=uid, firebase_uid=uid, name=source["name"], email=account.email,
        role=source.get("role", "admin"), created_at=source.get("created_at", now),
        last_modified_at=now,
    )
    if not apply:
        return admin

    # Recheck identity, privileges and revision in the same transaction as the move.
    names, values, checks = {}, {}, []
    for field in ("email", "name", "firebase_uid", "role", "last_modified_at"):
        names["#" + field] = field
        if field in source:
            values[":" + field] = source[field]
            checks.append(f"#{field} = :{field}")
        else:
            checks.append(f"attribute_not_exists(#{field})")
    item = {k: v for k, v in source.items() if not k.startswith("GSI")}
    item.update(AdminsRepository(db).profile_item(admin))
    db.transact_write([
        {"Put": {"Item": item, "ConditionExpression": "attribute_not_exists(PK)"}},
        {"Delete": {
            "Key": {"PK": old_pk, "SK": old_sk},
            "ConditionExpression": " AND ".join(checks),
            "ExpressionAttributeNames": names, "ExpressionAttributeValues": values,
        }},
    ])
    return admin


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--table", required=True, help="Must match DYNAMODB_TABLE_NAME")
    parser.add_argument("--old-id", required=True, help="Existing ID without ADMIN#")
    parser.add_argument("--sk", required=True, choices=["PROFILE", "ROLE"])
    parser.add_argument("--uid", required=True, help="Verified Firebase Authentication UID")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    db = Database()
    if db.table_name != args.table:
        parser.error("Table does not match DYNAMODB_TABLE_NAME")
    account = auth.get_user(args.uid, app=init_firebase())
    admin = migrate(db, args.old_id, args.sk, account, apply=args.apply)
    mode = "Moved" if args.apply else "Dry run, no writes"
    print(f"{mode} | {db.table_name} | ADMIN#{args.old_id}/{args.sk} -> ADMIN#{admin.id}/PROFILE | {admin.role}")


if __name__ == "__main__":
    main()
