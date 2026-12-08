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
runuser -u economy_game -- pg_dump --no-owner --no-acl -Fc -d economy_game >"$tmp"
pg_restore --list "$tmp" >/dev/null
out="$dir/economy-$stamp.dump"
[[ ! -e "$out" ]]
mv -- "$tmp" "$out"
sha256sum "$out" >"$out.sha256"
# Retention touches only this project's own backup files, after a verified new archive.
find "$dir" -maxdepth 1 -type f -name 'economy-*.dump' -mtime +7 -delete
find "$dir" -maxdepth 1 -type f -name 'economy-*.dump.sha256' -mtime +7 -delete
echo "BACKUP PASS: $out"
