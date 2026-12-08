#!/usr/bin/env bash
# Remove only the Economy route; preserve DB, releases, backups and role.
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo 'root required'; exit 1; }
state=/opt/economy-game/deploy-state
[[ -d "$state" && ! -L "$state" ]] || { echo 'No Economy deployment state'; exit 1; }
if [[ -f "$state/target" && -f "$state/after.sha256" ]]; then
    target=$(cat "$state/target")
    [[ "$target" == /etc/nginx/* && -f "$target" && ! -L "$target" ]] || { echo 'STOP: target changed'; exit 1; }
    current=$(sha256sum "$target" | cut -d' ' -f1)
    expected=$(cat "$state/after.sha256")
    before=$(sha256sum "$state/nginx.before" | cut -d' ' -f1)
    if [[ "$current" == "$expected" ]]; then
        python3 - "$target" "$state/nginx.before" <<'PY'
import os,sys,pathlib,tempfile,stat
p=pathlib.Path(sys.argv[1]); st=p.stat()
fd,tmp=tempfile.mkstemp(prefix='.economy-restore-',dir=p.parent)
try:
    with os.fdopen(fd,'wb') as f: f.write(pathlib.Path(sys.argv[2]).read_bytes()); f.flush(); os.fsync(f.fileno())
    os.chmod(tmp,stat.S_IMODE(st.st_mode)); os.chown(tmp,st.st_uid,st.st_gid); os.replace(tmp,p)
finally:
    if os.path.exists(tmp): os.unlink(tmp)
PY
    elif [[ "$current" != "$before" ]]; then
        echo 'STOP: Nginx edited after installation; manual merge required. No overwrite.' >&2; exit 1
    fi
    # Keep snippets if validation fails; do not reload a broken configuration.
    nginx -t
    systemctl reload nginx
    # No active Economy location now. Remove only our uniquely named limits/snippet if unchanged.
    for name in /etc/nginx/conf.d/zz-economy-game.conf /etc/nginx/economy-game/location.conf; do
        if [[ -f "$name" && ! -L "$name" ]]; then
            case "$name" in */zz-economy-game.conf) ref=limits.sha256;; *) ref=location.sha256;; esac
            if [[ -f "$state/$ref" && $(sha256sum "$name" | cut -d' ' -f1) == "$(cat "$state/$ref")" ]]; then rm -- "$name"; fi
        fi
    done
    nginx -t
    systemctl reload nginx
fi
systemctl disable --now economy-game-backup.timer economy-game.service 2>/dev/null || true
systemctl stop economy-game-backup.service 2>/dev/null || true
if systemctl is-active --quiet economy-game.service || systemctl is-active --quiet economy-game-backup.timer; then echo 'STOP: Economy units still active' >&2; exit 1; fi
echo 'ROLLBACK: route removed or never activated; database, account, code and backups retained. Verify other sites.'
