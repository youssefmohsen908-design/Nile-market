# Backup and restore

The backup command runs PostgreSQL `pg_dump -Fc` and pipes the result directly into `age`. It leaves no plaintext database dump on disk. Install the supported `age` program on the VPS. Generate an age key pair on a trusted recovery machine, keep the identity private and offline, and set only the public recipient on the VPS. Use backup storage not writable by the web process.

```sh
AGE_RECIPIENT='age1yourpublicrecipient' BACKUP_DIRECTORY=/path/to/backups ./scripts/backup.sh
```

Store the artifact and its checksum offsite, restricted to authorized operators. Test restores on a clean database of the same major version. A checksum detects transfer corruption; access control and backup authenticity still matter. Back up the media volume separately, encrypted in transit and at rest, and record the copy's time with the matching database snapshot. Protect environment secrets and key recovery separately.

Example restore **to a disposable database**, from an authorized recovery machine with matching PostgreSQL client:

```sh
set -euo pipefail
age --decrypt -i /secure/age-recovery-key /backup/example.dump.age \
  | pg_restore --exit-on-error --no-owner --dbname=nile_restore_check
```

Confirm products, customers, orders, payments, messages, and download-test references to matching media in the isolated environment. Test migration on that restored copy. Verify provider state before replaying anything: do not send email, reissue payments or restore broad public access during a drill. Do not overwrite production until the operator has the correct database, backup, privacy controls and approval. Define retention, offsite copy schedule, ownership and recovery objectives for the business.
