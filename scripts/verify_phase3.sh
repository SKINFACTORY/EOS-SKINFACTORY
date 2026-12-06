#!/bin/sh
# Verificación de la Fase 3 (apps generadas).
#
#   scripts/verify_phase3.sh          comprobaciones estáticas (sin Docker en marcha)
#   EOS_VERIFY_LIVE=1 EOS_APPROVAL_TOKEN=... scripts/verify_phase3.sh
#                                     además, flujo real contra un stack con
#                                     `docker compose --profile apps up -d` con
#                                     EOS_DEPLOYER_URL=http://eos-deployer:8002
#
# La parte en vivo despliega apps de prueba (verify-<pid>) y NO las borra: no hay
# endpoint de borrado todavía; los volúmenes de datos tampoco se eliminan nunca.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
BASE=${EOS_BASE_URL:-http://127.0.0.1:8080}
DOMAIN=${EOS_APPS_DOMAIN:-apps.local}

fail() { echo "FALLO: $*" >&2; exit 1; }
ok() { echo "ok: $*"; }
json() { python3 -c "import json,sys; print(json.load(sys.stdin)$1)"; }

# --- Estático -----------------------------------------------------------------
cd "$ROOT"
export REDIS_PASSWORD=${REDIS_PASSWORD:-verify} POSTGRES_PASSWORD=${POSTGRES_PASSWORD:-verify}
export EOS_APP_PASSWORD=${EOS_APP_PASSWORD:-verify} EOS_APPROVAL_TOKEN=${EOS_APPROVAL_TOKEN:-verify}
docker compose --profile apps config --quiet || fail "docker compose config"
ok "compose válido (perfil apps incluido)"
python3 -m unittest discover -s tests -p 'test_*.py' >/dev/null 2>&1 || fail "tests de compose"
ok "tests de compose"
docker compose --profile apps config --format json | python3 -c "
import json, sys
services = json.load(sys.stdin)['services']
bad = [n for n in ('eos-deployer', 'eos-deployer-init', 'eos-core', 'traefik')
       if 'docker.sock' in json.dumps(services[n])]
sys.exit(1 if bad else 0)" || fail "un servicio de Fase 3 monta docker.sock"
ok "eos-deployer, eos-core y traefik no montan docker.sock"

if [ "${EOS_VERIFY_LIVE:-0}" != "1" ]; then
  echo "Parte en vivo omitida (EOS_VERIFY_LIVE=1 para ejecutarla)."
  exit 0
fi

# --- En vivo ------------------------------------------------------------------
[ -n "${EOS_APPROVAL_TOKEN:-}" ] || fail "EOS_APPROVAL_TOKEN es necesario"
SLUG="verify-$$"
HOST="$SLUG.$DOMAIN"
COOKIES=$(mktemp)
trap 'rm -f "$COOKIES"' EXIT

api() { curl -fsS -H "Content-Type: application/json" "$@"; }
approve_header="X-EOS-Approval-Token: $EOS_APPROVAL_TOKEN"

wait_status() { # id estado
  i=0
  while [ $i -lt 150 ]; do
    s=$(api "$BASE/api/apps/releases/$1" | json "['status']")
    [ "$s" = "$2" ] && return 0
    [ "$s" = "FAILED" ] && fail "release $1 falló: $(api "$BASE/api/apps/releases/$1" | json "['error_code']")"
    i=$((i + 1)); sleep 2
  done
  fail "release $1 no llegó a $2"
}

deploy_release() { # devuelve el id
  rel=$(api -d "{\"template\":\"web-login\",\"slug\":\"$SLUG\",\"params\":{\"cookie_secure\":\"false\"}}" "$BASE/api/apps")
  id=$(echo "$rel" | json "['id']"); hash=$(echo "$rel" | json "['manifest_hash']")
  api -H "$approve_header" -d "{\"manifest_hash\":\"$hash\"}" "$BASE/api/apps/releases/$id/approve" >/dev/null
  wait_status "$id" LIVE
  echo "$id"
}

app() { curl -fsS -H "Host: $HOST" "$@"; }

R1=$(deploy_release); ok "release 1 en línea ($SLUG)"
# Traefik recarga las rutas de forma asíncrona: /api/me sin sesión da 401 en la app
# (y 404 en el panel mientras la ruta aún no está cargada).
i=0
until [ "$(app -o /dev/null -w '%{http_code}' "$BASE/api/me" || true)" = 401 ]; do
  i=$((i + 1)); [ $i -lt 30 ] || fail "Traefik no enruta el host $HOST a la app"
  sleep 1
done
ok "la app responde por Traefik (host $HOST)"
app -H "Content-Type: application/json" -d '{"username":"verify","password":"clave-de-verificacion-1"}' "$BASE/api/register" >/dev/null || fail "registro"
app -c "$COOKIES" -H "Content-Type: application/json" -d '{"username":"verify","password":"clave-de-verificacion-1"}' "$BASE/api/login" >/dev/null || fail "login"
app -b "$COOKIES" "$BASE/api/me" >/dev/null || fail "sesión"
ok "registro, login y sesión"

C1="eos-app-$SLUG-v1"
if docker inspect "$C1" >/dev/null 2>&1; then
  hardening=$(docker inspect "$C1" --format '{{.Config.User}} {{.HostConfig.ReadonlyRootfs}} {{.HostConfig.Privileged}} {{json .HostConfig.CapDrop}} {{len .HostConfig.PortBindings}}')
  [ "$hardening" = '10001 true false ["ALL"] 0' ] || fail "endurecimiento del contenedor $C1: $hardening"
  ok "contenedor: usuario 10001, raíz de solo lectura, sin privilegios, cap_drop ALL, sin puertos publicados"
fi

R2=$(deploy_release); ok "release 2 en línea; la 1 queda reemplazada"
[ "$(api "$BASE/api/apps/releases/$R1" | json "['status']")" = SUPERSEDED ] || fail "la release 1 debería estar SUPERSEDED"
app -c "$COOKIES" -H "Content-Type: application/json" -d '{"username":"verify","password":"clave-de-verificacion-1"}' "$BASE/api/login" >/dev/null || fail "los datos no persistieron al redesplegar"
ok "los datos persisten tras redesplegar"

api -X POST -H "$approve_header" "$BASE/api/apps/$SLUG/rollback" >/dev/null
wait_status "$R1" LIVE
sleep 3  # Traefik recarga la ruta de forma asíncrona
app -c "$COOKIES" -H "Content-Type: application/json" -d '{"username":"verify","password":"clave-de-verificacion-1"}' "$BASE/api/login" >/dev/null || fail "login tras rollback"
[ "$(api "$BASE/api/apps/releases/$R2" | json "['status']")" = ROLLED_BACK ] || fail "la release 2 debería estar ROLLED_BACK"
ok "rollback devuelve la release 1 sin perder datos"

api -X POST -H "$approve_header" "$BASE/api/apps/$SLUG/retire" >/dev/null || fail "retirada de la app"
[ "$(api "$BASE/api/apps/releases/$R1" | json "['status']")" = RETIRED ] || fail "la release 1 debería estar RETIRED"
docker inspect "$C1" >/dev/null 2>&1 && fail "el contenedor $C1 sigue existiendo tras retirar la app"
docker volume inspect "eos-app-$SLUG-data" >/dev/null 2>&1 || fail "el volumen de datos de la app debe conservarse"
[ "$(app -o /dev/null -w '%{http_code}' "$BASE/api/me" || true)" != 200 ] || fail "la app retirada sigue respondiendo"
ok "retirar la app quita contenedor y ruta y conserva el volumen de datos"

if [ "${EOS_VERIFY_DB:-0}" = "1" ]; then
  # PostgreSQL por app: rol y base propios; los datos sobreviven a retirar la app.
  SLUG="vdb-$$"; HOST="$SLUG.$DOMAIN"
  rel=$(api -d "{\"template\":\"web-login\",\"slug\":\"$SLUG\",\"database\":\"postgres\",\"params\":{\"cookie_secure\":\"false\"}}" "$BASE/api/apps")
  id=$(echo "$rel" | json "['id']"); hash=$(echo "$rel" | json "['manifest_hash']")
  api -H "$approve_header" -d "{\"manifest_hash\":\"$hash\"}" "$BASE/api/apps/releases/$id/approve" >/dev/null
  wait_status "$id" LIVE
  i=0
  until [ "$(app -o /dev/null -w '%{http_code}' "$BASE/api/me" || true)" = 401 ]; do
    i=$((i + 1)); [ $i -lt 30 ] || fail "Traefik no enruta el host $HOST a la app con base de datos"
    sleep 1
  done
  app -H "Content-Type: application/json" -d '{"username":"verify","password":"clave-de-verificacion-1"}' "$BASE/api/register" >/dev/null || fail "registro con PostgreSQL"
  app -c "$COOKIES" -H "Content-Type: application/json" -d '{"username":"verify","password":"clave-de-verificacion-1"}' "$BASE/api/login" >/dev/null || fail "login con PostgreSQL"
  ok "app con PostgreSQL propio: registro y login"
  if docker inspect "eos-app-$SLUG-v1" >/dev/null 2>&1; then
    docker inspect "eos-app-$SLUG-v1" --format '{{json .Config.Env}}' | grep -q "DATABASE_URL=postgresql://app_vdb_" || fail "la app no recibió su DATABASE_URL"
    api "$BASE/api/apps/releases/$id" | grep -q "postgresql://" && fail "DATABASE_URL no debe aparecer en la API de EOS"
    ok "DATABASE_URL solo en el entorno del contenedor, no en el manifiesto"
  fi
  api -X POST -H "$approve_header" "$BASE/api/apps/$SLUG/retire" >/dev/null || fail "retirada de la app con base"
  ok "app con base retirada (la base se conserva)"
fi

if [ "${EOS_VERIFY_SKIP_RAM:-0}" = "1" ]; then
  echo "Comprobación de RAM omitida (EOS_VERIFY_SKIP_RAM=1; requiere Ollama)."
else
  sh "$ROOT/scripts/verify_phase2.sh" || fail "presupuesto de RAM del plano de control"
  ok "plano de control por debajo de 3 GB con eos-deployer"
fi
echo "Fase 3: verificación en vivo completada."
