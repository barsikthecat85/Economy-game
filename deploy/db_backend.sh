#!/usr/bin/env bash
# Source-only helpers. Production selects the fixed Bond Lab container and loopback mapping.
# No container/network/pg_hba changes. No credentials printed.
db_select(){
    DB_BACKEND=${ECONOMY_DB_BACKEND:-native}
    case "$DB_BACKEND" in
      native) ;;
      docker) DB_CONTAINER=bondlab-db; DB_PORT=55432 ;;
      *) echo 'STOP: unknown DB backend' >&2; return 1 ;;
    esac
}
db_admin(){
    if [[ "$DB_BACKEND" == docker ]]; then
        docker exec -i -u postgres "$DB_CONTAINER" sh -c 'exec psql -X -v ON_ERROR_STOP=1 -At -U "${POSTGRES_USER:-postgres}" "$@"' sh "$@"
    else
        runuser -u postgres -- psql -X -v ON_ERROR_STOP=1 -At "$@"
    fi
}
db_preflight(){
    if [[ "$DB_BACKEND" == docker ]]; then
        [[ $(docker inspect --format '{{.State.Running}}' "$DB_CONTAINER") == true ]] || return 1
        [[ $(docker port "$DB_CONTAINER" 5432/tcp) == "127.0.0.1:$DB_PORT" ]] || { echo 'STOP: unexpected database port mapping' >&2; return 1; }
        [[ $(db_admin -d postgres -c "SELECT rolsuper FROM pg_roles WHERE rolname=current_user") == t ]] || { echo 'STOP: container admin is not superuser' >&2; return 1; }
        docker exec -u postgres "$DB_CONTAINER" sh -c 'command -v pg_dump >/dev/null && command -v pg_restore >/dev/null'
    fi
    [[ $(db_admin -d postgres -c 'SELECT 1') == 1 ]] || return 1
    [[ $(db_admin -d postgres -c "SELECT count(*) FROM pg_roles WHERE rolname='economy_game'") == 0 ]] || { echo 'STOP: DB role exists' >&2; return 1; }
    [[ $(db_admin -d postgres -c "SELECT count(*) FROM pg_database WHERE datname='economy_game'") == 0 ]] || { echo 'STOP: database exists' >&2; return 1; }
    # Keep a connection margin; only the Economy role is subsequently capped.
    [[ $(db_admin -d postgres -c "SELECT current_setting('max_connections')::int-count(*) FROM pg_stat_activity") -ge 20 ]] || { echo 'STOP: insufficient DB connection headroom' >&2; return 1; }
    db_admin -d postgres -c "SELECT current_setting('server_version'),current_setting('max_connections'),count(*) FROM pg_stat_activity"
}
db_create(){
    if [[ "$DB_BACKEND" == docker ]]; then
        # Hex password, generated on VPS; only SCRAM verifier is sent in SQL.
        DB_PASSWORD=$(python3 -c 'import secrets; print(secrets.token_hex(32))')
        verifier=$(printf '%s' "$DB_PASSWORD" | python3 -c 'import sys,secrets,hashlib,hmac,base64; p=sys.stdin.buffer.read(); s=secrets.token_bytes(16); k=hashlib.pbkdf2_hmac("sha256",p,s,4096); c=hmac.digest(k,b"Client Key","sha256"); server=hmac.digest(k,b"Server Key","sha256"); b=lambda x:base64.b64encode(x).decode(); print("SCRAM-SHA-256$4096:"+b(s)+"$"+b(hashlib.sha256(c).digest())+":"+b(server))')
        printf "CREATE ROLE economy_game LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS CONNECTION LIMIT 12 PASSWORD '%s';\n" "$verifier" | db_admin -d postgres
        unset verifier
        DB_DSN="postgresql://economy_game:$DB_PASSWORD@127.0.0.1:$DB_PORT/economy_game?connect_timeout=5"
    else
        db_admin -d postgres -c 'CREATE ROLE economy_game LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS CONNECTION LIMIT 12'
        DB_DSN='postgresql:///economy_game?user=economy_game'
    fi
    db_admin -d postgres -c 'CREATE DATABASE economy_game OWNER economy_game'
    db_admin -d postgres -c 'REVOKE ALL ON DATABASE economy_game FROM PUBLIC'
    db_admin -d postgres -c "ALTER ROLE economy_game IN DATABASE economy_game SET statement_timeout = '10s'"
    db_admin -d postgres -c "ALTER ROLE economy_game IN DATABASE economy_game SET idle_in_transaction_session_timeout = '15s'"
}
db_acl_check(){
    # Inspect effective PUBLIC/membership privileges as admin, without connecting as
    # the game role to other databases or reading any user table contents.
    local dbs db count
    dbs=$(db_admin -d postgres -c "SELECT datname FROM pg_database WHERE datallowconn AND NOT datistemplate AND datname<>'economy_game' AND has_database_privilege('economy_game',oid,'CONNECT')") || return 1
    while IFS= read -r db; do
        [[ -n "$db" ]] || continue
        count=$(db_admin -d "$db" -c "SELECT
          (SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
           WHERE n.nspname NOT LIKE 'pg_%' AND n.nspname<>'information_schema'
           AND CASE WHEN c.relkind='S' THEN has_sequence_privilege('economy_game',c.oid,'USAGE,SELECT,UPDATE')
                    WHEN c.relkind IN ('r','p','v','m','f') THEN has_table_privilege('economy_game',c.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER') OR has_any_column_privilege('economy_game',c.oid,'SELECT,INSERT,UPDATE,REFERENCES')
                    ELSE false END)
          +(SELECT count(*) FROM pg_namespace n WHERE n.nspname NOT LIKE 'pg_%' AND n.nspname<>'information_schema' AND has_schema_privilege('economy_game',n.oid,'CREATE'))
          +(SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname NOT LIKE 'pg_%' AND n.nspname<>'information_schema' AND p.prosecdef AND has_function_privilege('economy_game',p.oid,'EXECUTE'))") || return 1
        [[ "$count" == 0 ]] || { echo 'STOP: shared database grants unsafe effective privileges; no ACL changes made' >&2; return 1; }
    done <<<"$dbs"
    echo 'DB ACL PASS: no detected application-table/sequence/create/definer privileges in other connectable databases'
}
db_dump(){
    if [[ "$DB_BACKEND" == docker ]]; then
        printf '%s\n' "$DB_PASSWORD" | docker exec -i -u postgres "$DB_CONTAINER" sh -c 'IFS= read -r PGPASSWORD; export PGPASSWORD; exec pg_dump -h 127.0.0.1 -U economy_game --no-owner --no-acl -Fc -d economy_game'
    else
        runuser -u economy_game -- pg_dump --no-owner --no-acl -Fc -d economy_game
    fi
}
db_archive_check(){
    if [[ "$DB_BACKEND" == docker ]]; then
        docker exec -i -u postgres "$DB_CONTAINER" pg_restore --list <"$1" >/dev/null
    else
        pg_restore --list "$1" >/dev/null
    fi
}
