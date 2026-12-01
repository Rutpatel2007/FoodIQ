"""Administration CLI.

python -m backend.app.security.cli create-admin --username alice --name "Alice Analyst"
    The password is read from FOODIQ_ADMIN_PASSWORD or prompted for (never passed on the command line).
python -m backend.app.security.cli check-config
"""
import argparse
import getpass
import os
import sys

from backend.app.security import auth, startup


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create-admin")
    c.add_argument("--username", required=True)
    c.add_argument("--name", required=True)
    sub.add_parser("check-config")
    a = ap.parse_args(argv)
    if a.cmd == "create-admin":
        pw = os.getenv("FOODIQ_ADMIN_PASSWORD") or getpass.getpass("New administrator password: ")
        try:
            u = auth.create_user(a.username, a.name, "admin", pw, actor="cli")
        except auth.AuthError as e:
            print("error:", e, file=sys.stderr)
            return 2
        print("created administrator", u["username"])
        return 0
    found = startup.problems()
    print("\n".join(found) if found else "configuration OK")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
