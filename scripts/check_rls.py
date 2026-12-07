"""Phase 1 'done' check: log in as each demo user through the public API and
confirm they see exactly what the row-level security rules allow.

Phase 2 adds: each user can download the original file of every document
they can read, and no other.

Uses only the PUBLISHABLE key plus each user's password, the same way a
browser or the MCP server will connect, so this tests the real thing.

    uv run scripts/check_rls.py
"""

import sys

from supabase import create_client

from demo_users import DEMO_USERS
from settings import require

RIVERSIDE = "22222222-2222-2222-2222-222222222222"


def stored_files(url: str, key: str, password: str) -> dict[str, str]:
    """Every uploaded file's path -> its document title, seen as the admin."""
    admin = next(p for p in DEMO_USERS if p["role"] == "admin")
    client = create_client(url, key)
    client.auth.sign_in_with_password({"email": admin["email"], "password": password})
    rows = client.table("documents").select("title, storage_path").execute().data
    client.auth.sign_out()
    return {r["storage_path"]: r["title"] for r in rows if r["storage_path"]}


def check_user(url: str, key: str, password: str, person: dict, files: dict[str, str]) -> list[str]:
    problems: list[str] = []
    client = create_client(url, key)
    session = client.auth.sign_in_with_password(
        {"email": person["email"], "password": password}
    )
    my_id = session.user.id

    props = {r["name"] for r in client.table("properties").select("name").execute().data}
    if props != person["expect_properties"]:
        problems.append(f"properties: saw {sorted(props)}, expected {sorted(person['expect_properties'])}")

    # Ignore leftover test rows from the insert check further down.
    docs = {
        r["title"]
        for r in client.table("documents").select("title").execute().data
        if not r["title"].startswith("RLS check by ")
    }
    if docs != person["expect_documents"]:
        problems.append(f"documents: saw {sorted(docs)}, expected {sorted(person['expect_documents'])}")

    # Every chunk this user can see must belong to a document they can see.
    chunk_docs = {
        r["documents"]["title"]  # chunks -> their document, via the foreign key
        for r in client.table("chunks").select("documents(title)").execute().data
    }
    if not chunk_docs <= person["expect_documents"]:
        problems.append(f"chunks leak documents: {sorted(chunk_docs - person['expect_documents'])}")

    # Original files in Storage follow the same rules as their documents.
    for path, title in files.items():
        try:
            client.storage.from_("documents").download(path)
            could_download = True
        except Exception:
            could_download = False
        if could_download != (title in person["expect_documents"]):
            problems.append(f"file of '{title}': download {'allowed' if could_download else 'blocked'}")

    profiles = client.table("profiles").select("id").execute().data
    if person["role"] != "admin" and [p["id"] for p in profiles] != [my_id]:
        problems.append(f"profiles: saw {len(profiles)} rows, expected only their own")

    # Nobody but an admin may raise their own role. A blocked update changes 0 rows.
    if person["role"] != "admin":
        changed = client.table("profiles").update({"role": "admin"}).eq("id", my_id).execute().data
        if changed:
            problems.append("was able to promote itself to admin")

    # Try adding a document to the property this user works on (or Riverside).
    target = person["properties"][0] if person["properties"] else RIVERSIDE
    try:
        (
            client.table("documents")
            .insert(
                {
                    "title": f"RLS check by {person['email']}",
                    "doc_type": "other",
                    "audience": "staff",
                    "property_id": target,
                    "uploaded_by": my_id,
                }
            )
            .execute()
        )
        could_add = True
    except Exception:
        could_add = False
    # Only admins may delete, so the admin (checked last) removes every
    # test document, including the one the manager just added.
    if person["role"] == "admin":
        client.table("documents").delete().like("title", "RLS check by %").execute()
    if could_add != person["expect_can_add_document"]:
        problems.append(
            f"adding a document: {'allowed' if could_add else 'blocked'}, "
            f"expected {'allowed' if person['expect_can_add_document'] else 'blocked'}"
        )

    client.auth.sign_out()
    return problems


def main() -> None:
    url = require("SUPABASE_URL")
    key = require("SUPABASE_PUBLISHABLE_KEY")
    password = require("DEMO_USER_PASSWORD")

    files = stored_files(url, key, password)
    if not files:
        print("note: no uploaded files yet, so file downloads aren't checked (run ingest_seed.py)")

    # Run the admin last so it can tidy up the managers' test documents.
    people = sorted(DEMO_USERS, key=lambda p: p["role"] == "admin")
    failed = False
    for person in people:
        problems = check_user(url, key, password, person, files)
        status = "PASS" if not problems else "FAIL"
        print(f"{status}  {person['email']:<30} ({person['role']})")
        for p in problems:
            print(f"        - {p}")
        failed = failed or bool(problems)

    # Logged-out visitors must see nothing.
    anon = create_client(url, key)
    try:
        leaked = anon.table("documents").select("id").execute().data
    except Exception:
        leaked = []
    print(f"{'FAIL' if leaked else 'PASS'}  {'(not logged in)':<30} sees {len(leaked)} documents")
    failed = failed or bool(leaked)

    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
