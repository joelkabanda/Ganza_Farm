# GANZA Farm Management System
Complete local Flask/SQLite application. All modules are linked from the dashboard. Currency: UGX; cups are whole numbers.

## Windows setup
Extract into a new folder, open that folder in VS Code, and run:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe init_db.py
.\.venv\Scripts\python.exe app.py
```
Open http://127.0.0.1:5000. For existing records, stop the old server, close DB Browser, and copy the original Ganza_db.db into this folder BEFORE initialization. Do not overwrite your original. Existing admin accounts need not be recreated. On the host computer, open http://127.0.0.1:5000, click Create Account, and select Administrator (Boss) if there is no administrator yet. Complete this setup before sharing the app on the network. Both account types are always shown on the registration page. The administrator choice is disabled on remote connections and after any administrator account exists; the page explains why. If the database already has an administrator, sign in with that account or use create_admin.py locally to create a recovery account. Additional administrators must be created through User Management by an existing administrator (or the trusted local operator can use create_admin.py for recovery). Ordinary registration creates active attendants with a minimum six-character password. Admins manage users/backups; both roles can set prices. All users can record sales, expenses, cows and treatments, and download reports. Treatment costs are counted once. Financial weeks start Monday. Price changes cannot affect existing sale dates.

## Phone access on trusted private Wi-Fi
Run `.\.venv\Scripts\python.exe -m waitress --listen=0.0.0.0:5000 app:app` instead of app.py. Find the computer IPv4 address with `ipconfig` and open `http://YOUR-IP:5000` on a phone on the same network. Allow private-network firewall access only if needed. Do not expose this HTTP server to the internet: registration is open and six-character passwords are weak. Public hosting requires HTTPS and access controls. This is a responsive web app, not a native Android app.

## Backup and restore
Admin Backup page downloads a consistent database snapshot. Stop the server and close DB Browser before running `python restore_db.py PATH_TO_BACKUP.db`. The tool saves the existing database first. Keep backups private.

## Tests
`python -m unittest smoke_test test_finance -v` runs the integrated workflows on a temporary database, including PDF/CSV exports and role checks. No live farm records are modified. No database, credentials, secret key or virtual environment is shipped. The source can be committed to GitHub after reviewing git status. Deployment is not included.

## Cash management and accounting cycles

Existing installations are upgraded automatically the next time the app opens
the SQLite database (or run `python init_db.py` first). Back up the database
before updating. Keep your existing database and secret key; do not replace
them with a fresh database.

- The administrator (boss) opens **Cash Management**, chooses a partial or full
  withdrawal, and confirms receipt with their own password. The authenticated
  account name and time are stored as electronic sign-off. Withdrawals reduce
  available net income, but are not business expenses.
- Available net income = milk income − expenses − boss withdrawals.
- Reset all current totals together to start a new accounting cycle. Confirm the
  reset with your password, a reason and the word RESET. Resetting archives the
  closing totals, does not move money, and leaves transaction history intact.
  Record any actual withdrawal separately. New records, even if backdated,
  belong to the new cycle; the historical reports still use transaction dates.
- All entry lists have Delete actions. Administrators can delete entries;
  attendants may delete only their own sales, prices, expenses, treatments and
  cows. Confirm deletion: unlike a reset, it removes the entry from totals
  and reports, with an audit event retained. Deleting a treatment or its expense
  also removes its paired record. Prices, cows and users with dependent records
  cannot be deleted; you also cannot delete your own account. Reset history is
  retained permanently.
- **Reports** shows operating profit, withdrawals and net after withdrawals
  for all accounting cycles, with separate withdrawal/reset/deletion history
  and CSV/PDF downloads. Reset snapshots remain as originally signed even if
  prior entries are later corrected or deleted.
