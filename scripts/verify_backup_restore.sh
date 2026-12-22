#!/bin/sh
# Verificación de restauración de un backup de Postgres (Fase 7).
#
#   scripts/verify_backup_restore.sh <dump> [tabla[:filas_minimas]] ...
#
# Restaura <dump> (formato custom de pg_dump -Fc, o SQL plano) en un Postgres
# temporal y aislado (contenedor efímero en un puerto local aleatorio) y
# comprueba que las tablas pedidas existen y tienen al menos las filas indicadas.
#
# Nunca se conecta a la base de producción: solo habla con el contenedor
# temporal, que se elimina al terminar aunque falle la comprobación.
#
# Ejemplo:
#   scripts/verify_backup_restore.sh backups/eos.dump app_releases:0 users:1
set -eu

IMAGE=${EOS_RESTORE_POSTGRES_IMAGE:-pgvector/pgvector:pg16}
# Base donde se comprueban las tablas: la que crea el dump (por defecto "eos").
CHECK_DB=${EOS_RESTORE_CHECK_DB:-eos}
DUMP=${1:-}
[ -n "$DUMP" ] || { echo "uso: $0 <dump> [tabla[:filas_minimas]] ..." >&2; exit 2; }
[ -f "$DUMP" ] || { echo "FALLO: no existe el dump: $DUMP" >&2; exit 2; }
shift

DUMP_ABS=$(CDPATH= cd -- "$(dirname -- "$DUMP")" && pwd)/$(basename -- "$DUMP")
NAME="eos-restore-verify-$$"
PASSWORD="verify-$$"

cleanup() { docker rm -f "$NAME" >/dev/null 2>&1 || true; }
trap cleanup EXIT INT TERM

fail() { echo "FALLO: $*" >&2; exit 1; }
ok() { echo "ok: $*"; }

# 1. Contenedor temporal, sin volúmenes ni puertos expuestos al exterior.
docker run -d --rm --name "$NAME" \
  -e POSTGRES_PASSWORD="$PASSWORD" -e POSTGRES_DB=restore_check \
  -v "$DUMP_ABS:/backup/dump:ro" \
  "$IMAGE" >/dev/null || fail "no se pudo arrancar el Postgres temporal"

# 2. Esperar a que acepte conexiones (máximo ~60 s).
i=0
until docker exec "$NAME" pg_isready -U postgres -d restore_check >/dev/null 2>&1; do
  i=$((i + 1)); [ "$i" -le 30 ] || fail "Postgres temporal no arrancó"
  sleep 2
done
ok "Postgres temporal listo"

# 3. Restaurar: formato custom (pg_restore) o SQL plano (psql).
if docker exec -e PGPASSWORD="$PASSWORD" "$NAME" pg_restore --list /backup/dump >/dev/null 2>&1; then
  docker exec -e PGPASSWORD="$PASSWORD" "$NAME" \
    pg_restore -U postgres -C -d postgres --no-owner --exit-on-error /backup/dump \
    || fail "pg_restore devolvió error"
  ok "restaurado con pg_restore"
else
  docker exec -e PGPASSWORD="$PASSWORD" "$NAME" \
    psql -U postgres -d restore_check -v ON_ERROR_STOP=1 -q -f /backup/dump \
    || fail "psql devolvió error"
  ok "restaurado con psql"
fi

# 4. Comprobar tablas y filas mínimas pedidas.
for spec in "$@"; do
  table=${spec%%:*}
  min=0
  case "$spec" in *:*) min=${spec#*:} ;; esac
  case "$table" in *[!A-Za-z0-9_]*|"") fail "nombre de tabla no válido: $table" ;; esac
  case "$min" in *[!0-9]*|"") fail "filas mínimas no válidas en: $spec" ;; esac

  exists=$(docker exec -e PGPASSWORD="$PASSWORD" "$NAME" \
    psql -U postgres -d "$CHECK_DB" -tAc "SELECT to_regclass('public.$table') IS NOT NULL" ) \
    || fail "no se pudo consultar la tabla $table"
  [ "$exists" = "t" ] || fail "falta la tabla $table"

  rows=$(docker exec -e PGPASSWORD="$PASSWORD" "$NAME" \
    psql -U postgres -d "$CHECK_DB" -tAc "SELECT count(*) FROM public.$table") \
    || fail "no se pudo contar filas de $table"
  [ "$rows" -ge "$min" ] || fail "$table tiene $rows filas, se esperaban al menos $min"
  ok "$table: $rows filas (mínimo $min)"
done

echo "VERIFICACIÓN CORRECTA: el backup se restaura y tiene el contenido esperado"
