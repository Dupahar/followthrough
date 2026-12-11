"""Give a staff member a sign-in on the deployed system.

    python tools/add_user.py --site "Demo Diagnostic Centre" --login dr-sharma --name "Dr Sharma" --role doctor

Creates the staff record (if missing) and a Cognito user with a temporary
password, shown once on this terminal. Give it to the person privately; the
sign-in page makes them choose their own password the first time.
"""

from __future__ import annotations

import argparse

from deploy import ensure_user, invoke, outputs

ROLES = ("radiographer", "doctor", "health_worker", "supervisor", "programme_officer")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--site", required=True, help="exact site name")
    parser.add_argument("--login", required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--role", required=True, choices=ROLES)
    parser.add_argument("--supervisor-login")
    parser.add_argument("--create-site", action="store_true", help="create the site if no site has this name")
    args = parser.parse_args()

    out = outputs()
    staff = {"login": args.login, "name": args.name, "role": args.role}
    if args.supervisor_login:
        staff["supervisor_login"] = args.supervisor_login
    job = {"followthrough_internal": "bootstrap", "site": {"name": args.site}, "staff": [staff]}
    # Without --create-site a mistyped site name is an error, not a new empty site.
    result = invoke(out, {**job, "create_site": args.create_site})
    print("staff:", result)
    password = ensure_user(out["UserPoolId"], args.login.strip().lower())
    if password is None:
        print(f"{args.login} already had a sign-in")
        return
    # Shown once, on purpose: it is temporary and must be changed at first sign-in.
    print(f"temporary password for {args.login}: {password}")
    print("It must be changed at first sign-in. It is not stored anywhere.")


if __name__ == "__main__":
    main()
