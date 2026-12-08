#!/usr/bin/env bash
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && -n "${ECONOMY_CI_POSTGRES_CONTAINER:-}" ]]
source deploy/db_backend.sh
DB_BACKEND=docker
DB_CONTAINER=$ECONOMY_CI_POSTGRES_CONTAINER
DB_PORT=5432
# CI image port mapping may be 0.0.0.0; production preflight deliberately forbids it.
db_capacity_check
db_create
[[ $(db_admin -d postgres -c "SELECT rolconnlimit FROM pg_roles WHERE rolname='economy_game'") == 4 ]]
db_acl_check
# Verify actual TCP login and SQL role privileges; existing CI data remains intact.
printf '%s' "$DB_DSN" | python -c 'import sys,psycopg; d=sys.stdin.read(); c=psycopg.connect(d); assert c.execute("select current_database(),current_user").fetchone()==("economy_game","economy_game"); c.execute("create table isolated_test (i int)"); c.execute("insert into isolated_test values (42)"); c.commit(); c.close()'
tmp=$(mktemp); trap 'rm -f "$tmp"' EXIT
db_dump >"$tmp"
db_archive_check "$tmp"
# Simulate unsafe PUBLIC grant in disposable CI database; must fail closed.
db_admin -d economy_test -c 'GRANT SELECT ON eg_users TO PUBLIC'
if db_acl_check; then echo 'ACL guard failed'; exit 1; fi
db_admin -d economy_test -c 'REVOKE SELECT ON eg_users FROM PUBLIC'
db_acl_check
echo 'SHARED DB PASS: dedicated TCP role, SCRAM, ACL guard, scoped dump'
