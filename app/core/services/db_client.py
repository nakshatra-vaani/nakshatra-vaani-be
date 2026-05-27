from typing import Dict, Any, Optional
import os
from datetime import datetime
try:
    from pymongo import MongoClient
except Exception:
    MongoClient = None
from app.config import Config

# Prefer environment variables first; fall back to Config attributes if present;
# finally default to localhost URI and database name.
_MONGO_URI = os.getenv("MONGO_URI") or getattr(Config, "MONGO_URI", None) or "mongodb://localhost:27017"
_MONGO_DB = os.getenv("MONGO_DB_NAME") or getattr(Config, "MONGO_DB_NAME", None) or "astro_app"

_client = None
_db = None
if MongoClient is not None:
    try:
        _client = MongoClient(_MONGO_URI)
        _db = _client[_MONGO_DB]
    except Exception:
        _client = None
        _db = None


def insert_document(collection: str, doc: Dict[str, Any]) -> str:
    """Insert a document and return the inserted_id as str. Raises if DB not available."""
    if _db is None:
        raise RuntimeError("MongoDB client not configured; install pymongo or set MONGO_URI")
    doc_copy = dict(doc)
    doc_copy.setdefault("created_at", datetime.utcnow())
    res = _db[collection].insert_one(doc_copy)
    return str(res.inserted_id)


def find_one(collection: str, filter: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if _db is None:
        return None
    return _db[collection].find_one(filter)


def upsert_document(collection: str, filter: Dict[str, Any], doc: Dict[str, Any]) -> str:
    if _db is None:
        raise RuntimeError("MongoDB client not configured; install pymongo or set MONGO_URI")
    res = _db[collection].update_one(filter, {"$set": doc, "$setOnInsert": {"created_at": datetime.utcnow()}}, upsert=True)
    if getattr(res, "upserted_id", None):
        return str(res.upserted_id)
    found = _db[collection].find_one(filter, {"_id": 1})
    return str(found["_id"]) if found else ""
