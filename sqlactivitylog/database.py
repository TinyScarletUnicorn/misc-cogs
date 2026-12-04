CREATE_TABLE = '''
CREATE TABLE IF NOT EXISTS messages(
  rowid INTEGER PRIMARY KEY ASC AUTOINCREMENT,
  timestamp TIMESTAMP NOT NULL,
  server_id STRING NOT NULL,
  channel_id STRING NOT NULL,
  user_id STRING NOT NULL,
  msg_type STRING NOT NULL,
  content STRING NOT NULL,
  clean_content STRING NOT NULL)
'''

CREATE_INDEX_1 = '''
CREATE INDEX IF NOT EXISTS idx_messages_server_id_channel_id_user_id_timestamp
ON messages(server_id, channel_id, user_id, timestamp)
'''

CREATE_INDEX_2 = '''
CREATE INDEX IF NOT EXISTS idx_messages_server_id_user_id_timestamp
ON messages(server_id, user_id, timestamp)
'''

CREATE_INDEX_3 = '''
CREATE INDEX IF NOT EXISTS idx_messages_server_id_clean_content
ON messages(server_id, clean_content)
'''

CREATE_INDEX_4 = '''
CREATE INDEX IF NOT EXISTS idx_messages_server_id_timestamp
ON messages(server_id, timestamp)
'''

CREATE_INDEX_5 = '''
CREATE INDEX IF NOT EXISTS idx_messages_server_id_channel_id_timestamp
ON messages(server_id, channel_id, timestamp)
'''

SCHEMA_STATEMENTS = (
    CREATE_TABLE,
    CREATE_INDEX_1,
    CREATE_INDEX_2,
    CREATE_INDEX_3,
    CREATE_INDEX_4,
    CREATE_INDEX_5,
)


async def initialize_schema(cursor):
    for statement in SCHEMA_STATEMENTS:
        await cursor.execute(statement)
