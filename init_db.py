from database import DATABASE, BASE_DIR, get_db_connection
import sqlite3
from contextlib import closing
if __name__=='__main__':
    if not DATABASE.exists():
        with closing(sqlite3.connect(DATABASE)) as c: c.executescript((BASE_DIR/'schema.sql').read_text(encoding='utf-8'))
    with closing(sqlite3.connect(DATABASE)) as c, c:
        c.executemany('INSERT OR IGNORE INTO expense_categories(category_name) VALUES(?)',[(x,) for x in ['Animal Feeds','Treatment','Transport','Labour','Electricity','Water','Equipment','Maintenance','Other']])
    with closing(get_db_connection()):
        pass  # Apply additive migrations to fresh and existing databases.
    print('Database ready. Existing records preserved.')
