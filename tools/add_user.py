"""Give a staff member a sign-in on the deployed system.

    python tools/add_user.py --site "Demo Diagnostic Centre" --login dr-sharma --name "Dr Sharma" --role doctor

Creates the staff record (if missing) and a Cognito user with a random
password, which is printed once. Share it with the person privately.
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
    args = parser.parse_args()

    out = outputs()
    staff = {"login": args.login, "name": args.name, "role": args.role}
    if args.supervisor_login:
        staff["supervisor_login"] = args.supervisor_login
    result = invoke(out, {"followthrough_internal": "bootstrap", "site": {"name": args.site}, "staff": [staff]})
    print("staff:", result)
    password = ensure_user(out["UserPoolId"], args.login.strip().lower())
    print(f"password for {args.login}: {password}" if password else f"{args.login} already had a sign-in")


if __name__ == "__main__":
    main()
