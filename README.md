# GANZA Farm Management System
Complete local Flask/SQLite application. All modules are linked from the dashboard. Currency: UGX; cups are whole numbers.

## Windows setup
Extract into a new folder, open that folder in VS Code, and run:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe init_db.py
.\.venv\Scripts\python.exe create_admin.py
.\.venv\Scripts\python.exe app.py
```
Open http://127.0.0.1:5000. For existing records, stop the old server, close DB Browser, and copy the original Ganza_db.db into this folder BEFORE initialization. Do not overwrite your original. Existing admin accounts need not be recreated. Public registration creates active attendants with a minimum six-character password. Admins set prices and manage users/backups. All users can record sales, expenses, cows and treatments, and download reports. Treatment costs are counted once. Financial weeks start Monday. Price changes cannot affect existing sale dates.

## Phone access on trusted private Wi-Fi
Run `.\.venv\Scripts\python.exe -m waitress --listen=0.0.0.0:5000 app:app` instead of app.py. Find the computer IPv4 address with `ipconfig` and open `http://YOUR-IP:5000` on a phone on the same network. Allow private-network firewall access only if needed. Do not expose this HTTP server to the internet: registration is open and six-character passwords are weak. Public hosting requires HTTPS and access controls. This is a responsive web app, not a native Android app.

## Backup and restore
Admin Backup page downloads a consistent database snapshot. Stop the server and close DB Browser before running `python restore_db.py PATH_TO_BACKUP.db`. The tool saves the existing database first. Keep backups private.

## Tests
`python smoke_test.py` runs the integrated workflow on a temporary database, including PDF/CSV exports and role checks. No live farm records are modified. No database, credentials, secret key or virtual environment is shipped. The source can be committed to GitHub after reviewing git status. Deployment is not included.
