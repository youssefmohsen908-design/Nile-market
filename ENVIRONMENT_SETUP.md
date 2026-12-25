# Environment setup

Use Python 3.12, PostgreSQL 16 and Docker Compose v2 where available. Docker Desktop gives Fedora/Ubuntu/macOS/Windows a comparable development environment; the project also runs in a Python virtual environment. Gunicorn is the Linux production server; do not use it for native Windows development.

```sh
python -m venv .venv
. .venv/bin/activate                 # PowerShell: .venv\Scripts\Activate.ps1
python -m pip install --require-hashes -r requirements.txt
```

Create an empty PostgreSQL database and owning application role through your local PostgreSQL administrator. Do not use PostgreSQL's superuser as the application's login. For tests only, the Django test user needs permission to create/drop a disposable database. Example local shell (use local values, not production credentials):

```sh
export POSTGRES_DB=nile_market POSTGRES_USER=nile_market POSTGRES_HOST=127.0.0.1 POSTGRES_PORT=5432
export POSTGRES_PASSWORD='your-local-password'
export NILE_DEBUG=1 PYTHONPATH="$PWD:$PWD/backend"
python backend/manage.py migrate
python backend/manage.py setup_roles
python backend/manage.py seed_reference            # development only; optional
python backend/manage.py createsuperuser
python backend/manage.py runserver
```

Windows PowerShell equivalent: set variables with `$env:POSTGRES_DB = 'nile_market'`, etc.; use `$env:PYTHONPATH = "$PWD;$PWD\backend"`. Run the same `python backend/manage.py` commands. Native development uses in-memory throttling and eager background work unless `REDIS_URL` and `CELERY_BROKER_URL` are configured; this is not a production substitute for a shared Redis.

HTTP, console mail, local reference stock and localhost secrets are for development only. Production uses `.env.example` as a starting point. Use locally generated secrets, never a password manager export in the repository. No `.env`, certificates, backup dumps or customer media should enter Git. `requirements.in` contains direct version pins; `requirements.txt` pins and hashes the resolved dependency set. To regenerate: `uv pip compile requirements.in --python-version 3.12 --universal --generate-hashes -o requirements.txt`, then test/audit the candidate before merging.
