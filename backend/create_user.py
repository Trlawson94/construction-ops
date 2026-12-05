
from getpass import getpass

from app.db import Base, engine, SessionLocal
from app.models import User
from app.auth import password_hash


def create_user():
    # Ensure database tables exist
    Base.metadata.create_all(bind=engine)

    print("\n=== Construction CRM User Setup ===")
    print(f"Database: {engine.url.render_as_string(hide_password=True)}")

    email = input("Email: ").strip().lower()
    name = input("Display name: ").strip()
    password = getpass("Password: ")
    role = input("Role (org_admin/admin/pm/estimator/viewer): ").strip().lower()

    if role not in ("org_admin", "admin", "pm", "estimator", "viewer"):
        print("Invalid role.")
        return

    minimum_password_length = 12 if role == "org_admin" else 8
    if not email or not name or len(password) < minimum_password_length:
        print(f"Email, name and password of at least {minimum_password_length} characters required.")
        return

    with SessionLocal() as db:
        user = db.query(User).filter_by(email=email).first()

        if user:
            confirm = input("User exists. Update credentials? (y/n): ")
            if confirm.lower() != "y":
                return

            if user.role != role:
                print("Existing account roles cannot be changed with this script.")
                return

            user.password_hash = password_hash.hash(password)
            user.display_name = name
        else:
            user = User(
                email=email,
                display_name=name,
                password_hash=password_hash.hash(password),
                role=role,
            )
            db.add(user)

        db.commit()
        db.refresh(user)

        print("\nUser saved successfully!")
        print(f"User ID: {user.id}")
        print(f"Email: {user.email}")
        print(f"Role: {user.role}")


if __name__ == "__main__":
    create_user()
