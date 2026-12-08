"""Provision an administrator from a trusted local terminal (never via public signup)."""

import argparse
from getpass import getpass
import re
import sys

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.security import hash_password
from app.db.models import AdminRole, AuditLog, User, UserRole, utcnow
from app.db.session import SessionLocal


def _phone(value: str) -> str:
    cleaned = re.sub(r"[\s\-()]", "", value.strip())
    if not re.fullmatch(r"\+?[0-9]{7,20}", cleaned):
        raise ValueError("Enter a phone number containing 7 to 20 digits, optionally prefixed with +.")
    return cleaned


def create_admin(role: str = AdminRole.SUPER_ADMIN.value) -> int:
    if role not in {item.value for item in AdminRole}:
        print("Unsupported role. Use super_admin, product_manager, complaint_reviewer, or analyst.", file=sys.stderr)
        return 2
    print("SmartFood AI administrator provisioning (password input is hidden).")
    name = input("Administrator name: ").strip()
    if not 2 <= len(name) <= 120:
        print("Name must be between 2 and 120 characters.", file=sys.stderr)
        return 2
    email_raw = input("Administrator email: ").strip().lower()
    try:
        email = str(TypeAdapter(EmailStr).validate_python(email_raw)).lower()
        phone = _phone(input("Administrator phone: "))
    except (ValidationError, ValueError) as exc:
        print(f"Invalid administrator contact information: {exc}", file=sys.stderr)
        return 2
    password = getpass("Administrator password (minimum 14 characters): ")
    confirmation = getpass("Confirm administrator password: ")
    if password != confirmation:
        print("Passwords do not match.", file=sys.stderr)
        return 2
    if len(password) < 14 or len(password) > 128:
        print("Administrator password must be between 14 and 128 characters.", file=sys.stderr)
        return 2
    if password.casefold() in {email.casefold(), name.casefold()}:
        print("Choose a password that is not the email address or name.", file=sys.stderr)
        return 2

    db = SessionLocal()
    try:
        active_super_admin = db.scalar(
            select(User.id).where(
                User.role == UserRole.SUPER_ADMIN,
                User.admin_role == AdminRole.SUPER_ADMIN.value,
                User.is_active.is_(True),
                User.is_suspended.is_(False),
                User.deleted_at.is_(None),
            ).limit(1)
        )
        if role != AdminRole.SUPER_ADMIN.value and active_super_admin is None:
            print("Create the first account with --role super_admin before provisioning other roles.", file=sys.stderr)
            return 2
        existing = db.scalar(select(User.id).where(func.lower(User.email) == email))
        if existing is not None:
            print("An account already uses that email. The local command will not promote or overwrite it.", file=sys.stderr)
            return 2
        existing_phone = db.scalar(select(User.id).where(User.phone == phone))
        if existing_phone is not None:
            print("An account already uses that phone number.", file=sys.stderr)
            return 2

        user = User(
            role=UserRole.SUPER_ADMIN if role == AdminRole.SUPER_ADMIN.value else UserRole.ADMIN,
            admin_role=role,
            name=name,
            email=email,
            phone=phone,
            password_hash=hash_password(password),
            is_active=True,
            is_suspended=False,
        )
        db.add(user)
        db.flush()
        db.add(
            AuditLog(
                actor_user_id=None,
                actor_role="local_cli",
                action="admin.account.created",
                resource_type="administrator",
                resource_id=str(user.id),
                metadata_json={"outcome": "success", "role": role, "source": "local_cli"},
                created_at=utcnow(),
            )
        )
        db.commit()
        print(f"Administrator created: {email} ({role}). No password was displayed or stored in command history.")
        return 0
    except SQLAlchemyError as exc:
        db.rollback()
        print(f"Administrator provisioning failed ({exc.__class__.__name__}). Check backend/.env and database connectivity.", file=sys.stderr)
        return 1
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a SmartFood AI administrator using hidden terminal password entry.")
    parser.add_argument("--role", choices=[item.value for item in AdminRole], default=AdminRole.SUPER_ADMIN.value)
    args = parser.parse_args()
    raise SystemExit(create_admin(args.role))


if __name__ == "__main__":
    main()
