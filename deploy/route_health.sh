# Source-only helpers. Nginx reload is asynchronous; use a fresh connection per attempt.
wait_economy_https(){
    local state=$1 code i
    for i in $(seq 1 20); do
        code=$(curl --max-time 3 --resolve stocks-lab.ru:443:127.0.0.1 -sS -H 'Connection: close' -o "$state/public-health.json.tmp" -w '%{http_code}' https://stocks-lab.ru/economy/healthz) || code=000
        if [[ "$code" == 200 ]] && python3 - "$state/public-health.json.tmp" <<'PY'
import json,sys
try:
    v=json.load(open(sys.argv[1]))
    assert v['status']=='ok' and v['storage']=='postgresql' and v['engine_version']
except (ValueError, KeyError, AssertionError, OSError):
    sys.exit(1)
PY
        then
            mv "$state/public-health.json.tmp" "$state/public-health.json"
            echo "HTTPS HEALTH PASS (attempt $i)"
            return 0
        fi
        echo "HTTPS health attempt $i: HTTP $code"
        sleep 1
    done
    echo 'STOP: Economy HTTPS route not healthy' >&2
    return 1
}
