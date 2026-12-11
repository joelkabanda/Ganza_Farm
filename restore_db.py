import sqlite3,sys
from pathlib import Path
from contextlib import closing
from datetime import datetime
from database import DATABASE
if len(sys.argv)!=2: raise SystemExit('Usage: python restore_db.py BACKUP.db (stop server first)')
p=Path(sys.argv[1]).resolve()
if not p.is_file() or p==DATABASE.resolve(): raise SystemExit('Choose a different existing backup file.')
with closing(sqlite3.connect(p.as_uri()+'?mode=ro',uri=True)) as src:
    if src.execute('PRAGMA integrity_check').fetchone()[0]!='ok' or src.execute('PRAGMA foreign_key_check').fetchone(): raise SystemExit('Invalid backup integrity.')
    tables={r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not {'users','cows','milk_prices','milk_sales','expenses','expense_categories','cow_treatments'}<=tables: raise SystemExit('Not a GANZA database.')
    if input('Server stopped? Type RESTORE to replace current data: ')!='RESTORE': raise SystemExit('Cancelled')
    if DATABASE.exists():
        old=DATABASE.parent/'backups';old.mkdir(exist_ok=True)
        with closing(sqlite3.connect(DATABASE)) as current, closing(sqlite3.connect(old/('before-restore-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'.db'))) as saved: current.backup(saved)
    with closing(sqlite3.connect(DATABASE)) as dst: src.backup(dst)
print('Restore complete. Restart application.')
