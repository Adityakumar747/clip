"""Provision local reviewer accounts from a trusted terminal in backend/."""
import argparse
from getpass import getpass

from app.review_identity import set_account
from app.studio import reviews, storage


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["set", "disable"])
    parser.add_argument("username")
    args = parser.parse_args()
    password = None
    if args.action == "set":
        password = getpass("Reviewer passphrase (14–256 characters): ")
        if password != getpass("Repeat passphrase: "):
            parser.error("Passphrases do not match.")
    storage().mkdir(parents=True, exist_ok=True)
    try:
        with reviews() as db:
            set_account(db, args.username, password)
    except ValueError as err:
        parser.error(str(err))
    print("Reviewer account updated. Previous sessions are closed.")


if __name__ == "__main__":
    main()
