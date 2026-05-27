import traceback
from app.core.services import db_client

print('MONGO_URI ->', db_client._MONGO_URI)
print('MONGO_DB  ->', db_client._MONGO_DB)
print('Mongo client present:', db_client._db is not None)

if db_client._db is None:
    print('No DB connection available (client not configured or pymongo missing).')
else:
    try:
        res = db_client._db.command({'ping': 1})
        print('Ping response:', res)
        # Try an insert into a test collection and then remove it
        test_col = 'test_connection_collection'
        inserted_id = db_client.insert_document(test_col, {'test': True})
        print('Inserted test doc id:', inserted_id)
        db_client._db[test_col].delete_one({'_id': db_client._db[test_col].find_one({'test': True})['_id']})
        print('Cleanup done')
    except Exception:
        print('Ping/insert failed:')
        traceback.print_exc()
