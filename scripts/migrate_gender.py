"""
scripts/migrate_gender.py
--------------------------
One-time migration: set meta.gender = "M" on all existing D1 kundali documents
that do not yet have the field.

Run once:
    cd D:/astro_app
    .\\venv\\Scripts\\python.exe scripts/migrate_gender.py
"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.core.services import db_client

def main():
    collection = "astro_kundalis"

    if db_client._db is None:
        print("ERROR: MongoDB not available. Check MONGO_URI and pymongo installation.")
        sys.exit(1)

    col = db_client._db[collection]

    # Count docs missing the field
    missing = col.count_documents({"meta.gender": {"$exists": False}})
    print(f"Documents missing meta.gender: {missing}")

    if missing == 0:
        print("Nothing to migrate.")
        return

    result = col.update_many(
        {"meta.gender": {"$exists": False}},
        {"$set": {"meta.gender": "M"}},
    )
    print(f"Matched : {result.matched_count}")
    print(f"Modified: {result.modified_count}")
    print("Done. All existing kundalis now have meta.gender = 'M'.")

if __name__ == "__main__":
    main()
