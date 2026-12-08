#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
fail(){ echo "STOP: $*" >&2; exit 1; }
[[ $EUID -eq 0 ]] || fail 'run as root'
for x in python3 git nginx systemctl ss curl runuser psql pg_dump pg_restore flock useradd sha256sum; do command -v "$x" >/dev/null || fail "missing $x"; done
python3 -c 'import sys,venv; assert sys.version_info >= (3,12)' || fail 'Python 3.12+ with venv required'
python3 -m ensurepip --version >/dev/null 2>&1 || fail 'Python ensurepip missing (install python3-venv separately)'
[[ $(awk '/MemAvailable:/{print $2}' /proc/meminfo) -ge 921600 ]] || fail 'less than 900 MiB available RAM'
[[ $(df -Pk /opt | awk 'END{print $4}') -ge 3145728 ]] || fail 'less than 3 GiB free disk /opt'
[[ $(df -Pk /var | awk 'END{print $4}') -ge 3145728 ]] || fail 'less than 3 GiB free disk /var'
[[ $(stat -fc %T /sys/fs/cgroup) == cgroup2fs ]] || fail 'cgroup v2 required for memory limits'
[[ -d /etc/nginx/conf.d ]] || fail 'Nginx conf.d missing'
systemctl is-active --quiet nginx || fail 'Nginx not active'
nginx -t
[[ -z $(ss -H -ltn 'sport = :8765') ]] || fail 'port 8765 occupied'
for p in /opt/economy-game /etc/economy-game.env /etc/nginx/economy-game /etc/nginx/conf.d/zz-economy-game.conf /etc/systemd/system/economy-game.service /etc/systemd/system/economy-game-backup.service /etc/systemd/system/economy-game-backup.timer /var/backups/economy-game; do [[ ! -e "$p" && ! -L "$p" ]] || fail "existing $p; do not overwrite"; done
! getent passwd economy_game >/dev/null || fail 'system account already exists'
! getent group economy_game >/dev/null || fail 'system group already exists'
# Existing local PostgreSQL only. No package install, no pg_hba/config changes.
pg(){ runuser -u postgres -- psql -X -v ON_ERROR_STOP=1 -At -d postgres "$@"; }
[[ $(pg -c 'SELECT 1') == 1 ]] || fail 'no accessible local PostgreSQL; Docker-only requires separate review'
[[ $(pg -c "SELECT count(*) FROM pg_roles WHERE rolname='economy_game'") == 0 ]] || fail 'DB role exists'
[[ $(pg -c "SELECT count(*) FROM pg_database WHERE datname='economy_game'") == 0 ]] || fail 'database exists'
pg -c "SELECT current_setting('server_version'),current_setting('data_directory'),current_setting('max_connections')"
# A verified TLS request against current local Nginx. Do not ignore cert errors.
code=$(curl --max-time 10 --resolve stocks-lab.ru:443:127.0.0.1 -sS -o /dev/null -w '%{http_code}' https://stocks-lab.ru/)
[[ $code =~ ^[23][0-9][0-9]$ ]] || fail "main site HTTP $code"
tmp=$(mktemp); trap 'rm -f "$tmp"' EXIT
nginx -T >"$tmp" 2>/dev/null
python3 deploy/nginx_target.py discover "$tmp"
echo 'PREFLIGHT PASS (read-only checks; same-origin application security still requires operator review)'
