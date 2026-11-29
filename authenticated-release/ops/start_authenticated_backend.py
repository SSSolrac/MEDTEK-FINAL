from __future__ import annotations

import getpass
import os
import sys
from pathlib import Path

import psycopg

REPO_ROOT = Path(__file__).resolve().parents[1]
SOURCE = REPO_ROOT / 'backend-test'
API_SCRIPT_DIR = REPO_ROOT / 'scripts'
PYTHON = sys.executable
CA = Path(os.environ.get('PGSSLROOTCERT') or Path.home() / '.config/medtek/supabase-ca.crt')
AUTH_ENV = SOURCE / '.env.auth'
HOST = 'aws-0-ap-northeast-1.pooler.supabase.com'
PORT = '5432'
DATABASE = 'postgres'
ROLE = 'medtek_dss_readonly'
PROJECT_REF = 'dsyzmijfbjhuwcpqomho'
POOLER_USER = f'{ROLE}.{PROJECT_REF}'
API_HOST = '127.0.0.1'
API_PORT = os.environ.get('MEDTEK_API_PORT', '8033')
SCHEMAS = ('medtek_migration_v3', 'medtek_research_archive')
EXPECTED_RELATIONS = {
    ('medtek_migration_v3', name) for name in (
        'simulation_runs', 'forecast_runs', 'scenario_results', 'kpi_results',
        'cost_results', 'recommendations', 'forecast_results',
        'forecast_demand_allocations', 'forecast_metrics',
        'forecast_product_models', 'mart_sales_daily_coverage',
        'mart_sales_daily_by_region_category', 'sales_mart_sources',
    )
} | {
    ('medtek_research_archive', 'documents'),
    ('medtek_research_archive', 'artifacts'),
}
CORE_COUNTS = (
    ('simulation_runs', 'simulation_runs'),
    ('forecast_runs', 'forecast_runs'),
    ('scenario_results', 'scenario_results'),
    ('kpi_results', 'kpi_results'),
    ('cost_results', 'cost_results'),
    ('recommendations', 'recommendations'),
)


def fail(message: str) -> None:
    print(f'BLOCKED: {message}', flush=True)
    raise SystemExit(2)


def main() -> None:
    if not API_PORT.isdecimal() or not 1 <= int(API_PORT) <= 65535:
        fail('MEDTEK_API_PORT must be an integer from 1 through 65535')
    if not Path(PYTHON).is_file() or not SOURCE.is_dir() or not API_SCRIPT_DIR.joinpath('medtek_postgres_test_api.py').is_file() or not CA.is_file():
        fail('verified WSL Python, source directory, API module, or CA certificate is unavailable')

    if not AUTH_ENV.is_file():
        fail('auth-dev/backend-test/.env.auth is required; create it from .env.auth.example with backend-only project settings')
    os.chdir(SOURCE)
    sys.path.insert(0, str(SOURCE))
    try:
        from dotenv import load_dotenv
        load_dotenv(AUTH_ENV, override=False)
        from api.auth import AuthSettings
        AuthSettings.from_env()
    except Exception as exc:
        fail(f'Auth configuration validation failed ({type(exc).__name__}); details suppressed')

    os.environ.update({
        'PGHOST': HOST,
        'PGPORT': PORT,
        'PGDATABASE': DATABASE,
        'PGUSER': POOLER_USER,
        'PGSSLROOTCERT': str(CA),
        'PGSSLMODE': 'verify-full',
    })
    password = getpass.getpass('PostgreSQL password for medtek_dss_readonly (hidden): ')
    if not password:
        fail('no password entered')
    os.environ['PGPASSWORD'] = password
    del password

    try:
        connection = psycopg.connect(
            host=HOST,
            port=int(PORT),
            dbname=DATABASE,
            user=POOLER_USER,
            password=os.environ['PGPASSWORD'],
            sslmode='verify-full',
            sslrootcert=str(CA),
            connect_timeout=15,
            options='-c default_transaction_read_only=on -c search_path=medtek_migration_v3',
        )
    except Exception as exc:
        import re
        sqlstate = getattr(exc, 'sqlstate', None)
        safe_message = ' '.join(str(exc).split())
        entered_secret = os.environ.get('PGPASSWORD', '')
        if entered_secret:
            safe_message = safe_message.replace(entered_secret, '[REDACTED]')
        safe_message = re.sub(r'(?i)postgres(?:ql)?://\S+', 'postgresql://[REDACTED]', safe_message)
        safe_message = re.sub(r'(?i)(password\s*=\s*)\S+', r'\1[REDACTED]', safe_message)
        lower = safe_message.lower()
        if sqlstate and str(sqlstate).startswith('28') or 'password authentication failed' in lower:
            label = 'PostgreSQL authentication'
        elif any(term in lower for term in ('certificate', 'hostname mismatch', 'does not match host')):
            label = 'TLS certificate / hostname verification'
        elif 'ssl' in lower or 'tls' in lower:
            label = 'PostgreSQL TLS negotiation'
        elif any(term in lower for term in ('timeout', 'timed out', 'could not connect', 'name or service not known', 'temporary failure in name resolution')):
            label = 'DNS / TCP / pre-auth connection'
        else:
            label = 'PostgreSQL connection setup'
        detail = safe_message[:360] if safe_message else 'no client detail available'
        fail(f'{label} failed ({type(exc).__name__}, SQLSTATE {sqlstate or "unavailable"}); sanitized_detail={detail}')

    connection.autocommit = True
    try:
        connection.execute('BEGIN TRANSACTION READ ONLY')
        identity = connection.execute('''
            SELECT current_database(), current_user, current_schema(),
                   current_setting('transaction_read_only')
        ''').fetchone()
        # Inspect the client-to-pooler connection. pg_stat_ssl describes the
        # pooler's server-side database connection and can be false even when
        # this client connection used verified TLS.
        client_tls = bool(connection.pgconn.ssl_in_use)
        print('AUTHENTICATION: PASS')
        print(f'IDENTITY: database={identity[0]} role={identity[1]} schema={identity[2]} read_only={identity[3]}')
        print(f'TLS: client_ssl_in_use={client_tls}; sslmode=verify-full; CA and hostname verification=passed by libpq')
        if identity != (DATABASE, ROLE, SCHEMAS[0], 'on') or not client_tls:
            fail('connected identity, schema, transaction mode, or TLS state does not match the approved configuration')

        role_flags = connection.execute('''
            SELECT rolcanlogin, rolinherit, rolsuper, rolcreatedb, rolcreaterole,
                   rolreplication, rolbypassrls, rolconnlimit
            FROM pg_roles WHERE rolname = current_user
        ''').fetchone()
        memberships = connection.execute('''
            SELECT parent.rolname
            FROM pg_auth_members m
            JOIN pg_roles member ON member.oid = m.member
            JOIN pg_roles parent ON parent.oid = m.roleid
            WHERE member.rolname = current_user
            ORDER BY parent.rolname
        ''').fetchall()
        print(f'ROLE_FLAGS: login={role_flags[0]} inherit={role_flags[1]} superuser={role_flags[2]} createdb={role_flags[3]} createrole={role_flags[4]} replication={role_flags[5]} bypassrls={role_flags[6]} connection_limit={role_flags[7]}')
        print(f'ROLE_MEMBERSHIPS: {len(memberships)} direct parent roles')
        if not role_flags[0] or any(role_flags[i] for i in (2, 3, 4, 5, 6)) or memberships:
            fail('role is not restricted as approved')

        db_privs = connection.execute('''
            SELECT has_database_privilege(current_user, current_database(), 'CONNECT'),
                   has_database_privilege(current_user, current_database(), 'CREATE'),
                   has_database_privilege(current_user, current_database(), 'TEMP')
        ''').fetchone()
        print(f'DATABASE_PRIVILEGES: connect={db_privs[0]} create={db_privs[1]} temporary={db_privs[2]} (PUBLIC temporary capability is accepted for local development)')
        if not db_privs[0] or db_privs[1]:
            fail('unexpected database CONNECT/CREATE privilege state')

        public_db_privs = connection.execute('''
            SELECT
              COALESCE(bool_or(a.privilege_type = 'CONNECT'), false),
              COALESCE(bool_or(a.privilege_type = 'CREATE'), false),
              COALESCE(bool_or(a.privilege_type = 'TEMPORARY'), false)
            FROM pg_database d
            CROSS JOIN LATERAL aclexplode(
              COALESCE(d.datacl, acldefault('d', d.datdba))
            ) a
            WHERE d.datname = current_database() AND a.grantee = 0
        ''').fetchone()
        print(f'PUBLIC_DATABASE_PRIVILEGES: connect={public_db_privs[0]} create={public_db_privs[1]} temporary={public_db_privs[2]}')

        schema_rows = connection.execute('''
            SELECT nspname, has_schema_privilege(current_user, oid, 'USAGE'),
                   has_schema_privilege(current_user, oid, 'CREATE')
            FROM pg_namespace WHERE nspname = ANY(%s) ORDER BY nspname
        ''', (list(SCHEMAS),)).fetchall()
        print('SCHEMA_PRIVILEGES: ' + ', '.join(f'{name}(usage={usage},create={create})' for name, usage, create in schema_rows))
        if len(schema_rows) != 2 or any(not row[1] or row[2] for row in schema_rows):
            fail('schema USAGE/CREATE privileges do not match approved scope')

        accessible = connection.execute('''
            SELECT n.nspname, c.relname,
                   has_table_privilege(current_user, c.oid, 'INSERT'),
                   has_table_privilege(current_user, c.oid, 'UPDATE'),
                   has_table_privilege(current_user, c.oid, 'DELETE'),
                   has_table_privilege(current_user, c.oid, 'TRUNCATE'),
                   has_any_column_privilege(current_user, c.oid, 'INSERT'),
                   has_any_column_privilege(current_user, c.oid, 'UPDATE')
            FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname NOT IN ('pg_catalog', 'information_schema')
              AND n.nspname NOT LIKE 'pg_toast%'
              AND c.relkind IN ('r','p','v','m','f')
              AND has_schema_privilege(current_user, n.oid, 'USAGE')
              AND has_table_privilege(current_user, c.oid, 'SELECT')
            ORDER BY n.nspname, c.relname
        ''').fetchall()
        acl_without_schema_usage = connection.execute('''
            SELECT n.nspname, c.relname
            FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname NOT IN ('pg_catalog', 'information_schema')
              AND n.nspname NOT LIKE 'pg_toast%'
              AND c.relkind IN ('r','p','v','m','f')
              AND has_table_privilege(current_user, c.oid, 'SELECT')
              AND NOT has_schema_privilege(current_user, n.oid, 'USAGE')
            ORDER BY n.nspname, c.relname
        ''').fetchall()
        got = {(row[0], row[1]) for row in accessible}
        extras = sorted(got - EXPECTED_RELATIONS)
        missing = sorted(EXPECTED_RELATIONS - got)
        writes = [row[:2] for row in accessible if any(row[2:])]
        print(f'EFFECTIVE_SELECT_SCOPE: {len(got)} relations; expected={len(EXPECTED_RELATIONS)}; extra={len(extras)}; missing={len(missing)}')
        if acl_without_schema_usage:
            print('SELECT_ACL_NOT_REACHABLE_WITHOUT_SCHEMA_USAGE: ' + ', '.join(f'{schema}.{relation}' for schema, relation in acl_without_schema_usage))
        if extras:
            print('UNEXPECTED_SELECT_RELATIONS: ' + ', '.join(f'{schema}.{relation}' for schema, relation in extras))
            extension_names = [relation for schema, relation in extras if schema == 'extensions']
            if extension_names:
                ext_schema_acl = connection.execute('''
                    SELECT CASE WHEN a.grantee = 0 THEN 'PUBLIC' ELSE COALESCE(g.rolname, a.grantee::text) END,
                           a.privilege_type, a.is_grantable
                    FROM pg_namespace n
                    CROSS JOIN LATERAL aclexplode(COALESCE(n.nspacl, acldefault('n', n.nspowner))) a
                    LEFT JOIN pg_roles g ON g.oid = a.grantee
                    WHERE n.nspname = 'extensions'
                    ORDER BY 1, 2
                ''').fetchall()
                ext_relation_acl = connection.execute('''
                    SELECT c.relname, pg_get_userbyid(c.relowner),
                           CASE WHEN a.grantee = 0 THEN 'PUBLIC' ELSE COALESCE(g.rolname, a.grantee::text) END,
                           a.privilege_type, a.is_grantable
                    FROM pg_class c
                    JOIN pg_namespace n ON n.oid = c.relnamespace
                    CROSS JOIN LATERAL aclexplode(COALESCE(c.relacl, acldefault('r', c.relowner))) a
                    LEFT JOIN pg_roles g ON g.oid = a.grantee
                    WHERE n.nspname = 'extensions' AND c.relname = ANY(%s)
                    ORDER BY c.relname, 2, 3, 4
                ''', (extension_names,)).fetchall()
                print('EXTENSIONS_SCHEMA_ACL: ' + repr(ext_schema_acl))
                print('UNEXPECTED_RELATION_ACL: ' + repr(ext_relation_acl))
        if missing:
            print('MISSING_SELECT_RELATIONS: ' + ', '.join(f'{schema}.{relation}' for schema, relation in missing))
        print(f'EFFECTIVE_TABLE_WRITES: {len(writes)} relations with INSERT/UPDATE/DELETE/TRUNCATE or column-write rights')
        if extras or missing or writes:
            fail('effective relation privileges exceed or do not satisfy the approved allowlist')

        rls = connection.execute('''
            SELECT n.nspname, c.relname, c.relrowsecurity, c.relforcerowsecurity
            FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE (n.nspname, c.relname) IN (
                ('medtek_migration_v3','simulation_runs'),
                ('medtek_migration_v3','forecast_runs'),
                ('medtek_migration_v3','scenario_results'),
                ('medtek_migration_v3','kpi_results'),
                ('medtek_migration_v3','cost_results'),
                ('medtek_migration_v3','recommendations'),
                ('medtek_migration_v3','forecast_results'),
                ('medtek_migration_v3','forecast_demand_allocations'),
                ('medtek_migration_v3','forecast_metrics'),
                ('medtek_migration_v3','forecast_product_models'),
                ('medtek_migration_v3','mart_sales_daily_coverage'),
                ('medtek_migration_v3','mart_sales_daily_by_region_category'),
                ('medtek_migration_v3','sales_mart_sources'),
                ('medtek_research_archive','documents'),
                ('medtek_research_archive','artifacts')
            ) ORDER BY n.nspname,c.relname
        ''').fetchall()
        policy_count = connection.execute('''
            SELECT count(*) FROM pg_policies
            WHERE schemaname = ANY(%s) AND 'medtek_dss_readonly' = ANY(roles)
              AND cmd = 'SELECT'
        ''', (list(SCHEMAS),)).fetchone()[0]
        rls_off = [(r[0], r[1]) for r in rls if not r[2]]
        print(f'RLS: {sum(bool(r[2]) for r in rls)}/{len(rls)} scoped relations have RLS enabled; {policy_count} SELECT policies target the role')
        if rls_off or policy_count != 15:
            fail('RLS is disabled on a scoped relation or expected role-only SELECT policy count is missing')

        lo_public = connection.execute('''
            SELECT p.oid::regprocedure::text,
                   EXISTS (
                SELECT 1 FROM aclexplode(COALESCE(p.proacl, acldefault('f', p.proowner))) a
                WHERE a.grantee = 0 AND a.privilege_type = 'EXECUTE'
                   ),
                   has_function_privilege(current_user, p.oid, 'EXECUTE')
            FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
            WHERE n.nspname='pg_catalog' AND left(p.proname, 3) = 'lo_'
              AND p.prokind IN ('f', 'p')
            ORDER BY p.oid::regprocedure::text
        ''').fetchall()
        print('LARGE_OBJECT_ROUTINE_PRIVILEGES: ' + ', '.join(
            f'{signature}(public_execute={public_exec}, effective_execute={effective_exec})'
            for signature, public_exec, effective_exec in lo_public
        ))

        row_counts = []
        for label, rel in CORE_COUNTS:
            count = connection.execute(f'SELECT count(*) FROM medtek_migration_v3.{rel}').fetchone()[0]
            row_counts.append((label, count))
        print('APPROVED_RESEARCH_ROW_VISIBILITY: ' + ', '.join(f'{name}={count}' for name, count in row_counts))
        if any(count < 1 for _, count in row_counts):
            fail('one or more saved simulation relations returned no approved rows')

        weighted = connection.execute("SELECT to_regclass('medtek_migration_v3.weighted_evaluations')").fetchone()[0]
        weighted_exists = weighted is not None
        weighted_select = bool(connection.execute("SELECT has_table_privilege(current_user, %s, 'SELECT')", (weighted,)).fetchone()[0]) if weighted_exists else None
        print(f'SAVED_WEIGHTED_EVALUATION_TABLE_PRESENT: {weighted_exists}; effective_SELECT={weighted_select}')
        if weighted_exists and not weighted_select:
            print('NOTE: evaluation/recommendation routes may need a separate grant review; this script will not change permissions.')
        connection.rollback()
    except SystemExit:
        connection.rollback()
        connection.close()
        raise
    except Exception as exc:
        sqlstate = getattr(exc, 'sqlstate', None)
        connection.rollback()
        connection.close()
        fail(f'read-only catalog/row verification failed ({type(exc).__name__}, SQLSTATE {sqlstate or "unavailable"}); details suppressed')
    connection.close()
    print('DATABASE_PREFLIGHT: PASS; transaction rolled back; no writes were issued', flush=True)

    argv = [PYTHON, '-m', 'uvicorn', 'medtek_authenticated_postgres_api:create_app',
            '--factory', '--app-dir', str(API_SCRIPT_DIR),
            '--host', API_HOST, '--port', API_PORT, '--no-access-log']
    print(f'STARTING_BACKEND: {API_HOST}:{API_PORT}; PGPASSWORD remains process-local and is not printed', flush=True)
    os.execvpe(PYTHON, argv, os.environ)


if __name__ == '__main__':
    main()
