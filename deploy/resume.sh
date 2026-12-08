#!/usr/bin/env bash
# Resume only a completed local install whose Nginx exposure was rolled back.
set -Eeuo pipefail
umask 077
cd "$(dirname "$0")/.."
src=$PWD
fail(){ echo "STOP: $*" >&2; exit 1; }
[[ $EUID -eq 0 && "${1:-}" == '--apply' ]] || fail 'root bash deploy/resume.sh --apply'
[[ -z $(git status --porcelain) ]] || fail 'source working tree not clean'
exec 9>/run/lock/economy-game-install.lock
flock -n 9 || fail 'another Economy installation'
base=/opt/economy-game
state=$base/deploy-state
[[ -d "$state" && ! -L "$state" ]] || fail 'missing deploy state'
release=$(readlink -f "$base/current")
[[ "$release" =~ ^/opt/economy-game/releases/[a-f0-9]{40}$ && -x "$release/.venv/bin/python" ]] || fail 'unexpected release'
[[ -f /etc/economy-game.env && ! -L /etc/economy-game.env ]] || fail 'missing env'
for unit in economy-game.service economy-game-backup.service economy-game-backup.timer; do
    cmp -s "$release/deploy/$unit" "/etc/systemd/system/$unit" || fail "unit changed: $unit"
done
for f in target nginx.before nginx.after after.sha256 location.sha256 limits.sha256 health.json sites.before; do [[ -f "$state/$f" && ! -L "$state/$f" ]] || fail "missing $f"; done
target=$(cat "$state/target")
[[ "$target" == /etc/nginx/* && -f "$target" && ! -L "$target" ]] || fail 'unexpected nginx target'
cmp -s "$target" "$state/nginx.before" || fail 'nginx target has changed since rollback'
[[ $(sha256sum "$state/nginx.after" | cut -d' ' -f1) == "$(cat "$state/after.sha256")" ]] || fail 'saved nginx config hash mismatch'
[[ $(sha256sum "$release/deploy/economy-location.conf" | cut -d' ' -f1) == "$(cat "$state/location.sha256")" ]] || fail 'location hash mismatch'
[[ $(sha256sum "$release/deploy/economy-limits.conf" | cut -d' ' -f1) == "$(cat "$state/limits.sha256")" ]] || fail 'limits hash mismatch'
for f in /etc/nginx/economy-game/location.conf /etc/nginx/conf.d/zz-economy-game.conf; do [[ ! -e "$f" && ! -L "$f" ]] || fail "existing $f"; done
[[ ! -L /etc/nginx/economy-game ]] || fail 'unexpected snippet directory'
[[ -z $(ss -H -ltn 'sport = :8765') ]] || fail 'port 8765 occupied'
[[ $(awk '/MemAvailable:/{print $2}' /proc/meminfo) -ge 921600 ]] || fail 'less than 900 MiB available RAM'
nginx -t
probe(){
    for host in stocks-lab.ru portfolio.stocks-lab.ru bonds.stocks-lab.ru; do
        code=$(curl --max-time 10 --resolve "$host:443:127.0.0.1" -sS -o /dev/null -w '%{http_code}' "https://$host/")
        [[ $code =~ ^[23][0-9][0-9]$ || $code == 401 || $code == 403 ]] || return 1
        printf '%s %s\n' "$host" "$code"
    done
}
before=$(probe)
[[ "$before" == "$(cat "$state/sites.before")" ]] || fail 'existing sites differ from previous baseline'
# Rediscover and validate saved insertion before touching live files.
nginx -T >"$state/nginx.resume.dump" 2>/dev/null
python3 - "$src" "$state" <<'PY'
import sys,pathlib
sys.path.insert(0,str(pathlib.Path(sys.argv[1])/'deploy'))
from nginx_target import discover,insert
d=pathlib.Path(sys.argv[2])
p,offset=discover((d/'nginx.resume.dump').read_text())
assert str(p)==(d/'target').read_text().strip()
assert insert(p.read_text(),offset).encode()==(d/'nginx.after').read_bytes()
PY
# Recheck effective permissions and existing role cap without changing database.
source /etc/economy-game.env
source "$release/deploy/db_backend.sh"
db_select
[[ "$DB_BACKEND" == docker ]] || fail 'resume expects Docker backend'
db_capacity_check
[[ $(db_admin -d postgres -c "SELECT rolconnlimit FROM pg_roles WHERE rolname='economy_game'") == 4 ]] || fail 'DB role cap differs'
db_acl_check
unset ECONOMY_DATABASE_URL
source "$src/deploy/route_health.sh"
onexit(){
    rc=$?
    if (( rc != 0 )); then
        trap - EXIT
        echo "RESUME FAILED ($rc); rolling back route and game services" >&2
        bash "$src/deploy/rollback.sh" || echo 'ROLLBACK NEEDS MANUAL REVIEW' >&2
    fi
    exit "$rc"
}
trap onexit EXIT
systemctl enable --now economy-game.service
healthy=0
for i in $(seq 1 30); do
    if curl --max-time 2 -fsS http://127.0.0.1:8765/economy/healthz >"$state/health.json"; then healthy=1; break; fi
    sleep 1
done
[[ $healthy == 1 ]]
python3 - "$state/health.json" <<'PY'
import json,sys
v=json.load(open(sys.argv[1])); assert v['status']=='ok' and v['storage']=='postgresql'
PY
systemctl start economy-game-backup.service
systemctl enable --now economy-game-backup.timer
install -d -m 0755 /etc/nginx/economy-game
install -m 0644 "$release/deploy/economy-location.conf" /etc/nginx/economy-game/location.conf
install -m 0644 "$release/deploy/economy-limits.conf" /etc/nginx/conf.d/zz-economy-game.conf
python3 - "$src" "$state" <<'PY'
import sys,pathlib
sys.path.insert(0,str(pathlib.Path(sys.argv[1])/'deploy'))
from nginx_target import atomic
d=pathlib.Path(sys.argv[2]); p=pathlib.Path((d/'target').read_text().strip())
if p.read_bytes()!=(d/'nginx.before').read_bytes(): raise SystemExit('STOP: Nginx changed concurrently')
atomic(p,(d/'nginx.after').read_bytes())
PY
nginx -t
systemctl reload nginx
wait_economy_https "$state"
curl --max-time 10 --resolve stocks-lab.ru:443:127.0.0.1 -fsS https://stocks-lab.ru/economy/ >"$state/index.html"
grep -q 'Экономический штаб' "$state/index.html"
for asset in app.js style.css; do curl --max-time 10 --resolve stocks-lab.ru:443:127.0.0.1 -fsS "https://stocks-lab.ru/economy/assets/$asset" >/dev/null; done
after=$(probe)
printf '%s\n' "$after" >"$state/sites.after"
[[ "$before" == "$after" ]] || fail 'existing site HTTP statuses changed'
systemctl show economy-game.service -p MemoryCurrent -p MemoryPeak -p MemoryMax -p CPUUsageNSec -p TasksCurrent
systemctl status economy-game-backup.timer --no-pager
echo "RESUME PASS $(basename "$release")"
echo 'https://stocks-lab.ru/economy/'
trap - EXIT
