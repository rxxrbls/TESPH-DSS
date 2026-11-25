"""Check runtime DB and prepared_transactions columns."""
import os
import sqlite3
from etl_config import RUNTIME_DB_PATH

print("DB path:", RUNTIME_DB_PATH)
print("DB exists:", os.path.isfile(str(RUNTIME_DB_PATH)))

if os.path.isfile(str(RUNTIME_DB_PATH)):
    with sqlite3.connect(str(RUNTIME_DB_PATH)) as conn:
        tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
        print("Tables:", tables)
        for t in tables:
            cols = [r[1] for r in conn.execute(f"PRAGMA table_info({t})").fetchall()]
            row_count = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            print(f"  {t}: {row_count:,} rows | cols[:8]: {cols[:8]}")
