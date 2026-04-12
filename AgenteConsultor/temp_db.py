import sqlite3
import pprint

conn = sqlite3.connect('panel_users.db')
cursor = conn.cursor()

cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
tables = cursor.fetchall()
print("Tables:", tables)

for table in tables:
    table_name = table[0]
    cursor.execute(f"SELECT * FROM {table_name}")
    columns = [desc[0] for desc in cursor.description]
    rows = cursor.fetchall()
    print(f"\n--- Table: {table_name} ---")
    print("Columns:", columns)
    for row in rows:
        print(row)

conn.close()
