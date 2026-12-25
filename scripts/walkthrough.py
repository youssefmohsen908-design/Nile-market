"""Run the Nile Market walkthrough against a disposable loopback-only database."""

import argparse
import getpass
import os
import secrets
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / ".walkthrough"


def local_environment():
    STATE.mkdir(mode=0o700, exist_ok=True)
    if STATE.is_symlink() or (os.name != "nt" and STATE.stat().st_mode & 0o077):
        raise SystemExit("Expected a private .walkthrough directory without symlinks.")
    # Restrict inherited variables so production provider settings cannot leak into this runtime.
    env = {
        key: value for key, value in os.environ.items() if key in {"PATH", "HOME", "SYSTEMROOT", "LANG", "TERM"}
    }
    secret_file = STATE / "django-secret"
    try:
        fd = os.open(secret_file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        if secret_file.is_symlink() or (os.name != "nt" and secret_file.stat().st_mode & 0o077):
            raise SystemExit("The walkthrough secret file must be private and not a symlink.") from None
    else:
        with os.fdopen(fd, "w", encoding="ascii") as output:
            output.write(secrets.token_urlsafe(64))
    env.update(
        PYTHONPATH=os.pathsep.join([str(ROOT), str(ROOT / "backend")]),
        NILE_ENV="walkthrough",
        NILE_RECORD_LOCAL="1",
        NILE_DEBUG="1",
        DJANGO_SECRET_KEY=secret_file.read_text(encoding="ascii"),
        POSTGRES_HOST="127.0.0.1",
        POSTGRES_PORT="55476",
        POSTGRES_DB="nile_walkthrough",
        POSTGRES_USER="nile_walkthrough",
        POSTGRES_PASSWORD=os.environ.get("NILE_WALKTHROUGH_DB_PASSWORD")
        or getpass.getpass("Walkthrough DB password: "),
    )
    return env


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "staff"))
    parser.add_argument("--email", default="staff@example.test")
    args = parser.parse_args()
    if args.action == "staff" and not args.email.lower().endswith((".test", ".invalid")):
        parser.error("Use a reserved .test or .invalid address for demo staff.")
    env = local_environment()

    def manage(*arguments):
        subprocess.run([sys.executable, "backend/manage.py", *arguments], cwd=ROOT, env=env, check=True)

    if args.action == "run":
        manage("migrate", "--noinput")
        manage("setup_roles")
        manage("seed_walkthrough")
        manage("runserver", "127.0.0.1:8876", "--noreload")
    else:
        manage("createsuperuser", "--email", args.email)


if __name__ == "__main__":
    main()
