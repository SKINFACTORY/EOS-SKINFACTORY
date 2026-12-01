# ADR-0002: Redis 7 persistente para la cola ARQ

- **Estado:** Aceptado
- **Fecha:** 2026-12-01

## Contexto

El entregable inicial de fase 2 incorpora Redis 7 para una cola durable. El
worker ARQ consume trabajos desde una red interna aislada. Redis no se publica
en puertos del host ni necesita acceso al socket de Docker.

## Decisión

- Se añade `redis:7-alpine` con política de reinicio `unless-stopped`, healthcheck
  con `redis-cli ping` y el volumen nombrado `redis_data` montado en `/data`.
- Se activa AOF con `appendfsync everysec`. Esto reduce el riesgo de perder
  datos ante un reinicio, aunque una caída abrupta aún puede perder
  aproximadamente el último segundo de escrituras; AOF no sustituye backups.
- El contenedor tiene un límite estricto de 192 MiB y Redis limita su dataset
  a 128 MiB.
  `maxmemory-policy noeviction` evita descartar silenciosamente claves de una
  cola; si se agota el presupuesto, las escrituras deben fallar y el productor
  debe tratar ese error. El límite deja 64 MiB para la memoria
  no contabilizada en `maxmemory`, incluida la sobrecarga del proceso y AOF.
- Redis, `api` y `eos-worker` se conectan a `redis_internal`, una red dedicada
  con `internal: true`. API también se conecta a `backend`; el worker también
  se conecta a `sandbox_internal` para hablar con el broker validado.
- Traefik, Ollama, UI y Postgres no se conectan a `redis_internal`. El servicio
  `redis` tampoco se conecta a `backend`. `eos-core` aún no existe como
  servicio Compose.
- Redis exige autenticación con `requirepass`; la contraseña se toma de la
  variable `REDIS_PASSWORD`, que se declara obligatoria por Compose y no tiene
  un valor secreto versionado. API y worker reciben el secreto como
  `EOS_REDIS_PASSWORD`.
- No se exponen puertos del host. API y worker son los únicos consumidores
  conectados a `redis_internal`.
- Redis no monta el socket Docker ni habilita ejecución de comandos en host.

## Consecuencias y límites conocidos

Los límites máximos de los servicios del plano de control suman 2240 MiB
(2.19 GiB): Traefik 128, PostgreSQL 512, Redis 192, API 512, UI 512,
`eos-worker` 256 y `eos-sandbox` 128 MiB. Ollama tiene un límite separado de
2048 MiB. Son límites, no consumo medido; el presupuesto total debe verificarse
con mediciones en el NAS bajo carga representativa antes de afirmar el
cumplimiento de 3 GiB en reposo.

La prueba del CI valida la configuración renderizada por Docker Compose y no
arranca contenedores ni modifica volúmenes. Redis se limita a API y worker; el
broker de sandbox no tiene conexión a esa red.
