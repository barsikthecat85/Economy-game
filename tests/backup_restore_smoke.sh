#!/usr/bin/env bash
# CI-only restore drill using the disposable PostgreSQL service container.
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && -n "${ECONOMY_CI_POSTGRES_CONTAINER:-}" ]]
cid=$ECONOMY_CI_POSTGRES_CONTAINER
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
[[ $(docker exec "$cid" psql -U economy_test -d economy_test -Atc 'SELECT current_database()') == economy_test ]]
docker exec "$cid" pg_dump -U economy_test -d economy_test --no-owner --no-acl -Fc >"$tmp/test.dump"
(cd "$tmp"; sha256sum test.dump >test.sha256; sha256sum -c test.sha256)
docker exec -i "$cid" pg_restore --list <"$tmp/test.dump" >/dev/null
docker exec "$cid" createdb -U economy_test economy_restore
docker exec -i "$cid" pg_restore -U economy_test -d economy_restore --no-owner --no-acl --exit-on-error <"$tmp/test.dump"
q="SELECT (SELECT count(*) FROM eg_users),(SELECT count(*) FROM eg_games),(SELECT count(*) FROM eg_turns),(SELECT coalesce(sum(turn),0) FROM eg_games)"
a=$(docker exec "$cid" psql -U economy_test -d economy_test -Atc "$q")
b=$(docker exec "$cid" psql -U economy_test -d economy_restore -Atc "$q")
[[ "$a" == "$b" && "$a" != '0|0|0|0' ]]
echo "BACKUP RESTORE PASS: $b"
