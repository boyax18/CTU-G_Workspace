# CTU-G Workspace
Integration of School Systems

The account identifier is displayed as **CTU-G ID** for every role. Its database column remains `accounts.school_id`, and API requests and responses continue to use `school_id`.

New passwords must contain 8–128 characters, rate Medium or Strong, and match their confirmation. Spaces and all character types are optional. Unpredictable numeric passwords are accepted. The policy screens common patterns and obvious matches to account identifiers. Registration and recovery estimate strength locally, and Django validates every new password. Existing passwords still work at sign-in.

## Development startup

Install backend dependencies with `backend\.venv\Scripts\python -m pip install -r backend\requirements.txt`. Run `npm run build` from `frontend/` before collecting Django static files to include the live meter on the Django Admin password-change page.

From the repository root in PowerShell (uses `backend/.env`, i.e. `ctug_workspace` and your existing accounts):

```powershell
.\Start-CTUG-LAN.ps1          # LAN: detects the Wi-Fi address, starts Django + Vite, prints the URL
.\Start-CTUG-LAN.ps1 -Local   # this laptop only: adds the loopback applicant-decision profile
```

Feature availability comes from `backend/config/dev_features.py`, never from editing the launcher.
Details and troubleshooting: `docs/operations/LOCAL_SETUP_RELEASE_RUNBOOK_DRAFT.md` §2A.

For complete first-time setup, database initialization, both bootstrap methods and
Technical Super Admin elevation, see [Development Setup](docs/setup/DEVELOPMENT_SETUP.md).
