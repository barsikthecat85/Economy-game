#!/usr/bin/env bash
set -euo pipefail
umask 077
dir=/var/backups/economy-game
[[ $EUID -eq 0 && -d "$dir" && ! -L "$dir" ]]
exec 9>"$dir/.backup.lock"
flock -n 9 || exit 0
[[ $(df -Pk "$dir" | awk 'END{print $4}') -ge 524288 ]] || { echo 'STOP: backup disk reserve below 512 MiB' >&2; exit 1; }
stamp=$(date -u +%Y%m%dT%H%M%SZ)
tmp=$(mktemp "$dir/.dump.XXXXXXXX")
trap 'rm -f -- "$tmp"' EXIT
# Root-owned file written by installer; never log secret.
source /etc/economy-game.env
source "$(dirname "$0")/db_backend.sh"
db_select
if [[ "$DB_BACKEND" == docker ]]; then
    DB_PASSWORD=${ECONOMY_DATABASE_URL#postgresql://economy_game:}
    DB_PASSWORD=${DB_PASSWORD%%@*}
    [[ "$DB_PASSWORD" =~ ^[0-9a-f]{64}$ ]]
    [[ $(docker port "$DB_CONTAINER" 5432/tcp) == "127.0.0.1:$DB_PORT" ]]
fi
db_dump >"$tmp"
db_archive_check "$tmp"
unset DB_PASSWORD ECONOMY_DATABASE_URL
out="$dir/economy-$stamp.dump"
[[ ! -e "$out" ]]
mv -- "$tmp" "$out"
sha256sum "$out" >"$out.sha256"
# Retention touches only this project's own backup files, after a verified new archive.
find "$dir" -maxdepth 1 -type f -name 'economy-*.dump' -mtime +7 -delete
find "$dir" -maxdepth 1 -type f -name 'economy-*.dump.sha256' -mtime +7 -delete
echo "BACKUP PASS: $out"
