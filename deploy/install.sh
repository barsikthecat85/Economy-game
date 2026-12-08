#!/usr/bin/env bash
# First install only; refuses any pre-existing target resources. No apt, no PostgreSQL or DNS configuration edits.
set -Eeuo pipefail
umask 077
cd "$(dirname "$0")/.."
[[ $EUID -eq 0 && "${1:-}" == '--apply' ]] || { echo 'Usage: root bash deploy/install.sh --apply'; exit 1; }
[[ -z $(git status --porcelain) ]] || { echo 'STOP: source working tree not clean'; exit 1; }
exec 9>/run/lock/economy-game-install.lock
flock -n 9 || { echo 'STOP: another Economy installation'; exit 1; }
bash deploy/preflight.sh
src=$PWD
sha=$(git rev-parse HEAD)
base=/opt/economy-game
state=$base/deploy-state
release=$base/releases/$sha
# Capture existing sites before any server changes; TLS checked, compare status codes after reload.
probe(){
    for host in stocks-lab.ru portfolio.stocks-lab.ru bonds.stocks-lab.ru; do
        code=$(curl --max-time 10 --resolve "$host:443:127.0.0.1" -sS -o /dev/null -w '%{http_code}' "https://$host/")
        [[ $code =~ ^[23][0-9][0-9]$ || $code == 401 || $code == 403 ]] || { echo "STOP: $host HTTP $code" >&2; return 1; }
        printf '%s %s\n' "$host" "$code"
    done
}
before=$(probe)
echo "$before"
install -d -m 0755 "$base" "$base/releases" "$release"
install -d -m 0700 "$state"
printf '%s\n' "$before" >"$state/sites.before"
onexit(){
    rc=$?
    if (( rc != 0 )); then
        trap - EXIT
        echo "INSTALL FAILED ($rc). Attempting isolated rollback; DB/files retained." >&2
        bash "$src/deploy/rollback.sh" || echo 'ROLLBACK NEEDS MANUAL REVIEW' >&2
    fi
    exit "$rc"
}
trap onexit EXIT
git archive "$sha" | tar -x -C "$release"
chmod -R a+rX "$release"
(umask 022; python3 -m venv "$release/.venv"; "$release/.venv/bin/python" -m pip install --disable-pip-version-check --no-cache-dir -r "$release/requirements-web.txt")
chmod -R a+rX "$release"
ln -s "$release" "$base/current"
# Isolated service account; PostgreSQL peer authentication, no password in repo or process args.
useradd --system --user-group --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin economy_game
pg(){ runuser -u postgres -- psql -X -v ON_ERROR_STOP=1 -At -d postgres "$@"; }
pg -c 'CREATE ROLE economy_game LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION CONNECTION LIMIT 12'
pg -c 'CREATE DATABASE economy_game OWNER economy_game'
pg -c 'REVOKE ALL ON DATABASE economy_game FROM PUBLIC'
# Scope these changes to the dedicated role and database only.
pg -c "ALTER ROLE economy_game IN DATABASE economy_game SET statement_timeout = '10s'"
pg -c "ALTER ROLE economy_game IN DATABASE economy_game SET idle_in_transaction_session_timeout = '15s'"
runuser -u economy_game -- psql -X -At -v ON_ERROR_STOP=1 -d economy_game -c 'SELECT current_user' | grep -Fx economy_game
cat >/etc/economy-game.env <<'ENV'
ECONOMY_DATABASE_URL=postgresql:///economy_game?user=economy_game
ECONOMY_SECURE_COOKIE=1
ECONOMY_ORIGIN=https://stocks-lab.ru
ENV
chmod 0600 /etc/economy-game.env
(cd "$release" && runuser -u economy_game -- env PYTHONDONTWRITEBYTECODE=1 ECONOMY_DATABASE_URL='postgresql:///economy_game?user=economy_game' .venv/bin/python -m economy.init_db)
install -d -m 0700 /var/backups/economy-game
install -m 0644 "$release/deploy/economy-game.service" /etc/systemd/system/economy-game.service
install -m 0644 "$release/deploy/economy-game-backup.service" /etc/systemd/system/economy-game-backup.service
install -m 0644 "$release/deploy/economy-game-backup.timer" /etc/systemd/system/economy-game-backup.timer
systemctl daemon-reload
systemctl enable --now economy-game.service
healthy=0
for i in $(seq 1 30); do
    if curl --max-time 2 -fsS http://127.0.0.1:8765/economy/healthz >"$state/health.json"; then healthy=1; break; fi
    sleep 1
done
[[ $healthy == 1 ]]
python3 - "$state/health.json" <<'PY'
import json,sys
x=json.load(open(sys.argv[1])); assert x['status']=='ok' and x['storage']=='postgresql'
PY
# Backup must work before exposing the app.
systemctl start economy-game-backup.service
systemctl enable --now economy-game-backup.timer
# Re-discover active HTTPS block immediately before changing it.
nginx -T >"$state/nginx.dump" 2>/dev/null
python3 "$release/deploy/nginx_target.py" discover "$state/nginx.dump" >"$state/target.json"
target=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["path"])' "$state/target.json")
printf '%s\n' "$target" >"$state/target"
cp -- "$target" "$state/nginx.before"
# Record expected content hash before editing; rollback can distinguish external edits.
python3 - "$release" "$state" <<'PY'
import sys,pathlib,json,hashlib
sys.path.insert(0,str(pathlib.Path(sys.argv[1])/'deploy'))
from nginx_target import insert
d=pathlib.Path(sys.argv[2]); t=json.loads((d/'target.json').read_text())
raw=(d/'nginx.before').read_text()
new=insert(raw,t['offset']).encode()
(d/'nginx.after').write_bytes(new)
(d/'after.sha256').write_text(hashlib.sha256(new).hexdigest())
PY
install -d -m 0755 /etc/nginx/economy-game
install -m 0644 "$release/deploy/economy-location.conf" /etc/nginx/economy-game/location.conf
install -m 0644 "$release/deploy/economy-limits.conf" /etc/nginx/conf.d/zz-economy-game.conf
sha256sum /etc/nginx/economy-game/location.conf | cut -d' ' -f1 >"$state/location.sha256"
sha256sum /etc/nginx/conf.d/zz-economy-game.conf | cut -d' ' -f1 >"$state/limits.sha256"
python3 - "$release" "$state" <<'PY'
import sys,pathlib,json
sys.path.insert(0,str(pathlib.Path(sys.argv[1])/'deploy'))
from nginx_target import atomic
d=pathlib.Path(sys.argv[2]); p=pathlib.Path((d/'target').read_text().strip())
if p.read_bytes()!=(d/'nginx.before').read_bytes(): raise SystemExit('STOP: Nginx changed concurrently')
atomic(p,(d/'nginx.after').read_bytes())
PY
nginx -t
systemctl reload nginx
curl --max-time 10 --resolve stocks-lab.ru:443:127.0.0.1 -fsS https://stocks-lab.ru/economy/healthz >"$state/public-health.json"
python3 - "$state/public-health.json" <<'PY'
import sys,json
v=json.load(open(sys.argv[1])); assert v['status']=='ok' and v['storage']=='postgresql'
PY
curl --max-time 10 --resolve stocks-lab.ru:443:127.0.0.1 -fsS https://stocks-lab.ru/economy/ >"$state/index.html"
grep -q 'Экономический штаб' "$state/index.html"
after=$(probe)
printf '%s\n' "$after" >"$state/sites.after"
[[ "$before" == "$after" ]] || { echo 'STOP: existing site HTTP statuses changed'; exit 1; }
systemctl show economy-game.service -p MemoryCurrent -p MemoryPeak -p MemoryMax -p CPUUsageNSec -p TasksCurrent
systemctl status economy-game-backup.timer --no-pager
echo "INSTALL PASS $sha"
echo 'https://stocks-lab.ru/economy/'
trap - EXIT
