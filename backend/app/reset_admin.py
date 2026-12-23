"""Get back in after losing the admin password: ``python -m app.reset_admin``."""

from app.db.session import SessionLocal
from app.services import users


def main() -> None:
    name = users.reset_admin(SessionLocal())
    print(f"Sign in as {name} with the password {users.DEFAULT_PASSWORD}")


if __name__ == "__main__":
    main()
