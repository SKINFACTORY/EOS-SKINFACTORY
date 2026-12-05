# Fase 2: EOS Core, aprobación, worker y auditoría

## Alcance implementado

`eos-core` recibe una intención en lenguaje natural, pide a LiteLLM un plan
restringido a la allowlist y clasifica el riesgo a partir del comando validado,
no de una etiqueta del modelo. `READ` seguro se encola directamente; `WRITE`
queda en `PENDING_APPROVAL` hasta una aprobación humana autenticada. El worker
consume solo el identificador de la acción desde ARQ, recupera sus argumentos
de PostgreSQL y delega la ejecución al broker/sandbox existente. El revisor
recibe únicamente metadatos de salida (código, bytes y hash), nunca el contenido
leído. El resultado del job no se guarda en Redis ni se escribe en logs.

La allowlist actual solo permite leer archivos, crear archivos vacíos y crear
directorios dentro del workspace. `DESTRUCTIVE` y `PRIVILEGED` se clasifican,
se registran como `REJECTED` y no se encolan. La aprobación no habilita por sí
sola comandos de esas clases: no existen validadores de seguridad específicos
para ellas en esta fase. El sandbox conserva imagen y argv fijos, sin shell,
sin red, usuario no-root, raíz de solo lectura y límites de memoria/CPU/PIDs.

PostgreSQL 16 instala la extensión `vector`. `semantic_memories` reserva
embeddings `vector(768)` por proyecto/decisión; esta fase entrega el esquema,
no un generador ni una API de recuperación semántica. `action_requests`
conserva estado y argumentos mínimos de ejecución, no el prompt original.
`audit_logs` guarda el hash/longitud de la intención, transiciones y
metadatos/hash de salida, no la intención o el texto de salida en claro.

## Inicio reproducible

Requisitos: Docker Engine con Compose v2.20+, Python 3.12 para las pruebas
locales, y acceso a Internet para las imágenes y el modelo inicial. No expongas
el puerto fuera del equipo local mientras no exista autenticación de usuario.

Prepara secretos distintos; no uses los valores de ejemplo ni los guardes en
Git. Las contraseñas de PostgreSQL indicadas deben ser hexadecimales porque el
bootstrap las valida:

```sh
cp deploy/compose/.env.example .env
openssl rand -hex 32
```

Usa una salida independiente para `POSTGRES_PASSWORD`, `EOS_APP_PASSWORD` y
`REDIS_PASSWORD`, y genera un token independiente para `EOS_APPROVAL_TOKEN`.
Configura el archivo local `.env` (ignorado por Git). Ollama es el proveedor
por defecto. Para OpenAI o Anthropic, configura `EOS_LLM_PROVIDER`, el nombre
de modelo admitido por el proveedor y `EOS_LLM_API_KEY` en ese archivo; no hay
claves en el repositorio. LiteLLM aplica el mismo código de planificación y
revisión a los tres proveedores.

En una instalación nueva, crea los roles y el esquema antes de arrancar la API:

```sh
docker compose --env-file .env -f deploy/compose/docker-compose.yml build api eos-core eos-worker eos-sandbox
docker compose --env-file .env -f deploy/compose/docker-compose.yml up -d postgres
set -a
. ./.env
set +a
export EOS_MIGRATION_DATABASE_URL="postgresql+asyncpg://eos:${POSTGRES_PASSWORD}@postgres:5432/eos"
docker compose --env-file .env -f deploy/compose/docker-compose.yml run --rm --no-deps -e EOS_MIGRATION_DATABASE_URL api alembic upgrade head
unset EOS_MIGRATION_DATABASE_URL
docker compose --env-file .env -f deploy/compose/docker-compose.yml up -d --build
```

La primera inicialización de PostgreSQL crea `eos_app` (login de runtime,
no-superusuario, sin creación de roles/bases, contraseña hexadecimal del
entorno) y `eos_audit_owner` (NOLOGIN). Si el volumen
PostgreSQL ya existía antes de Fase 2, el script de inicialización no se vuelve
a ejecutar automáticamente. Tras revisar backup y detener escritores, ejecuta
el bootstrap idempotente y luego la migración:

```sh
docker compose --env-file .env -f deploy/compose/docker-compose.yml up -d postgres
docker compose --env-file .env -f deploy/compose/docker-compose.yml exec postgres /docker-entrypoint-initdb.d/10-create-app-role.sh
set -a
. ./.env
set +a
export EOS_MIGRATION_DATABASE_URL="postgresql+asyncpg://eos:${POSTGRES_PASSWORD}@postgres:5432/eos"
docker compose --env-file .env -f deploy/compose/docker-compose.yml run --rm --no-deps -e EOS_MIGRATION_DATABASE_URL api alembic upgrade head
unset EOS_MIGRATION_DATABASE_URL
docker compose --env-file .env -f deploy/compose/docker-compose.yml up -d --build
```

Para un despliegue configurado con `.env` en la raíz y el `compose.yaml`
incluido, el arranque habitual sigue siendo:

```sh
docker compose up -d --build
```

Las migraciones siguen siendo explícitas; no se ejecutan al iniciar la API.
Antes de migrar una base real, genera y verifica un `pg_dump`, detén escritores
y confirma el procedimiento de recuperación. No elimines volúmenes durante una
actualización. La revisión `0002` es aditiva; no retires `vector` al hacer
downgrade porque podría usarla otro objeto de la base.

## Aprobación y estados

La API de EOS Core está en `/api/actions` mediante Traefik:

```sh
set -a
. ./.env
set +a
curl -sS -X POST http://127.0.0.1:8080/api/actions \
  -H 'Content-Type: application/json' \
  -d '{"intent":"Crea un archivo vacío llamado informe.txt"}'
curl -sS -X POST http://127.0.0.1:8080/api/actions/<id>/approve \
  -H "X-EOS-Approval-Token: $EOS_APPROVAL_TOKEN"
curl -sS http://127.0.0.1:8080/api/actions/<id>
```

El primer endpoint devuelve `PENDING_APPROVAL` para `WRITE`; sin aprobación
válida el job no se encola. Los endpoints `/approve` y `/reject` requieren el
token humano configurado en el entorno y realizan transición desde
`PENDING_APPROVAL` solamente. Los trabajos aprobados pasan a `EXECUTED` o
`FAILED`; los intentos de transición inválidos devuelven conflicto. El token
es una barrera de aprobación local, no un sistema de identidad multiusuario.

## Garantía append-only y límites

Las migraciones se ejecutan como administrador de migraciones (`eos`) y
transfieren la propiedad de `audit_logs` a `eos_audit_owner NOLOGIN`. El rol
runtime `eos_app` no es propietario ni superusuario; recibe `SELECT, INSERT`
en `audit_logs`, y no recibe `UPDATE` ni `DELETE` (se revocan también permisos
de `PUBLIC`). La CI se conecta como `eos_app` y comprueba con
`has_table_privilege` que puede insertar pero no actualizar ni borrar. Ninguna
ruta de la aplicación ofrece mutación o borrado de eventos.

Esto impide esas operaciones al rol runtime en PostgreSQL, no a un
administrador/superusuario, al propietario NOLOGIN con credenciales elevadas,
ni a alguien que controle el host o el volumen. No es almacenamiento WORM.
Redis conserva AOF y el volumen nombrado del stack; ARQ usa `keep_result=0`,
`keep_result_forever=False` y `log_results=False`. El payload de cola es solo
un UUID y el resultado (incluidos bytes de archivos) no queda retenido en
Redis. El broker conserva además su auditoría JSONL append-only a nivel de
aplicación, con la limitación descrita en `phase-2-worker.md`.

## Pruebas y CI

```sh
python3.12 -m pip install -e "core[dev]"
cd core
ruff check .
ruff format --check .
mypy --strict src/eos_api src/eos_core src/eos_worker
pytest
cd ..
docker compose --env-file .env -f deploy/compose/docker-compose.yml config --quiet
python3 -m unittest discover -s tests -p 'test_*.py'
```

`pytest` usa SQLite para casos unitarios y una instancia PostgreSQL 16 con
pgvector en CI para aplicar Alembic y verificar los privilegios efectivos del
rol runtime. Ninguna prueba unitaria inicia Docker ni requiere un modelo.

## Evidencia de memoria

Los `mem_limit` son topes, no mediciones. Los seis servicios del criterio de
medición (PostgreSQL 512 MiB, Redis 192 MiB, API 512 MiB, Core 384 MiB, worker
384 MiB y UI 512 MiB) suman un máximo configurado de 2496 MiB. Traefik y el
broker/sandbox disponen de 256 MiB adicionales en conjunto; Ollama tiene un
límite separado de 2048 MiB. Ninguno de esos límites predice el consumo real.

Medición reproducida desde cero el 2026-12-05 en Docker Desktop (contexto
`desktop-linux`, Mac M1): 923 826 913 bytes (0,86 GiB) para los seis servicios,
por debajo de 3 000 000 000, con el flujo E2E y los cuatro eventos de auditoría
verificados. No es una medición del NAS: el criterio del NAS sigue requiriendo
ejecutar el script allí y adjuntar su salida JSON. En Docker Desktop el primer
plan tarda más de 30 s por la carga en frío del modelo, por eso la petición del
planificador usa un timeout de 300 s. En Linux, `docker stats --no-stream` presenta `MemUsage` con la
memoria de caché descontada; es la lectura solicitada del daemon, no una
medición de RSS por proceso del host. Ollama sin modelos cargados queda fuera
de la suma de seis servicios. No se asigna una estimación a su memoria ociosa;
un modelo cuantizado cargado consume memoria adicional y queda fuera del
presupuesto de esos seis servicios.

Después de confirmar que el daemon Docker puede ejecutar un proyecto aislado,
prepara `.env` y ejecuta:

```sh
./scripts/verify_phase2.sh --confirm-isolated-daemon --stabilization-seconds 120 --evidence /tmp/eos-phase2-ram.json
```

El script usa un nombre de proyecto, puerto e imagen sandbox únicos, aplica
`alembic upgrade head`, espera servicios saludables, crea una acción `WRITE`,
comprueba que un token inválido no la aprueba, aprueba con el token configurado,
espera `EXECUTED` y verifica los eventos en `audit_logs` y el archivo en el
workspace. Configura `OLLAMA_KEEP_ALIVE=30s` para esta medición, espera a que
`ollama ps` no muestre modelos y aplica después la espera de estabilización.
Finalmente recoge `docker stats --no-stream` de los seis servicios y compara
la suma con 3 000 000 000 bytes (3.0 GB decimal); el proceso falla si no es
estrictamente menor.

La limpieza elimina solo los contenedores y la red del proyecto aleatorio;
no usa `docker compose down -v` y conserva sus volúmenes nombrados, incluido
PostgreSQL, para no borrar datos automáticamente. La imagen sandbox creada
tiene una etiqueta única. Antes de ejecutar, verifica el contexto Docker y que
puedes asumir el coste de descargar/build y dejar esos volúmenes. La medición
representa el entorno en que se ejecuta; para el criterio del NAS debe
ejecutarse allí y adjuntarse la salida JSON, con fecha, contexto y desglose.
