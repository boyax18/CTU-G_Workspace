# CTU-G Workspace Development Setup

This guide initializes a new teammate development database without copying
accounts, passwords, audit history or other institutional records.

## Supported versions

- Windows 10/11
- Python 3.13.7
- Django 6.1.2
- MySQL 8.4
- Node.js 22.19.0 or compatible LTS
- npm 11.19.0
- React 19.3.1
- Vite 8.3.4

Install MySQL 8.4, create a local MySQL user with permission to create and migrate
the development database, and use loopback addresses (`127.0.0.1` or `localhost`)
for local setup.

## 1. Clone and select the branch

```powershell
git clone https://github.com/boyax18/CTU-G_Workspace.git
cd CTU-G_Workspace
git switch ronald
git pull --ff-only
```

If Git already has the repository, work from the latest `ronald` branch.

## 2. Backend environment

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

Generate a Django secret:

```powershell
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Put the printed value only in `backend/.env` as `DJANGO_SECRET_KEY`.
Set `DB_NAME=ctug_workspace`, `DB_USER`, `DB_PASSWORD`, `DB_HOST=127.0.0.1`,
and `DB_PORT=3306`. Never commit `.env`.

## 3. Frontend environment

```powershell
cd ..\frontend
npm ci
npm run build
```

## 4. Create the database

In MySQL CLI:

```sql
CREATE DATABASE ctug_workspace
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;
```

Grant the configured local MySQL user access:

```sql
CREATE USER 'ctug_dev'@'localhost' IDENTIFIED BY 'replace-with-a-local-password';
GRANT ALL PRIVILEGES ON ctug_workspace.* TO 'ctug_dev'@'localhost';
FLUSH PRIVILEGES;
```

If the user already exists, grant privileges to that account instead of creating
a duplicate.

## 5. Apply migrations

```powershell
cd ..\backend
.\.venv\Scripts\python.exe manage.py migrate
```

## Option A: Django bootstrap

This is the recommended method.

```powershell
cd backend
.\.venv\Scripts\python.exe manage.py bootstrap_workspace
```

The command initializes the canonical system roles, 10 services, 99 permissions
and 112 approved default role-permission mappings. It is repeatable and preserves
existing custom roles and unrelated records.

List eligible instructors:

```powershell
.\.venv\Scripts\python.exe manage.py bootstrap_workspace --list-eligible-instructors
```

The database account ID is the numeric `accounts.account_id`, not the public
`accounts.school_id` (CTU-G ID).

If the teammate already registered and was approved with the Instructor role,
grant Technical Super Admin using the teammate's own numeric account ID:

```powershell
.\.venv\Scripts\python.exe manage.py bootstrap_workspace --technical-super-admin-id <database-account-id>
```

The existing protected mechanism prompts securely for a designated Django
framework operator and password and preserves Instructor plus adds Admin and
Technical Super Admin.

## Option B: MySQL seed

Apply migrations first, then execute
[workspace_seed.sql](../../scripts/sql/workspace_seed.sql).

MySQL Workbench:

1. Open the SQL file.
2. Select `ctug_workspace`.
3. Execute the complete script.

MySQL CLI:

```powershell
mysql --user=<mysql-user> --password ctug_workspace < scripts\sql\workspace_seed.sql
```

The seed is repeatable and transactional. It initializes canonical definitions
and mappings; it deliberately does not assign protected Technical Super Admin
roles. Elevate an eligible Instructor with Option A's protected command:

```powershell
cd backend
.\.venv\Scripts\python.exe manage.py configure_workspace_roles --operation grant-technical-super-admin --target-account-id <database-account-id>
```

Follow the command's printed exact confirmation and interactive prompts.

## First administrator and registration

Fresh installations require an existing Django framework superuser for the
one-time first Workspace Admin bootstrap:

```powershell
cd backend
.\.venv\Scripts\python.exe manage.py bootstrap_workspace_admin --apply
```

This command authenticates the designated framework operator and creates one
new approved Workspace Admin. It does not copy the owner's account or password.
After Admin exists, teammates can register an Instructor account through the
normal registration workflow and have that account approved by an authorized
Admin.

For each Instructor's own account, identify the numeric database account ID
before Technical Super Admin elevation. Do not copy another teammate's ID.

## Start the application

From the repository root:

```powershell
.\Start-CTUG-LAN.ps1 -Local
```

The loopback-only local mode is suitable for private development. LAN mode:

```powershell
.\Start-CTUG-LAN.ps1
```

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

## Verify the configuration

```powershell
cd backend
.\.venv\Scripts\python.exe manage.py bootstrap_workspace --dry-run
.\.venv\Scripts\python.exe manage.py shell -c "from apps.access_control.models import Role,Service,Permission,RolePermission; print(Role.objects.filter(role_name__in=['Student','Instructor','Treasurer','Admin','Technical Super Admin']).count(), Service.objects.count(), Permission.objects.count(), RolePermission.objects.filter(is_active=True).count())"
.\.venv\Scripts\python.exe manage.py check
```

Use the local launcher preflight for implemented-feature verification:

```powershell
.\Start-CTUG-LAN.ps1 -Local -CheckOnly
```

Features remain subject to migrations, catalogue provisioning, activation
checks, role membership and selected-role permission enforcement.

## Updating an existing development environment

```powershell
git pull --ff-only
cd backend
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py bootstrap_workspace
```

Or regenerate and rerun the SQL seed when catalogue definitions change:

```powershell
cd backend
.\.venv\Scripts\python.exe manage.py generate_workspace_seed
```

The update process does not delete custom roles, account overrides, account
records or unrelated application records.

## Common problems

- **Database connection refused:** verify MySQL is running and `DB_HOST`,
  `DB_PORT`, `DB_USER` and `DB_PASSWORD` match a local account.
- **Django secret key missing:** set `DJANGO_SECRET_KEY` in `backend/.env`.
- **Migration fails:** run `python manage.py showmigrations` and check the exact
  MySQL error. Do not reset `ctug_workspace` if it contains existing data.
- **Technical Super Admin refused:** confirm the target is an active, Approved
  Instructor, use `account_id` (not `school_id`), and configure the designated
  framework operator through the process environment where required.
- **Role or permission mismatch:** rerun `bootstrap_workspace` and review
  `plan_permission_catalogue_v2` output. Never use SQL to weaken protected roles.
- **Frontend cannot reach backend:** use `127.0.0.1:8000` in backend startup
  and `127.0.0.1:5173` in frontend startup, and confirm ports are free.
