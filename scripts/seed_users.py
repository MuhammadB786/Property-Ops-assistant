"""Create the fictional demo logins, set their roles and property assignments.

Safe to run more than once: existing users are reused, not duplicated.
Uses the SECRET key, which bypasses row-level security, so run it only on
your own machine.

    uv run scripts/seed_users.py
"""

from supabase import create_client

from demo_users import DEMO_USERS
from settings import require


def find_user_id(admin, email: str) -> str | None:
    page = 1
    while True:
        users = admin.auth.admin.list_users(page=page, per_page=200)
        for user in users:
            if (user.email or "").lower() == email.lower():
                return user.id
        if len(users) < 200:
            return None
        page += 1


def main() -> None:
    admin = create_client(require("SUPABASE_URL"), require("SUPABASE_SECRET_KEY"))
    password = require("DEMO_USER_PASSWORD")

    for person in DEMO_USERS:
        user_id = find_user_id(admin, person["email"])
        if user_id is None:
            created = admin.auth.admin.create_user(
                {
                    "email": person["email"],
                    "password": password,
                    # Mark the email confirmed so no confirmation email is sent.
                    "email_confirm": True,
                    "user_metadata": {"full_name": person["full_name"]},
                }
            )
            user_id = created.user.id
            action = "created"
        else:
            # Keep the password in step with .env in case it changed.
            admin.auth.admin.update_user_by_id(user_id, {"password": password})
            action = "exists "

        # The sign-up trigger made an inactive 'staff' profile; set the real
        # role and activate it (the step an admin does for each new hire).
        admin.table("profiles").update(
            {"role": person["role"], "is_active": True}
        ).eq("id", user_id).execute()

        # Replace this person's property assignments with the ones listed.
        admin.table("property_staff").delete().eq("user_id", user_id).execute()
        if person["properties"]:
            admin.table("property_staff").insert(
                [{"property_id": pid, "user_id": user_id} for pid in person["properties"]]
            ).execute()

        print(f"{action}  {person['email']:<30} role={person['role']}")

    print("\nDone. Now run: uv run scripts/check_rls.py")


if __name__ == "__main__":
    main()
