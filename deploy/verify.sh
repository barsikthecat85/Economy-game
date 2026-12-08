#!/usr/bin/env bash
# Read-only post-deployment checks. No creation of game or account.
set -euo pipefail
systemctl is-active --quiet economy-game
systemctl is-active --quiet economy-game-backup.timer
nginx -t
curl --max-time 10 -fsS http://127.0.0.1:8765/economy/healthz
echo
curl --max-time 10 --resolve stocks-lab.ru:443:127.0.0.1 -fsS https://stocks-lab.ru/economy/healthz
echo
systemctl show economy-game -p MemoryCurrent -p MemoryPeak -p MemoryMax -p CPUUsageNSec -p TasksCurrent
free -m
df -h /opt /var
echo 'VERIFY PASS'
