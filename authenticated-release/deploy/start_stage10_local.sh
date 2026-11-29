#!/usr/bin/env bash
set -euo pipefail
set +x

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
API_IMAGE="localhost/medtek-api:stage10-final-20261129"
WEB_IMAGE="localhost/medtek-web:stage10-final-20261129"
NETWORK="medtek-stage10-final-net"
API="medtek-stage10-api-20261129"
WEB="medtek-stage10-web-20261129"
PG_SECRET="medtek-stage9-fix-pgpassword"
CA_SECRET="medtek-stage9-fix-supabase-ca"
ADVISORY="42119bf1f4b27355067f3173298b8949b17facc1843b07e3ab1f52ec01bc26b9"
FORECAST="985d1acaa5c0bea581ef19599bd89ef548946f017781613581b8255f0103c8d9"
REVISED="13361abe83cb8980b189097cbe09439d08603fad1b22fdd07772c8f09043b738"
CA_PATH="${PGSSLROOTCERT:-${HOME}/.config/medtek/supabase-ca.crt}"

cd "$ROOT"
for path in backend-test/.env.auth "$CA_PATH" \
  "archive-cache/sha256/$ADVISORY" \
  backend-test/.private/experiment-package/inputs/SCENARIO_A_FORECAST.csv \
  backend-test/data/scenarios/revised_sales/Sales_SKU_Week_Scenarios.csv; do
  test -r "$path" || { printf 'BLOCKED: required local configuration or private mount is unavailable\n'; exit 2; }
done

python3 - <<'PY'
from pathlib import Path
required = {"SUPABASE_URL", "SUPABASE_PUBLISHABLE_KEY", "MEDTEK_AUTH_APPROVED_USER_IDS"}
values = {}
for line in Path("backend-test/.env.auth").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
    key, value = line.split("=", 1)
    values[key.strip()] = value.strip().strip("\"'")
missing = sorted(k for k in required if not values.get(k))
if missing:
    print("BLOCKED: local Auth configuration is incomplete (required values missing)")
    raise SystemExit(2)
if values.get("MEDTEK_AUTH_COOKIE_SECURE", "true").lower() != "true":
    print("BLOCKED: secure Auth cookies are required for this container acceptance")
    raise SystemExit(2)
PY

test "$(sha256sum "archive-cache/sha256/$ADVISORY" | cut -d' ' -f1)" = "$ADVISORY"
test "$(sha256sum backend-test/.private/experiment-package/inputs/SCENARIO_A_FORECAST.csv | cut -d' ' -f1)" = "$FORECAST"
test "$(sha256sum backend-test/data/scenarios/revised_sales/Sales_SKU_Week_Scenarios.csv | cut -d' ' -f1)" = "$REVISED"

for image in "$API_IMAGE" "$WEB_IMAGE"; do
  podman image exists "$image" || { printf 'BLOCKED: expected Stage 10 image is unavailable\n'; exit 2; }
done

network_present=false; api_present=false; web_present=false
podman network exists "$NETWORK" && network_present=true
podman container exists "$API" && api_present=true
podman container exists "$WEB" && web_present=true
if [[ "$network_present" == true || "$api_present" == true || "$web_present" == true ]]; then
  if [[ "$network_present" != true || "$api_present" != true || "$web_present" != true ]]; then
    printf 'BLOCKED: partial Stage 10 resources exist; inspect them before proceeding (no changes made)\n'
    exit 2
  fi
  expected_api_id=$(podman image inspect "$API_IMAGE" --format '{{.Id}}')
  expected_web_id=$(podman image inspect "$WEB_IMAGE" --format '{{.Id}}')
  api_state=$(podman inspect "$API" --format '{{.State.Status}}|{{.State.Health.Status}}|{{.Image}}|{{.Config.User}}|{{.HostConfig.ReadonlyRootfs}}|{{.HostConfig.PidsLimit}}|{{.HostConfig.Memory}}|{{.HostConfig.NanoCpus}}')
  web_state=$(podman inspect "$WEB" --format '{{.State.Status}}|{{.State.Health.Status}}|{{.Image}}|{{.Config.User}}|{{.HostConfig.ReadonlyRootfs}}|{{.HostConfig.PidsLimit}}|{{.HostConfig.Memory}}|{{.HostConfig.NanoCpus}}')
  api_expected="running|healthy|${expected_api_id}|10001:10001|true|128|3221225472|2000000000"
  web_expected="running|healthy|${expected_web_id}|101:101|true|64|536870912|1000000000"
  web_ports=$(podman inspect "$WEB" --format '{{(index (index .HostConfig.PortBindings "8080/tcp") 0).HostIP}}|{{(index (index .HostConfig.PortBindings "8080/tcp") 0).HostPort}}')
  api_env_ok=$(podman inspect "$API" --format '{{json .Config.Env}}' | python3 -c 'import json,sys; e=set(json.load(sys.stdin)); need={"PGHOST=aws-0-ap-northeast-1.pooler.supabase.com","PGPORT=5432","PGDATABASE=postgres","PGUSER=medtek_dss_readonly.dsyzmijfbjhuwcpqomho","PGPASSWORD_FILE=/run/secrets/pgpassword","PGSSLMODE=verify-full","PGSSLROOTCERT=/run/secrets/supabase-ca.crt","MEDTEK_API_HOST=0.0.0.0","MEDTEK_API_PORT=8000","SUPABASE_PROJECT_REF=dsyzmijfbjhuwcpqomho","MEDTEK_AUTH_ALLOWED_ORIGINS=http://127.0.0.1:18082,http://localhost:18082","MEDTEK_AUTH_RECOVERY_REDIRECT_URL=http://127.0.0.1:18082/","MEDTEK_AUTH_COOKIE_SECURE=true"}; raise SystemExit(0 if need <= e else 1)' && printf yes || printf no)
  api_network=$(podman inspect "$API" --format "{{if index .NetworkSettings.Networks \"$NETWORK\"}}present{{end}}")
  web_network=$(podman inspect "$WEB" --format "{{if index .NetworkSettings.Networks \"$NETWORK\"}}present{{end}}")
  api_security=$(podman inspect "$API" --format '{{json .HostConfig.SecurityOpt}}|{{json .HostConfig.CapDrop}}')
  web_security=$(podman inspect "$WEB" --format '{{json .HostConfig.SecurityOpt}}|{{json .HostConfig.CapDrop}}')
  security_ok=$(printf '%s\n%s\n' "$api_security" "$web_security" | python3 -c 'import json,sys; rows=[line.strip().split("|",1) for line in sys.stdin if line.strip()]; required={"CAP_CHOWN","CAP_DAC_OVERRIDE","CAP_FOWNER","CAP_FSETID","CAP_KILL","CAP_NET_BIND_SERVICE","CAP_SETFCAP","CAP_SETGID","CAP_SETPCAP","CAP_SETUID","CAP_SYS_CHROOT"}; ok=len(rows)==2 and all("no-new-privileges" in json.loads(opts) and required.issubset(set(json.loads(caps))) for opts,caps in rows); raise SystemExit(0 if ok else 1)' && printf yes || printf no)
  api_secret_modes=$(podman exec "$API" python3 -c 'import os,stat; from pathlib import Path; p=Path("/run/secrets/pgpassword"); c=Path("/run/secrets/supabase-ca.crt"); ok="PGPASSWORD" not in os.environ and os.environ.get("PGPASSWORD_FILE")==str(p) and os.environ.get("PGSSLMODE")=="verify-full" and os.environ.get("PGSSLROOTCERT")==str(c) and p.is_file() and c.is_file() and stat.S_IMODE(p.stat().st_mode)==0o400 and stat.S_IMODE(c.stat().st_mode)==0o400; raise SystemExit(0 if ok else 1)' >/dev/null 2>&1 && printf yes || printf no)
  api_alias=$(podman inspect "$API" --format "{{range (index .NetworkSettings.Networks \"$NETWORK\").Aliases}}{{println .}}{{end}}" | grep -Fx 'medtek-api' || true)
  mounts_ok=$(podman inspect "$API" --format '{{json .Mounts}}' | python3 -c 'import json,sys; m=json.load(sys.stdin); need={"/app/archive-cache/sha256/'"$ADVISORY"'","/app/backend-test/.private/experiment-package/inputs/SCENARIO_A_FORECAST.csv","/app/backend-test/data/scenarios/revised_sales/Sales_SKU_Week_Scenarios.csv"}; raise SystemExit(0 if all(any(x.get("Destination")==d and x.get("RW") is False for x in m) for d in need) else 1)' && printf yes || printf no)
  proxy_ready=no
  curl --fail --silent --show-error --max-time 10 http://127.0.0.1:18082/api/readyz >/dev/null 2>&1 && proxy_ready=yes
  if [[ "$api_state" == "$api_expected" && "$web_state" == "$web_expected" \
    && "$web_ports" == '127.0.0.1|18082' && "$api_network" == present \
    && "$web_network" == present && "$api_alias" == medtek-api \
    && "$api_env_ok" == yes && "$mounts_ok" == yes \
    && "$security_ok" == yes && "$api_secret_modes" == yes \
    && "$proxy_ready" == yes ]]; then
    printf 'EXISTING_STACK_REUSED: Stage 10 API and web match pinned images, health, loopback binding, isolation, secret modes, and read-only evidence mounts\n'
    exit 0
  fi
  printf 'BLOCKED: existing Stage 10 resources do not match this release definition; nothing was changed\n'
  exit 2
fi
podman secret inspect "$PG_SECRET" >/dev/null 2>&1 || { printf 'BLOCKED: existing database-password secret is unavailable\n'; exit 2; }
podman secret inspect "$CA_SECRET" >/dev/null 2>&1 || { printf 'BLOCKED: existing Supabase CA secret is unavailable\n'; exit 2; }

# Leave three connection slots available for this API's pool. The restricted
# Supabase login has five total connections; do not silently start another pool
# if other local services already consume more than two.
active_pg_sockets=$(ss -Htn state established '( dport = :5432 )' | wc -l)
if [[ ! "$active_pg_sockets" =~ ^[0-9]+$ ]] || (( active_pg_sockets > 2 )); then
  printf 'BLOCKED: other PostgreSQL clients already use the restricted role connection budget; stop one authorized local API before starting this stack\n'
  exit 2
fi

podman network create "$NETWORK" >/dev/null
podman run -d \
  --name "$API" --network "$NETWORK" --network-alias medtek-api \
  --env-file backend-test/.env.auth \
  --env MEDTEK_API_HOST=0.0.0.0 --env MEDTEK_API_PORT=8000 \
  --env SUPABASE_PROJECT_REF=dsyzmijfbjhuwcpqomho \
  --env PGHOST=aws-0-ap-northeast-1.pooler.supabase.com \
  --env PGPORT=5432 --env PGDATABASE=postgres \
  --env PGUSER=medtek_dss_readonly.dsyzmijfbjhuwcpqomho \
  --env PGPASSWORD_FILE=/run/secrets/pgpassword \
  --env PGSSLMODE=verify-full --env PGSSLROOTCERT=/run/secrets/supabase-ca.crt \
  --env MEDTEK_AUTH_ALLOWED_ORIGINS=http://127.0.0.1:18082,http://localhost:18082 \
  --env MEDTEK_AUTH_RECOVERY_REDIRECT_URL=http://127.0.0.1:18082/ \
  --env MEDTEK_AUTH_COOKIE_SECURE=true \
  --secret "$PG_SECRET,type=mount,target=pgpassword,uid=10001,gid=10001,mode=0400" \
  --secret "$CA_SECRET,type=mount,target=supabase-ca.crt,uid=10001,gid=10001,mode=0400" \
  --volume "$ROOT/archive-cache/sha256/$ADVISORY:/app/archive-cache/sha256/$ADVISORY:ro" \
  --volume "$ROOT/backend-test/.private/experiment-package/inputs/SCENARIO_A_FORECAST.csv:/app/backend-test/.private/experiment-package/inputs/SCENARIO_A_FORECAST.csv:ro" \
  --volume "$ROOT/backend-test/data/scenarios/revised_sales/Sales_SKU_Week_Scenarios.csv:/app/backend-test/data/scenarios/revised_sales/Sales_SKU_Week_Scenarios.csv:ro" \
  --read-only --cap-drop=ALL --security-opt=no-new-privileges \
  --pids-limit=128 --memory=3g --cpus=2 \
  --tmpfs /tmp:rw,noexec,nosuid,size=64m \
  "$API_IMAGE" >/dev/null

podman run -d \
  --name "$WEB" --network "$NETWORK" \
  --publish 127.0.0.1:18082:8080 \
  --health-cmd 'wget --quiet --tries=1 --spider http://127.0.0.1:8080/' \
  --health-interval=30s --health-timeout=3s --health-start-period=10s --health-retries=3 \
  --read-only --cap-drop=ALL --security-opt=no-new-privileges \
  --pids-limit=64 --memory=512m --cpus=1 \
  --tmpfs /tmp:rw,noexec,nosuid,size=16m \
  --tmpfs /var/cache/nginx:rw,noexec,nosuid,size=32m \
  "$WEB_IMAGE" >/dev/null

printf 'CONTAINERS_STARTED: api=private; web=127.0.0.1:18082; evidence-and-ca=read-only; secrets=Podman-managed\n'
