import app.core.services.db_client as db
print('MONGO_URI ->', db._MONGO_URI)
print('MONGO_DB  ->', db._MONGO_DB)
print('db available ->', db._db is not None)
