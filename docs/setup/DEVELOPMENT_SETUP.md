# CTU-G Workspace Development Setup

This guide provisions a teammate's fresh local development database. It does not
copy accounts, passwords, audit history, or institutional records from another
installation. Do not use the setup sequence to reset or modify a database that
contains operational data.

## Supported versions

- Windows 10/11
- Python 3.13
- MySQL 8.4
- Node.js 22.12 or newer (Vite's locked engine requirement is `^20.19.0 || >=22.12.0`)
- npm 11
- React 19.3.1 and Vite 8.3.4 (installed from `frontend/package-lock.json`)

Install MySQL 8.4 and use a local MySQL account with permission to create and
migrate the development database. Use loopback addresses (`127.0.0.1` or
`localhost`) for local setup.

## 1. Clone the repository

```powershell
git clone https://github.com/boyax18/CTU-G_Workspace.git
cd CTU-G_Workspace
git switch ronald
git pull --ff-only
```

## 2. Install backend dependencies and configure the environment

```powershell
cd backend
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -r requirements-security.txt
python -m pip install -r requirements-registration.txt
python -m pip install -r requirements-outbox.txt
Copy-Item .env.example .env
```

Generate a private Django secret:

```powershell
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Edit `backend/.env` and set `DJANGO_SECRET_KEY`, `DB_NAME=ctug_workspace`,
`DB_USER`, `DB_PASSWORD`, `DB_HOST=127.0.0.1`, and `DB_PORT=3306`. The example
file enables the one-time first-Admin command only for a local `DEBUG`
development profile; the command still authenticates a framework superuser,
requires an interactive confirmation, and refuses after first use.

Generate a separate, private 32-byte outbox encryption key for local applicant
decisions:

```powershell
python -c "import base64,secrets; print(base64.b64encode(secrets.token_bytes(32)).decode())"
```

Set the printed value as `WORKSPACE_OUTBOX_KEK_V1_B64` in `backend/.env`. Keep
the key private and never commit it. Do not rotate it while encrypted outbox
items still exist. SMTP is optional and disabled by default; do not copy another
developer's mail credentials.

## 3. Install and build the frontend

```powershell
cd ..\frontend
npm ci
npm run build
```

## 4. Create a fresh local database

Create a new `ctug_workspace` database in MySQL Workbench, or run these
statements as a local MySQL administrator:

```sql
CREATE DATABASE ctug_workspace
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;
CREATE USER 'ctug_dev'@'localhost' IDENTIFIED BY 'replace-with-a-private-local-password';
GRANT ALL PRIVILEGES ON ctug_workspace.* TO 'ctug_dev'@'localhost';
FLUSH PRIVILEGES;
```

If that MySQL user already exists, grant privileges to it instead of creating a
duplicate. Update `DB_USER` and `DB_PASSWORD` in `backend/.env` to match.

## 5. Apply migrations and prepare the local-development foundation

```powershell
cd ..\backend
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py bootstrap_workspace --local-development-foundation
```

The foundation command creates the non-provisioned catalogue roles, services,
definitions, and defaults needed to initialize the first Admin and to run the
audited local feature provisioners. It intentionally leaves the
actor-attributed v2.4-v2.7 permissions and SSG Advisor role for the existing
protected provisioners to create. Do not run this staged command on an existing
workspace as a way to repair or reset it.

## 6. Create the separate framework operator and first application Admin

Create one Django framework superuser. Use it to sign in to Django Admin and
authenticate the CLI procedure that creates the first Workspace Admin.

```powershell
.\.venv\Scripts\python.exe manage.py createsuperuser
.\.venv\Scripts\python.exe manage.py bootstrap_workspace_admin --apply
```

At the second command's prompts, authenticate the framework superuser and enter
the new Workspace Admin's own CTU-G ID, email, and password. Confirm the exact
creation phrase. The command creates an approved application Admin and an audit
record; it does not turn the framework superuser into an application Admin.

## Option A: Django bootstrap (recommended)

Use the new Admin account's numeric database `account_id` as the provisioning
actor:

```powershell
.\.venv\Scripts\python.exe manage.py bootstrap_workspace --provision-local-development --actor-account-id <admin-database-account-id>
.\.venv\Scripts\python.exe manage.py bootstrap_workspace
```

The first command invokes the existing local-only, actor-attributed MT-03/MT-04
and v2.5-v2.7 provisioners. It verifies their audit receipts and fails closed
if any prerequisite or authorization record is missing. It is safe to rerun
after inspecting a failure; each provisioner is independently transactional.
The second command reconciles the complete canonical catalogue: 6 system roles,
10 services, 99 permissions, and 112 default role-permission mappings.

## Option B: MySQL seed

After migrations, foundation setup, and first-Admin creation above, run the
local feature provisioners with the same Admin actor:

```powershell
.\.venv\Scripts\python.exe manage.py bootstrap_workspace --provision-local-development --actor-account-id <admin-database-account-id>
```

Then apply the generated SQL seed from the repository root.

**MySQL CLI in Windows PowerShell:** PowerShell does not provide Bash-style
input redirection. Delegate `<` to `cmd.exe`:

```powershell
cd ..
cmd.exe /c "mysql --user=ctug_dev --password ctug_workspace < scripts\sql\workspace_seed.sql"
```

Enter the local MySQL password when prompted. The same command works from
Command Prompt without the `cmd.exe /c` prefix.

**MySQL Workbench:**

1. Open `scripts/sql/workspace_seed.sql`.
2. Select `ctug_workspace` as the default schema.
3. Execute the complete script and confirm that it finishes without SQL errors.

The SQL seed is repeatable and transactional. It initializes canonical
definitions and mappings but does not assign application roles to accounts or
perform protected administrator elevation. The local feature prerequisites
still require the Django provisioner command above; the SQL option is not a
standalone replacement for that authorized audit process.

Regenerate the seed after canonical permission changes:

```powershell
cd backend
.\.venv\Scripts\python.exe manage.py generate_workspace_seed
```

## Register and approve an Instructor

From the repository root, start the loopback-only local application in its own
PowerShell window:

```powershell
.\Start-CTUG-LAN.ps1 -Local
```

Sign in as the newly created Workspace Admin and use the normal registration
review workflow to approve a teammate's Instructor application. Do not create
or approve accounts through SQL. List eligible Instructor accounts from a
second PowerShell window:

```powershell
.\.venv\Scripts\python.exe manage.py bootstrap_workspace --list-eligible-instructors
```

The command shows each eligible account's numeric database `account_id` and
public CTU-G ID. Use the numeric database ID for the protected elevation below.

## Administer Workspace data in Django Admin

1. Run `.\.venv\Scripts\python.exe manage.py createsuperuser` from `backend/`
   if you need a framework account. Start the local backend and open
   [Django Admin](http://127.0.0.1:8000/admin/). Sign in with the framework
   account's CTU-G ID and password.
2. Under **Accounts**, use **Add account** to enter a CTU-G ID, optional email,
   approval and active status, and a confirmed password. To create another
   framework administrator, select both **Staff status** and **Superuser status**.
   Open an account to update its details or use **Change password**. The
   password-strength policy applies and existing sessions end after a reset.
3. Under **Access Control**, manage **Roles**, **Services**, **Permissions**,
   **Role permissions**, **Account permissions**, and **Account permission role
   scopes**. Create or revoke assignments under **Account roles**, or follow the
   **Workspace roles** link on the account form. A scope limits a Grant to one
   selected role. A Deny applies across the account's Workspace role contexts.
4. In **Accounts**, select an active, approved Instructor and run **Assign Admin**
   or **Assign Technical Super Admin**. Technical elevation keeps Instructor and
   adds Admin when needed. Run **Revoke Technical Super Admin** before **Revoke
   Admin** if removing both. Use either action on its own to remove only that
   role. Each change records the operator and ends the affected account's sessions.
5. Use the academic, finance, clearance and signature lists for related
   operational records. Create and delete the two draft semesters through their
   School Year. Use draft fee revision actions to approve or withdraw rates.
   Signing evidence, decided fee revisions, assessed obligations, completed
   participation and audit records are retained. Protected relationships can
   block deletion.

Workspace roles, HDAC grants, and a selected role are unnecessary for Django
Admin. The Workspace dashboard and API still enforce their own permissions,
role context and Explicit Deny. An application Technical Super Admin uses the
Workspace dashboard with their assigned Workspace roles.

## Grant Technical Super Admin through the CLI

The designated framework operator's CTU-G ID must be added to the process
allowlist for this PowerShell session. This setting is intentionally not
accepted from `backend/.env`:

```powershell
$env:WORKSPACE_ROLE_CONFIGURATION_OPERATORS = "<framework-superuser-CTU-G-ID>"
.\.venv\Scripts\python.exe manage.py bootstrap_workspace --technical-super-admin-id <instructor-database-account-id>
Remove-Item Env:\WORKSPACE_ROLE_CONFIGURATION_OPERATORS
```

Authenticate the designated framework superuser when prompted. The target must
be an active, approved Instructor and must not be a Django framework
superuser. The protected operation keeps Instructor, adds Admin if missing,
and grants Technical Super Admin. Canonical and approved Technical Super Admin
permissions are available from the validated catalogue. Django's framework
superuser and the application's Technical Super Admin remain distinct.

Use `configure_workspace_roles` for the original interactive CLI grant and
revocation procedure. It still uses its designated operator and target checks.

## Start the application and verify features

From the repository root (the registration section starts this server before
Instructor setup; do not start a duplicate instance):

```powershell
.\Start-CTUG-LAN.ps1 -Local -CheckOnly
.\Start-CTUG-LAN.ps1 -Local
```

Local mode is loopback-only and uses the existing feature registry and
database-readiness checks. Supported local functionality includes Applicant
Management, Account Directory, Access Control Management, Academic
Configuration, Enrollment Verification, Instructor class lists, onboarding,
fees, historical participation, and signature features when their prerequisite
checks pass. Production and LAN activation rules are unchanged. Optional real
email delivery requires the teammate's own SMTP credentials and explicit
local opt-in; it is not configured by the seed.

Backend-only startup:

```powershell
cd backend
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

Frontend-only startup:

```powershell
cd frontend
npm run dev -- --host 127.0.0.1
```

## Update an existing development installation

For an existing, intentionally maintained development database:

```powershell
cd backend
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py bootstrap_workspace
```

The canonical seed updates role, service, and permission metadata; it creates
missing default mappings without reactivating existing inactive roles, services,
or role-permission mappings. Custom roles, account-specific Allow/Deny
overrides, and unrelated account data are preserved. Do not run the staged
foundation flow on this existing database.

## Common problems

- **Database connection refused:** check that MySQL is running and that the
  local host, port, user, and password in `backend/.env` are correct.
- **Registration decisions are unavailable:** confirm that
  `WORKSPACE_OUTBOX_KEK_V1_B64` contains a private, valid 32-byte base64 key.
- **Local Access Control or signatures are unavailable:** rerun
  `bootstrap_workspace --provision-local-development` with the active approved
  application Admin's numeric account ID and inspect the explicit refusal.
- **Technical Super Admin elevation is refused:** use an active, approved
  Instructor's database `account_id`, keep the operator allowlist in the
  PowerShell process only, and use the separate designated framework
  superuser's credentials.
- **Frontend cannot reach the backend:** use loopback addresses and confirm
  that ports 8000 and 5173 are available.
