"""Clear all collections in the configured MongoDB database used by the app.

This script uses the existing `app.core.services.db_client` module to obtain the
configured database object and drops every collection in it. Use with care — this
is destructive and irreversible.

Run:
    D:\astro_app\venv\Scripts\python.exe scripts\clear_db.py
"""
import os
import sys

# Ensure project root is on sys.path so `app` package is importable when running
# this script directly.
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app.core.services import db_client


def main():
    db = getattr(db_client, "_db", None)
    if db is None:
        print("No database configured or pymongo not available. Aborting.")
        return

    cols = db.list_collection_names()
    if not cols:
        print("No collections found in database. Nothing to do.")
        return

    print(f"Found {len(cols)} collections. Dropping all collections in DB '{db.name}'...")
    for c in cols:
        try:
            db.drop_collection(c)
            print(f"- dropped: {c}")
        except Exception as e:
            print(f"- failed to drop {c}: {e}")

    print("Done: all collections dropped.")


if __name__ == '__main__':
    main()
