#!/usr/bin/env bash
set -euo pipefail
umask 077
: "${AGE_RECIPIENT:?Set the age public recipient; keep the private key off the server}"
root="$(cd -- "$(dirname -- "$0")/.." && pwd)"
cd "$root"
output="${BACKUP_DIRECTORY:-backups}"
mkdir -p -- "$output"
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
final="$output/nile-db-$stamp.dump.age"
tmp="$(mktemp "$output/.nile-backup.XXXXXX")"
trap 'rm -f -- "$tmp"' EXIT
docker compose -f docker-compose.prod.yml exec -T db sh -ec 'pg_dump -Fc -U "$POSTGRES_USER" "$POSTGRES_DB"' | age --recipient "$AGE_RECIPIENT" -o "$tmp"
test -s "$tmp"
mv -- "$tmp" "$final"
sha256sum "$final"
