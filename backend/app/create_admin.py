"""Create (or promote) a platform super admin. Usage: python -m app.create_admin you@example.com
The password is read from the ADMIN_PASSWORD environment variable or prompted for, so it never appears in shell history."""
import getpass
import os
import sys
from .core.db import SessionLocal
from .core.security import hash_password
from . import models as m


def main() -> None:
    if len(sys.argv) != 2 or "@" not in sys.argv[1]:
        sys.exit("Usage: python -m app.create_admin you@example.com")
    email = sys.argv[1].lower()
    pw = os.getenv("ADMIN_PASSWORD") or getpass.getpass("Password (min 10 chars): ")
    if len(pw) < 10:
        sys.exit("Password must be at least 10 characters")
    with SessionLocal() as db:
        u = db.query(m.User).filter_by(email=email).first()
        if u:
            u.is_super_admin, u.password_hash = True, hash_password(pw)
            print(f"Promoted existing user {email} to super admin and reset the password")
        else:
            db.add(m.User(email=email, name="Platform Admin", password_hash=hash_password(pw), is_super_admin=True))
            print(f"Created super admin {email}")
        db.commit()


if __name__ == "__main__":
    main()
