#!/usr/bin/env bash
# Explicit beta backup only. Never touches legacy or research16 storage.
set -euo pipefail
umask 077
[[ $# == 2 ]] || { echo 'Usage: bash backup.sh /secure/beta.env /secure/backup-root' >&2; exit 2; }
here="$(cd "$(dirname "$0")" && pwd)"
envfile="$(realpath "$1")"
root="$(realpath "$2")"
[[ -d "$root" && ! -L "$2" && "$(stat -c %a "$root")" == 700 ]] || { echo 'Existing 0700 backup directory required' >&2; exit 2; }
python3 "$here/preflight.py" "$envfile"
unset GAME19_DB_PASSWORD GAME19_ORIGIN GAME19_PREFIX COMPOSE_PROJECT_NAME COMPOSE_FILE COMPOSE_ENV_FILES
dc=(docker compose --project-name economy-game19-beta --env-file "$envfile" -f "$here/compose.yml")
q() { "${dc[@]}" exec -T db psql -X -U economy_beta -d economy_research18 -Atqc "$1"; }
[[ "$(q 'SELECT current_database()')" == economy_research18 ]]
[[ "$(q 'SELECT schema_version FROM r18_meta WHERE singleton')" == 1 ]]
[[ "$(q "SELECT count(*) FROM pg_class WHERE relkind IN ('r','p') AND (left(relname,3)='eg_' OR left(relname,4)='r16_')")" == 0 ]]
tmp="$(mktemp -d "$root/.game19-XXXXXX")"
trap 'rm -rf -- "$tmp"' EXIT
"${dc[@]}" exec -T db pg_dump -U economy_beta -d economy_research18 --no-owner --no-acl -Fc >"$tmp/beta.dump"
[[ -s "$tmp/beta.dump" ]]
"${dc[@]}" exec -T db pg_restore --list <"$tmp/beta.dump" >/dev/null
(cd "$tmp"; sha256sum beta.dump >SHA256SUMS; sha256sum -c SHA256SUMS)
dest="$root/beta19-$(date -u +%Y%m%dT%H%M%SZ)-$(basename "$tmp" | cut -d- -f2)"
mv -T -- "$tmp" "$dest"
trap - EXIT
printf 'BETA BACKUP PASS: %s\n' "$dest"
